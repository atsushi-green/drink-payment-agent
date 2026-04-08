"""飲み会 会費傾斜配分 Agent — LangGraph ベースの実装。"""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.drink_payment_agent.custom_logger import setup_logger
from src.drink_payment_agent.formatter import format_result
from src.drink_payment_agent.memory import (
    PersistentMemory,
    SessionMemory,
    build_memory_context,
)
from src.drink_payment_agent.models import (
    AgentState,
    ConstraintGeneratorOutput,
    Evaluation,
    FeedbackAnalysis,
    MemoryRecord,
    ProblemInput,
    SolverInput,
    SolverOutput,
    SolverParams,
    SolverWeights,
)
from src.drink_payment_agent.prompts import (
    ADJUSTER_SYSTEM_PROMPT,
    ADJUSTER_USER_PROMPT,
    CONSTRAINT_GENERATOR_SYSTEM_PROMPT,
    CONSTRAINT_GENERATOR_USER_PROMPT,
    EVALUATOR_SYSTEM_PROMPT,
    EVALUATOR_USER_PROMPT,
    FEEDBACK_PARSER_SYSTEM_PROMPT,
    FEEDBACK_PARSER_USER_PROMPT,
)
from src.drink_payment_agent.solver import solve, validate_user_constraints
from src.llm import get_llm_client

logger = setup_logger(__name__)


# ---------------------------------------------------------------------------
# ヘルパー
# ---------------------------------------------------------------------------


def _roles_description(problem: ProblemInput) -> str:
    lines = []
    for i, r in enumerate(problem.roles):
        guest_mark = "（ゲスト: 0円固定）" if r.is_guest else ""
        lines.append(f"  {i + 1}. {r.name} ×{r.count}名 {guest_mark}")
    return "\n".join(lines)


def _num_payers(problem: ProblemInput) -> int:
    return sum(r.count for r in problem.roles if not r.is_guest)


def _avg_per_payer(problem: ProblemInput) -> float:
    n = _num_payers(problem)
    return problem.total_amount / n if n > 0 else 0


def _result_description(output: SolverOutput) -> str:
    parts = []
    for pat in [output.pattern_a, output.pattern_b]:
        if pat is None:
            continue
        for a in pat.allocations:
            parts.append(
                f"{a.name}: {a.per_person}円/人 × {a.count}名 = {a.subtotal}円"
            )
        parts.append(f"合計: {pat.total_collected}円 (差額: {pat.difference}円)")
        parts.append("")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Agent ノード（各ステップ）
# ---------------------------------------------------------------------------


class ConstraintGeneratorNode:
    """LLMを使って制約パラメータを生成する。"""

    def __init__(
        self, client, session_memory: SessionMemory, persistent_memory: PersistentMemory
    ):
        self.client = client
        self.session_memory = session_memory
        self.persistent_memory = persistent_memory

    def run(self, state: AgentState) -> AgentState:
        problem = state["problem"]
        num_p = _num_payers(problem)
        avg_p = _avg_per_payer(problem)
        non_guest_count = sum(1 for r in problem.roles if not r.is_guest)

        logger.info(
            "[制約生成] 開始: 総額=%d円, 単位=%d円, 支払者=%d名, 平均=%d円",
            problem.total_amount,
            problem.unit,
            num_p,
            int(avg_p),
        )

        memory_context = build_memory_context(
            self.session_memory,
            self.persistent_memory,
            num_p,
            non_guest_count,
            avg_p,
        )
        logger.info("[制約生成] メモリコンテキスト:\n%s", memory_context)

        feedback_context = (
            state.get("human_feedback") or "（初回実行・フィードバックなし）"
        )

        messages = [
            {"role": "system", "content": CONSTRAINT_GENERATOR_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": CONSTRAINT_GENERATOR_USER_PROMPT.format(
                    total_amount=problem.total_amount,
                    unit=problem.unit,
                    num_payers=num_p,
                    avg_per_payer=int(avg_p),
                    roles_description=_roles_description(problem),
                    memory_context=memory_context,
                    feedback_context=feedback_context,
                ),
            },
        ]

        logger.info("[制約生成] LLM呼び出し中...")
        response: ConstraintGeneratorOutput = self.client.invoke(messages)
        logger.info(
            "[制約生成] LLM応答: weights=%s, params=%s",
            response.weights.model_dump(),
            response.params.model_dump(),
        )
        state["weights"] = response.weights
        state["params"] = response.params

        logger.info(
            "[制約生成] 決定パラメータ: weights=%s", state["weights"].model_dump()
        )
        logger.info(
            "[制約生成] 決定パラメータ: params=%s", state["params"].model_dump()
        )
        return state


