from __future__ import annotations

from enum import Enum
from typing import TypedDict

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 入力データモデル
# ---------------------------------------------------------------------------


class Role(BaseModel):
    """役職1件分の入力情報。"""

    name: str = Field(..., description="役職名（例: 部長, 課長, 一般, 若手, ゲスト）")
    count: int = Field(..., ge=1, description="人数")
    is_guest: bool = Field(False, description="ゲスト（0円固定）かどうか")


class ProblemInput(BaseModel):
    """ユーザーからの問題設定。"""

    total_amount: int = Field(..., gt=0, description="合計支払い額（円）")
    unit: int = Field(500, gt=0, description="最小単位（円）")
    roles: list[Role] = Field(..., min_length=1, description="役職リスト（高い順）")


# ---------------------------------------------------------------------------
# ユーザー指定制約（HC5）
# ---------------------------------------------------------------------------


class ConstraintType(str, Enum):
    EXACT = "exact"
    MIN = "min"
    MAX = "max"


class UserConstraint(BaseModel):
    """ユーザーが指定した金額制約。"""

    role_name: str = Field(..., description="対象の役職名")
    constraint_type: ConstraintType = Field(..., description="exact / min / max")
    value: int = Field(..., ge=0, description="指定金額（円）")


# ---------------------------------------------------------------------------
# ソフト制約パラメータ（Agentが自動調整）
# ---------------------------------------------------------------------------


class SolverWeights(BaseModel):
    """目的関数に使うペナルティ重み。"""

    w1_ratio: float = Field(10.0, description="比率目標ペナルティの重み")
    w2_premium: float = Field(5.0, description="最上位プレミアムペナルティの重み")
    w3_equal_spacing: float = Field(3.0, description="均等間隔ペナルティの重み")
    w4_common_sense: float = Field(8.0, description="常識範囲ペナルティの重み")
    lambda_surplus: float = Field(20.0, description="余剰/不足最小化の重み")


class SolverParams(BaseModel):
    """ソルバーに渡す制約パラメータ。"""

    r0_top_ratio: float = Field(2.0, description="最上位 / 2位 の目標比率")
    ri_adjacent_ratio: float = Field(1.3, description="隣接役職間の目標比率")
    target_premium: int = Field(2000, description="最上位プレミアム目標（円）")
    alpha_deviation: float = Field(0.7, description="平均からの許容乖離率")


class ConstraintGeneratorOutput(BaseModel):
    """LLMが生成する制約パラメータ（structured output用）。"""

    weights: SolverWeights = Field(
        default_factory=SolverWeights, description="ペナルティ重み"
    )
    params: SolverParams = Field(
        default_factory=SolverParams, description="制約パラメータ"
    )


# ---------------------------------------------------------------------------
# ソルバー入力
# ---------------------------------------------------------------------------


class SolverInput(BaseModel):
    """Agentがソルバーに渡す入力全体。"""

    total_amount: int
    unit: int
    roles: list[Role]
    weights: SolverWeights = Field(default_factory=SolverWeights)
    params: SolverParams = Field(default_factory=SolverParams)
    user_constraints: list[UserConstraint] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# ソルバー出力
# ---------------------------------------------------------------------------


class Allocation(BaseModel):
    """1役職分の配分結果。"""

    name: str
    count: int
    per_person: int
    subtotal: int


class PatternResult(BaseModel):
    """1パターン（余剰 or 不足）の結果。"""

    label: str
    allocations: list[Allocation]
    total_collected: int
    difference: int  # 正=余剰, 負=不足


class SolverOutput(BaseModel):
    """ソルバーが返す2パターン結果。"""

    status: str
    pattern_a: PatternResult | None = None  # 余剰パターン
    pattern_b: PatternResult | None = None  # 不足パターン


# ---------------------------------------------------------------------------
# Agent評価
# ---------------------------------------------------------------------------


class Evaluation(BaseModel):
    """Agentによる定性的評価結果。"""

    is_acceptable: bool = Field(..., description="妥当かどうか")
    issues: list[str] = Field(default_factory=list, description="問題点のリスト")
    score: float = Field(0.0, ge=0.0, le=1.0, description="評価スコア（0.0〜1.0）")


class ParamAdjustment(BaseModel):
    """パラメータ調整の記録。"""

    reason: str = Field(..., description="調整理由")
    changes: dict[str, str] = Field(
        default_factory=dict, description="パラメータ変更内容"
    )


# ---------------------------------------------------------------------------
# フィードバック解析結果
# ---------------------------------------------------------------------------


class SoftAdjustment(BaseModel):
    description: str
    param_changes: dict[str, float] = Field(default_factory=dict)


class FeedbackAnalysis(BaseModel):
    """LLMがユーザーフィードバックを解析した結果。"""

    feedback_type: str = Field(..., description="quantitative / qualitative / mixed")
    hard_constraints: list[UserConstraint] = Field(default_factory=list)
    soft_adjustments: list[SoftAdjustment] = Field(default_factory=list)
    accumulate: bool = Field(False, description="前回のHC5を維持して追加するか")


# ---------------------------------------------------------------------------
# メモリレコード
# ---------------------------------------------------------------------------


class MemoryRecord(BaseModel):
    """1試行分のメモリレコード。"""

    trial_id: str
    session_id: str
    loop_type: str  # "optimization" | "human_feedback"
    loop_iteration: int
    input_snapshot: dict
    constraints_used: dict
    solver_result: dict
    evaluation: dict
    adjustment_made: dict | None = None
    human_feedback: str | None = None
    is_final_success: bool = False


# ---------------------------------------------------------------------------
# LangGraph AgentState
# ---------------------------------------------------------------------------


class AgentState(TypedDict):
    problem: ProblemInput
    weights: SolverWeights
    params: SolverParams
    user_constraints: list[UserConstraint]
    solver_output: SolverOutput | None
    evaluation: Evaluation | None
    trial_count: int
    max_trials: int
    memory_records: list[MemoryRecord]
    session_id: str
    human_feedback: str | None
    is_complete: bool
    result_text: str
