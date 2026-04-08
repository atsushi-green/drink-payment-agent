"""PuLP (CBC) ソルバーを使った整数計画問題の求解。"""

from __future__ import annotations

import pulp

from src.drink_payment_agent.models import (
    Allocation,
    ConstraintType,
    PatternResult,
    Role,
    SolverInput,
    SolverOutput,
    SolverParams,
    SolverWeights,
    UserConstraint,
)


def _build_and_solve(
    roles: list[Role],
    total_amount: int,
    unit: int,
    weights: SolverWeights,
    params: SolverParams,
    user_constraints: list[UserConstraint],
    pattern: str,  # "surplus" or "deficit"
) -> PatternResult | None:
    """1パターン分のソルバーを構築して解く。"""
    non_guest_roles = [r for r in roles if not r.is_guest]
    guest_roles = [r for r in roles if r.is_guest]
    n = len(non_guest_roles)

    if n == 0:
        return None

    prob = pulp.LpProblem(f"drink_payment_{pattern}", pulp.LpMinimize)

    # 決定変数: z_i (整数, >= 1) → x_i = unit * z_i
    z = {}
    for i, role in enumerate(non_guest_roles):
        z[i] = pulp.LpVariable(f"z_{i}_{role.name}", lowBound=1, cat="Integer")

    # ユーザー指定制約(HC5)の適用: exact の場合は z の上下限を固定
    uc_map: dict[str, list[UserConstraint]] = {}
    for uc in user_constraints:
        uc_map.setdefault(uc.role_name, []).append(uc)

    for i, role in enumerate(non_guest_roles):
        for uc in uc_map.get(role.name, []):
            z_val = uc.value // unit
            if uc.constraint_type == ConstraintType.EXACT:
                prob += z[i] == z_val, f"HC5_exact_{i}_{role.name}"
            elif uc.constraint_type == ConstraintType.MIN:
                # 切り上げ
                z_min = (uc.value + unit - 1) // unit
                prob += z[i] >= z_min, f"HC5_min_{i}_{role.name}"
            elif uc.constraint_type == ConstraintType.MAX:
                # 切り捨て
                z_max = uc.value // unit
                prob += z[i] <= z_max, f"HC5_max_{i}_{role.name}"

    # HC2: 順序制約（非逆転）
    for i in range(n - 1):
        prob += z[i] >= z[i + 1], f"HC2_order_{i}"

    # 予算制約 (HC1)
    total_expr = pulp.lpSum(non_guest_roles[i].count * unit * z[i] for i in range(n))

    if pattern == "surplus":
        prob += total_expr >= total_amount, "HC1_surplus"
    else:
        prob += total_expr <= total_amount, "HC1_deficit"

    # 計算用の定数
    num_payers = sum(r.count for r in non_guest_roles)
    avg_per_payer = total_amount / num_payers if num_payers > 0 else 0

    # --- ソフト制約をペナルティとして目的関数に ---

    penalty_terms = []

    # SC1: 比率目標ペナルティ（絶対値の線形化）
    for i in range(n - 1):
        target_ratio = params.r0_top_ratio if i == 0 else params.ri_adjacent_ratio
        # |z[i] - target_ratio * z[i+1]| を線形化
        t = pulp.LpVariable(f"t_ratio_{i}", lowBound=0)
        prob += t >= z[i] - target_ratio * z[i + 1], f"SC1_abs_pos_{i}"
        prob += t >= -(z[i] - target_ratio * z[i + 1]), f"SC1_abs_neg_{i}"
        penalty_terms.append(weights.w1_ratio * t)

    # SC2: 最上位プレミアムペナルティ
    if n >= 2:
        target_prem_z = params.target_premium / unit
        t_prem = pulp.LpVariable("t_premium", lowBound=0)
        prob += t_prem >= target_prem_z - (z[0] - z[1]), "SC2_premium"
        penalty_terms.append(weights.w2_premium * t_prem)

    # SC3: 均等間隔ペナルティ（2位以下）
    if n >= 3:
        # d_avg = (z[1] - z[n-1]) / (n - 2) を近似
        diffs = []
        for i in range(1, n - 1):
            diffs.append(z[i] - z[i + 1])
        # 各間隔が平均に近いようにする: 全ペアの差のペナルティ
        for i in range(len(diffs)):
            for j in range(i + 1, len(diffs)):
                t_eq = pulp.LpVariable(f"t_eq_{i}_{j}", lowBound=0)
                prob += t_eq >= diffs[i] - diffs[j], f"SC3_eq_pos_{i}_{j}"
                prob += t_eq >= -(diffs[i] - diffs[j]), f"SC3_eq_neg_{i}_{j}"
                penalty_terms.append(weights.w3_equal_spacing * t_eq)

    # SC4: 常識範囲ペナルティ
    avg_z = avg_per_payer / unit
    alpha = params.alpha_deviation
    for i in range(n):
        t_cs = pulp.LpVariable(f"t_cs_{i}", lowBound=0)
        # |z[i] - avg_z| - alpha * avg_z > 0 ならペナルティ
        deviation_threshold = alpha * avg_z
        t_dev = pulp.LpVariable(f"t_dev_{i}", lowBound=0)
        prob += t_dev >= z[i] - avg_z, f"SC4_dev_pos_{i}"
        prob += t_dev >= -(z[i] - avg_z), f"SC4_dev_neg_{i}"
        prob += t_cs >= t_dev - deviation_threshold, f"SC4_cs_{i}"
        penalty_terms.append(weights.w4_common_sense * t_cs)

    # 余剰/不足のペナルティ
    t_diff = pulp.LpVariable("t_diff", lowBound=0)
    if pattern == "surplus":
        prob += t_diff >= total_expr - total_amount, "diff_surplus"
    else:
        prob += t_diff >= total_amount - total_expr, "diff_deficit"
    penalty_terms.append(weights.lambda_surplus * t_diff)

    # 目的関数
    prob += pulp.lpSum(penalty_terms), "objective"

    # 求解
    prob.solve(pulp.PULP_CBC_CMD(msg=0))

    if prob.status != pulp.constants.LpStatusOptimal:
        return None

    # 結果の構築
    allocations: list[Allocation] = []
    for i, role in enumerate(non_guest_roles):
        per_person = int(round(pulp.value(z[i]))) * unit
        allocations.append(
            Allocation(
                name=role.name,
                count=role.count,
                per_person=per_person,
                subtotal=per_person * role.count,
            )
        )

    for role in guest_roles:
        allocations.append(
            Allocation(name=role.name, count=role.count, per_person=0, subtotal=0)
        )

    total_collected = sum(a.subtotal for a in allocations)
    difference = total_collected - total_amount

    label = "余剰パターン" if pattern == "surplus" else "不足パターン"
    return PatternResult(
        label=label,
        allocations=allocations,
        total_collected=total_collected,
        difference=difference,
    )


