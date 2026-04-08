"""セッションメモリ＆永続メモリの管理。"""

from __future__ import annotations

import json
import math
from pathlib import Path

from src.drink_payment_agent.models import MemoryRecord

DATA_DIR = Path("data")
HISTORY_FILE = DATA_DIR / "history.json"
MAX_PERSISTENT_RECORDS = 100


class SessionMemory:
    """セッション内のインメモリ試行履歴。"""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.records: list[MemoryRecord] = []
        self._trial_counter = 0

    def next_trial_id(self) -> str:
        self._trial_counter += 1
        return f"{self.session_id}_trial-{self._trial_counter:03d}"

    def add(self, record: MemoryRecord) -> None:
        self.records.append(record)

    def recent(self, n: int = 5) -> list[MemoryRecord]:
        return self.records[-n:]

    def failed_records(self) -> list[MemoryRecord]:
        return [
            r
            for r in self.records
            if not r.is_final_success and r.evaluation.get("is_acceptable") is False
        ]


class PersistentMemory:
    """JSONファイルベースの永続メモリ。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or HISTORY_FILE
        self.records: list[dict] = []
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            with open(self.path, encoding="utf-8") as f:
                self.records = json.load(f)
        else:
            self.records = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def add_success(self, record: MemoryRecord) -> None:
        self.records.append(record.model_dump())
        # FIFO で上限を維持
        if len(self.records) > MAX_PERSISTENT_RECORDS:
            self.records = self.records[-MAX_PERSISTENT_RECORDS:]
        self.save()

    def find_similar(
        self, num_payers: int, num_roles: int, avg_per_payer: float, n: int = 3
    ) -> list[dict]:
        """類似問題の成功事例を検索する。"""

        def _distance(rec: dict) -> float:
            snap = rec.get("input_snapshot", {})
            d_payers = (snap.get("num_payers", 0) - num_payers) / max(num_payers, 1)
            d_roles = (snap.get("num_roles", 0) - num_roles) / max(num_roles, 1)
            d_avg = (snap.get("avg_per_payer", 0) - avg_per_payer) / max(
                avg_per_payer, 1
            )
            return math.sqrt(d_payers**2 + d_roles**2 + d_avg**2)

        success_records = [r for r in self.records if r.get("is_final_success")]
        success_records.sort(key=_distance)
        return success_records[:n]


def build_memory_context(
    session_memory: SessionMemory,
    persistent_memory: PersistentMemory,
    num_payers: int,
    num_roles: int,
    avg_per_payer: float,
) -> str:
    """メモリ情報からLLMプロンプト用のコンテキストを構築する。"""
    lines: list[str] = []

    # セッションメモリ
    recent = session_memory.recent(5)
    if recent:
        lines.append("【セッション内の過去の試行】")
        for rec in recent:
            constraints = rec.constraints_used
            result = rec.solver_result
            evaluation = rec.evaluation
            lines.append(
                f"- {rec.trial_id}: weights={constraints.get('weights', {})}, "
                f"params={constraints.get('params', {})} → "
                f"結果: {result.get('allocations', 'N/A')}, "
                f"評価: {'OK' if evaluation.get('is_acceptable') else 'NG'} "
                f"({', '.join(evaluation.get('issues', []))})"
            )
        lines.append("")

    # 永続メモリ
    similar = persistent_memory.find_similar(num_payers, num_roles, avg_per_payer, n=3)
    if similar:
        lines.append("【類似問題の成功例（過去のセッション）】")
        for rec in similar:
            snap = rec.get("input_snapshot", {})
            constraints = rec.get("constraints_used", {})
            lines.append(
                f"- {snap.get('num_payers', '?')}名, 総額{snap.get('total_amount', '?')}円, "
                f"{snap.get('num_roles', '?')}役職 → "
                f"weights={constraints.get('weights', {})}, params={constraints.get('params', {})}"
            )
        lines.append("")

    return "\n".join(lines) if lines else "（過去の試行履歴なし）"