class SolverNode:
    """ソルバーを実行する。"""

    def run(self, state: AgentState) -> AgentState:
        problem = state["problem"]
        logger.info("[ソルバー] 実行開始")

        solver_input = SolverInput(
            total_amount=problem.total_amount,
            unit=problem.unit,
            roles=problem.roles,
            weights=state["weights"],
            params=state["params"],
            user_constraints=state["user_constraints"],
        )

        if state["user_constraints"]:
            logger.info(
                "[ソルバー] ユーザー指定制約(HC5): %s",
                [uc.model_dump() for uc in state["user_constraints"]],
            )

        # 矛盾チェック
        errors = validate_user_constraints(solver_input)
        if errors:
            logger.warning("[ソルバー] 制約矛盾を検出: %s", errors)
            state["solver_output"] = SolverOutput(status="Infeasible")
            state["evaluation"] = Evaluation(
                is_acceptable=False,
                issues=errors,
                score=0.0,
            )
            return state

        logger.info("[ソルバー] PuLP求解中（余剰パターン＋不足パターン）...")
        result = solve(solver_input)
        state["solver_output"] = result
        logger.info("[ソルバー] 結果: status=%s", result.status)
        if result.pattern_a:
            for a in result.pattern_a.allocations:
                logger.info(
                    "[ソルバー]   パターンA: %s %d円/人 × %d名 = %d円",
                    a.name,
                    a.per_person,
                    a.count,
                    a.subtotal,
                )
            logger.info(
                "[ソルバー]   パターンA合計: %d円 (差額: %d円)",
                result.pattern_a.total_collected,
                result.pattern_a.difference,
            )
        if result.pattern_b:
            for a in result.pattern_b.allocations:
                logger.info(
                    "[ソルバー]   パターンB: %s %d円/人 × %d名 = %d円",
                    a.name,
                    a.per_person,
                    a.count,
                    a.subtotal,
                )
            logger.info(
                "[ソルバー]   パターンB合計: %d円 (差額: %d円)",
                result.pattern_b.total_collected,
                result.pattern_b.difference,
            )
        return state


class EvaluatorNode:
    """LLMを使って結果を定性評価する。"""

    def __init__(self, client):
        self.client = client

    def run(self, state: AgentState) -> AgentState:
        logger.info("[評価] 定性評価を開始")
        output = state.get("solver_output")
        if output is None or output.status != "Optimal":
            logger.warning("[評価] ソルバーが実行可能解なし → NG")
            state["evaluation"] = Evaluation(
                is_acceptable=False,
                issues=["ソルバーが実行可能解を見つけられませんでした。"],
                score=0.0,
            )
            return state

        problem = state["problem"]
        roles_order = ", ".join(r.name for r in problem.roles)

        messages = [
            {"role": "system", "content": EVALUATOR_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": EVALUATOR_USER_PROMPT.format(
                    total_amount=problem.total_amount,
                    unit=problem.unit,
                    num_payers=_num_payers(problem),
                    result_description=_result_description(output),
                    roles_order=roles_order,
                ),
            },
        ]

        logger.info("[評価] LLM呼び出し中...")
        response: Evaluation = self.client.invoke(messages)
        logger.info(
            "[評価] LLM応答: acceptable=%s, score=%.2f, issues=%s",
            response.is_acceptable,
            response.score,
            response.issues,
        )
        state["evaluation"] = response

        return state


class AdjusterNode:
    """評価NGの場合にパラメータを調整する。"""

    def __init__(
        self, client, session_memory: SessionMemory, persistent_memory: PersistentMemory
    ):
        self.client = client
        self.session_memory = session_memory
        self.persistent_memory = persistent_memory

    def run(self, state: AgentState) -> AgentState:
        trial = state.get("trial_count", 0) + 1
        logger.info("[調整] パラメータ調整を開始（試行 %d → %d へ）", trial - 1, trial)

        problem = state["problem"]
        num_p = _num_payers(problem)
        avg_p = _avg_per_payer(problem)
        non_guest_count = sum(1 for r in problem.roles if not r.is_guest)

        memory_context = build_memory_context(
            self.session_memory,
            self.persistent_memory,
            num_p,
            non_guest_count,
            avg_p,
        )

        evaluation = state.get("evaluation")
        eval_desc = ""
        if evaluation:
            eval_desc = f"is_acceptable: {evaluation.is_acceptable}\nissues: {evaluation.issues}\nscore: {evaluation.score}"
        logger.info("[調整] 前回評価: %s", eval_desc)

        messages = [
            {"role": "system", "content": ADJUSTER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": ADJUSTER_USER_PROMPT.format(
                    current_weights=state["weights"].model_dump_json(),
                    current_params=state["params"].model_dump_json(),
                    evaluation_description=eval_desc,
                    memory_context=memory_context,
                ),
            },
        ]

        logger.info("[調整] LLM呼び出し中...")
        response: ConstraintGeneratorOutput = self.client.invoke(messages)
        logger.info(
            "[調整] LLM応答: weights=%s, params=%s",
            response.weights.model_dump(),
            response.params.model_dump(),
        )
        state["weights"] = response.weights
        state["params"] = response.params

        logger.info("[調整] 新パラメータ: weights=%s", state["weights"].model_dump())
        logger.info("[調整] 新パラメータ: params=%s", state["params"].model_dump())

        state["trial_count"] = trial
        logger.info("[調整] 試行 %d のパラメータ調整完了", trial)
        return state


