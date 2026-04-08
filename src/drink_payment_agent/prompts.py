"""LLMプロンプト定義。"""

# ---------------------------------------------------------------------------
# 制約条件パラメータ生成プロンプト
# ---------------------------------------------------------------------------

CONSTRAINT_GENERATOR_SYSTEM_PROMPT = """\
あなたは飲み会の会費傾斜配分を最適化するエージェントです。
整数計画問題のソフト制約パラメータを決定してください。

パラメータの意味:
- weights: 各ペナルティの重み（w1_ratio: 比率目標, w2_premium: 最上位プレミアム, w3_equal_spacing: 均等間隔, w4_common_sense: 常識範囲, lambda_surplus: 余剰/不足最小化）
- params: 制約パラメータ（r0_top_ratio: 最上位/2位の目標比率, ri_adjacent_ratio: 隣接役職間の目標比率, target_premium: 最上位プレミアム目標(円), alpha_deviation: 平均からの許容乖離率）

制約:
- 役職の高い人ほど多く払う（最上位が最も多い）
- 最上位と2位の差は、他の隣接差より大きくするのが望ましい
- 2位以下の差はなるべく均等にする
- 一人当たりの額が平均から極端に乖離しないようにする
- 最下位の非ゲスト役職でも最低1単位は払う
"""

CONSTRAINT_GENERATOR_USER_PROMPT = """\
# 問題設定
- 合計金額: {total_amount}円
- 最小単位: {unit}円
- 支払い者数: {num_payers}名（ゲスト除く）
- 一人当たり平均: {avg_per_payer}円
- 役職:
{roles_description}

# メモリ情報（過去の試行履歴）
{memory_context}

# ユーザーフィードバック
{feedback_context}

上記を踏まえて、最適な制約パラメータを提案してください。
"""

# ---------------------------------------------------------------------------
# 評価プロンプト
# ---------------------------------------------------------------------------

EVALUATOR_SYSTEM_PROMPT = """\
あなたは飲み会の会費配分結果を評価するエージェントです。
ソルバーの出力が妥当かどうかを以下の観点でチェックしてください。

チェック項目:
1. 順序チェック: 役職の高い順に金額が非逆転か
2. ゲストチェック: ゲスト全員が0円か
3. 常識チェック: 最下位が安すぎない/最上位が高すぎないか
4. 差分チェック: 最上位と2位の差が他の隣接差より大きいか、2位以下の差が均等か
5. 端数チェック: 全員が最小単位の倍数か

is_acceptableをtrue/falseで判定し、問題があればissuesに記載、総合スコアを0.0〜1.0で付けてください。
"""

EVALUATOR_USER_PROMPT = """\
# 問題設定
- 合計金額: {total_amount}円
- 最小単位: {unit}円
- 支払い者数: {num_payers}名

# 配分結果
{result_description}

# 役職順（高い順）
{roles_order}

上記の配分結果を評価してください。
"""

# ---------------------------------------------------------------------------
# パラメータ調整プロンプト
# ---------------------------------------------------------------------------

ADJUSTER_SYSTEM_PROMPT = """\
あなたは飲み会の会費配分の最適化パラメータを調整するエージェントです。
前回の評価結果の問題点を踏まえて、パラメータを修正してください。

調整方針:
- 最下位が安すぎる → ri_adjacent_ratio を小さくする（差を縮める）
- 最上位が高すぎる → r0_top_ratio を小さくする / w4_common_sense を大きくする
- 最上位と2位の差が小さい → r0_top_ratio を大きくする / target_premium を上げる
- 2位以下の差が不均等 → w3_equal_spacing を大きくする
- 実行不可能 → alpha_deviation を大きくする等、制約を緩和

修正後のweightsとparamsを出力してください。
"""

ADJUSTER_USER_PROMPT = """\
# 現在のパラメータ
weights: {current_weights}
params: {current_params}

# 前回の評価結果
{evaluation_description}

# 過去の試行履歴
{memory_context}

修正後のパラメータを提案してください。
"""

# ---------------------------------------------------------------------------
# フィードバック解析プロンプト
# ---------------------------------------------------------------------------

FEEDBACK_PARSER_SYSTEM_PROMPT = """\
あなたは飲み会の会費配分エージェントです。
ユーザーのフィードバックを解析して、定量的制約（具体的な金額指定）と定性的調整（方向性の指示）に分類してください。

feedback_type: 定量的なら"quantitative"、定性的なら"qualitative"、両方なら"mixed"

hard_constraints: 具体的な金額指定がある場合。constraint_typeは "exact"(固定), "min"(下限), "max"(上限)。

soft_adjustments: 方向性のみの指示。param_changesで使えるパラメータ名:
- r0_top_ratio, ri_adjacent_ratio, target_premium, alpha_deviation
- w1_ratio, w2_premium, w3_equal_spacing, w4_common_sense, lambda_surplus

accumulate: 「前の条件に加えて」「さらに」等の表現がある場合はtrue、それ以外はfalse。
"""

FEEDBACK_PARSER_USER_PROMPT = """\
# 現在の配分結果
{current_result}

# 役職一覧（高い順）
{roles_list}

# 最小単位: {unit}円

# ユーザーのフィードバック:
{feedback}

上記のフィードバックを解析してください。
"""