def validate_user_constraints(
    solver_input: SolverInput,
) -> list[str]:
    """ユーザー指定制約の矛盾チェック。問題があればエラーメッセージのリストを返す。"""
    errors: list[str] = []
    non_guest_roles = [r for r in solver_input.roles if not r.is_guest]
    role_names = [r.name for r in non_guest_roles]
    unit = solver_input.unit

    # 制約値を集約
    resolved: dict[str, dict] = {}
    for uc in solver_input.user_constraints:
        if uc.role_name not in [r.name for r in solver_input.roles]:
            errors.append(f"役職「{uc.role_name}」が見つかりません。")
            continue
        if uc.role_name not in resolved:
            resolved[uc.role_name] = {}
        resolved[uc.role_name][uc.constraint_type] = uc.value

    # チェック3: 最小単位との整合
    for uc in solver_input.user_constraints:
        if uc.constraint_type == ConstraintType.EXACT and uc.value % unit != 0:
            lower = (uc.value // unit) * unit
            upper = lower + unit
            errors.append(
                f"「{uc.role_name}」の指定額 {uc.value}円は最小単位 {unit}円の倍数ではありません。"
                f"{lower}円または{upper}円になります。"
            )

    # チェック1: 順序制約との矛盾
    for i in range(len(role_names) - 1):
        name_hi = role_names[i]
        name_lo = role_names[i + 1]
        hi_max = resolved.get(name_hi, {}).get(ConstraintType.EXACT)
        if hi_max is None:
            hi_max = resolved.get(name_hi, {}).get(ConstraintType.MAX)
        lo_min = resolved.get(name_lo, {}).get(ConstraintType.EXACT)
        if lo_min is None:
            lo_min = resolved.get(name_lo, {}).get(ConstraintType.MIN)

        if hi_max is not None and lo_min is not None and hi_max < lo_min:
            errors.append(
                f"順序制約違反: {name_hi}({hi_max}円) < {name_lo}({lo_min}円) "
                f"となり、役職順と矛盾します。"
            )

    # チェック2: 予算制約との矛盾（全員exactの場合のみチェック）
    all_exact = True
    exact_total = 0
    for r in non_guest_roles:
        ex = resolved.get(r.name, {}).get(ConstraintType.EXACT)
        if ex is not None:
            exact_total += ex * r.count
        else:
            all_exact = False
    if all_exact and exact_total != solver_input.total_amount:
        errors.append(
            f"指定された固定金額の合計 {exact_total}円が総額 {solver_input.total_amount}円と一致しません。"
        )

    return errors


def solve(solver_input: SolverInput) -> SolverOutput:
    """2パターン（余剰/不足）を解いて結果を返す。"""
    pattern_a = _build_and_solve(
        roles=solver_input.roles,
        total_amount=solver_input.total_amount,
        unit=solver_input.unit,
        weights=solver_input.weights,
        params=solver_input.params,
        user_constraints=solver_input.user_constraints,
        pattern="surplus",
    )
    pattern_b = _build_and_solve(
        roles=solver_input.roles,
        total_amount=solver_input.total_amount,
        unit=solver_input.unit,
        weights=solver_input.weights,
        params=solver_input.params,
        user_constraints=solver_input.user_constraints,
        pattern="deficit",
    )

    # 2パターンが同一なら1つにまとめる
    if (
        pattern_a is not None
        and pattern_b is not None
        and pattern_a.total_collected == pattern_b.total_collected
    ):
        pattern_b = None

    status = "Optimal"
    if pattern_a is None and pattern_b is None:
        status = "Infeasible"

    return SolverOutput(status=status, pattern_a=pattern_a, pattern_b=pattern_b)
