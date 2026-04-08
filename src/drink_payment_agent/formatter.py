"""結果の表示フォーマッター。"""

from __future__ import annotations

from src.drink_payment_agent.models import PatternResult, SolverOutput


def format_pattern(pattern: PatternResult, total_amount: int) -> str:
    """1パターン分のフォーマット済み文字列を返す。"""
    diff_sign = "+" if pattern.difference > 0 else ""
    diff_label = f"{diff_sign}{pattern.difference:,}円{'余り' if pattern.difference >= 0 else '不足'}"

    lines: list[str] = []
    lines.append("━" * 40)
    lines.append(f"📊 {pattern.label}（{diff_label}）")
    lines.append("━" * 40)

    for alloc in pattern.allocations:
        per_person_str = f"{alloc.per_person:>6,}円/人"
        subtotal_str = f"小計 {alloc.subtotal:>8,}円"
        lines.append(
            f"  {alloc.name:<6} ×{alloc.count}名: {per_person_str}  → {subtotal_str}"
        )

    lines.append("  " + "─" * 36)
    lines.append(
        f"  合計: {pattern.total_collected:,}円"
        f"（総額 {total_amount:,}円 → {diff_label}）"
    )
    return "\n".join(lines)


def format_result(solver_output: SolverOutput, total_amount: int) -> str:
    """ソルバー結果全体のフォーマット済み文字列。"""
    if solver_output.status != "Optimal":
        return "❌ 実行可能な配分が見つかりませんでした。制約条件を見直してください。"

    parts: list[str] = []
    if solver_output.pattern_a:
        parts.append(format_pattern(solver_output.pattern_a, total_amount))
    if solver_output.pattern_b:
        parts.append("")
        parts.append(format_pattern(solver_output.pattern_b, total_amount))

    if not parts:
        return "❌ 結果がありません。"

    return "\n".join(parts)