class FeedbackParserNode:
    """ユーザーフィードバックを解析する。"""

    def __init__(self, client):
        self.client = client

    def parse(self, state: AgentState, feedback: str) -> FeedbackAnalysis:
        logger.info("[フィードバック解析] ユーザー入力: %s", feedback)
        problem = state["problem"]
        output = state.get("solver_output")
        current_result = _result_description(output) if output else "（結果なし）"
        roles_list = ", ".join(r.name for r in problem.roles)

        messages = [
            {"role": "system", "content": FEEDBACK_PARSER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": FEEDBACK_PARSER_USER_PROMPT.format(
                    current_result=current_result,
                    roles_list=roles_list,
                    unit=problem.unit,
                    feedback=feedback,
                ),
            },
        ]

        logger.info("[フィードバック解析] LLM呼び出し中...")
        response: FeedbackAnalysis = self.client.invoke(messages)
        logger.info(
            "[フィードバック解析] 解析結果: type=%s, hard_constraints=%d件, soft_adjustments=%d件, accumulate=%s",
            response.feedback_type,
            len(response.hard_constraints),
            len(response.soft_adjustments),
            response.accumulate,
        )
        return response


# ---------------------------------------------------------------------------
# メインAgent
# ---------------------------------------------------------------------------


class DrinkPaymentAgent:
    """飲み会 会費傾斜配分 Agent。"""

    def __init__(self):
        logger.info("[Agent] DrinkPaymentAgent を初期化")
        self.client = get_llm_client(temperature=0)
        self.client_constraint = get_llm_client(temperature=0).with_structured_output(
            ConstraintGeneratorOutput, method="function_calling"
        )
        self.client_evaluator = get_llm_client(temperature=0).with_structured_output(
            Evaluation, method="function_calling"
        )
        self.client_feedback = get_llm_client(temperature=0).with_structured_output(
            FeedbackAnalysis, method="function_calling"
        )
        self.session_id = f"session-{uuid.uuid4().hex[:8]}"
        logger.info("[Agent] セッションID: %s", self.session_id)
        self.session_memory = SessionMemory(self.session_id)
        self.persistent_memory = PersistentMemory()

        self.constraint_generator = ConstraintGeneratorNode(
            client=self.client_constraint,
            session_memory=self.session_memory,
            persistent_memory=self.persistent_memory,
        )
        self.solver_node = SolverNode()
        self.evaluator = EvaluatorNode(client=self.client_evaluator)
        self.adjuster = AdjusterNode(
            client=self.client_constraint,
            session_memory=self.session_memory,
            persistent_memory=self.persistent_memory,
        )
        self.feedback_parser = FeedbackParserNode(client=self.client_feedback)

    def _create_optimization_graph(self) -> Any:
        """最適化ループ（最大5回リトライ）のグラフ。"""

        def generate_constraints(state: AgentState) -> AgentState:
            return self.constraint_generator.run(state)

        def run_solver(state: AgentState) -> AgentState:
            return self.solver_node.run(state)

        def evaluate(state: AgentState) -> AgentState:
            state = self.evaluator.run(state)
            # メモリに記録
            self._record_trial(state)
            return state

        def adjust_params(state: AgentState) -> AgentState:
            return self.adjuster.run(state)

        def should_retry(state: AgentState) -> str:
            evaluation = state.get("evaluation")
            if evaluation and evaluation.is_acceptable:
                logger.info("[判定] 評価OK → 結果をフォーマットして出力")
                return "accepted"
            trial = state.get("trial_count", 0)
            max_t = state.get("max_trials", 5)
            if trial >= max_t:
                logger.info("[判定] 最大試行回数 %d に到達 → 現在の結果を採用", max_t)
                return "accepted"
            logger.info(
                "[判定] 評価NG（試行 %d/%d） → パラメータ調整してリトライ", trial, max_t
            )
            return "retry"

        def format_output(state: AgentState) -> AgentState:
            output = state.get("solver_output")
            if output:
                state["result_text"] = format_result(
                    output, state["problem"].total_amount
                )
            else:
                state["result_text"] = "❌ 配分を計算できませんでした。"
            return state

        workflow = StateGraph(AgentState)
        workflow.add_node("generate_constraints", generate_constraints)
        workflow.add_node("run_solver", run_solver)
        workflow.add_node("evaluate", evaluate)
        workflow.add_node("adjust_params", adjust_params)
        workflow.add_node("format_output", format_output)

        workflow.add_edge(START, "generate_constraints")
        workflow.add_edge("generate_constraints", "run_solver")
        workflow.add_edge("run_solver", "evaluate")
        workflow.add_conditional_edges(
            "evaluate",
            should_retry,
            {"accepted": "format_output", "retry": "adjust_params"},
        )
        workflow.add_edge("adjust_params", "generate_constraints")
        workflow.add_edge("format_output", END)

        return workflow.compile()

    def _record_trial(self, state: AgentState) -> None:
        """試行結果をメモリに記録する。"""
        problem = state["problem"]
        evaluation = state.get("evaluation")
        output = state.get("solver_output")

        record = MemoryRecord(
            trial_id=self.session_memory.next_trial_id(),
            session_id=self.session_id,
            loop_type="optimization",
            loop_iteration=state.get("trial_count", 0),
            input_snapshot={
                "total_amount": problem.total_amount,
                "unit": problem.unit,
                "num_roles": sum(1 for r in problem.roles if not r.is_guest),
                "num_payers": _num_payers(problem),
                "avg_per_payer": int(_avg_per_payer(problem)),
            },
            constraints_used={
                "weights": state["weights"].model_dump(),
                "params": state["params"].model_dump(),
                "user_constraints": [
                    uc.model_dump() for uc in state.get("user_constraints", [])
                ],
            },
            solver_result=output.model_dump() if output else {},
            evaluation=evaluation.model_dump() if evaluation else {},
            human_feedback=state.get("human_feedback"),
        )
        self.session_memory.add(record)

    def run(self, problem: ProblemInput) -> AgentState:
        """初回実行。配分結果を返す。"""
        logger.info("[Agent] === 初回実行開始 ===")
        logger.info(
            "[Agent] 問題設定: 総額=%d円, 単位=%d円, 役職数=%d",
            problem.total_amount,
            problem.unit,
            len(problem.roles),
        )
        for r in problem.roles:
            logger.info(
                "[Agent]   %s: %d名%s",
                r.name,
                r.count,
                " (ゲスト)" if r.is_guest else "",
            )
        initial_state: AgentState = {
            "problem": problem,
            "weights": SolverWeights(),
            "params": SolverParams(),
            "user_constraints": [],
            "solver_output": None,
            "evaluation": None,
            "trial_count": 0,
            "max_trials": 5,
            "memory_records": [],
            "session_id": self.session_id,
            "human_feedback": None,
            "is_complete": False,
            "result_text": "",
        }

        graph = self._create_optimization_graph()
        return graph.invoke(initial_state)

    def apply_feedback(self, state: AgentState, feedback: str) -> AgentState:
        """ユーザーフィードバックを適用して再最適化する。"""
        logger.info("[Agent] === フィードバック適用開始 ===")
        logger.info("[Agent] フィードバック: %s", feedback)
        analysis = self.feedback_parser.parse(state, feedback)

        # HC5 の更新
        if analysis.accumulate:
            new_constraints = list(state.get("user_constraints", []))
            new_constraints.extend(analysis.hard_constraints)
        else:
            new_constraints = list(analysis.hard_constraints)

        # ソフト制約パラメータの調整
        weights = state["weights"].model_copy()
        params = state["params"].model_copy()
        for adj in analysis.soft_adjustments:
            for key, val in adj.param_changes.items():
                if hasattr(weights, key):
                    setattr(weights, key, val)
                elif hasattr(params, key):
                    setattr(params, key, val)

        state["user_constraints"] = new_constraints
        state["weights"] = weights
        state["params"] = params
        state["human_feedback"] = feedback
        state["trial_count"] = 0
        state["evaluation"] = None
        state["solver_output"] = None

        graph = self._create_optimization_graph()
        return graph.invoke(state)

    def finalize(self, state: AgentState) -> None:
        """ユーザーがOKした場合、成功として永続メモリに記録する。"""
        logger.info("[Agent] === 結果確定 ===")
        if self.session_memory.records:
            last = self.session_memory.records[-1]
            last.is_final_success = True
            self.persistent_memory.add_success(last)
            logger.info(
                "[Agent] 成功記録を永続メモリに保存しました（%d件目）",
                len(self.persistent_memory.records),
            )
