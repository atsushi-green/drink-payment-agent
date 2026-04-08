# コンポーネント構成リファレンス

本ドキュメントでは、プロジェクトの各ファイル・モジュールの役割と責務を説明します。

---

## 1. プロジェクト構成

```
drink_payment_agent2/
├── main.py                          # エントリポイント
├── pyproject.toml                   # プロジェクト設定・依存パッケージ
├── data/
│   └── history.json                 # 永続メモリ（成功事例の蓄積）
├── docs/
│   ├── overview.md                  # 実装仕様書（設計詳細）
│   ├── sequence.md                  # シーケンス図
│   ├── setup.md                     # セットアップ・実行ガイド
│   └── components.md                # 本ドキュメント
└── src/
    ├── llm.py                       # LLM クライアント初期化
    └── drink_payment_agent/
        ├── agent.py                 # Agent メインロジック（LangGraph グラフ）
        ├── models.py                # Pydantic データモデル定義
        ├── solver.py                # PuLP 整数計画ソルバー
        ├── prompts.py               # LLM プロンプト定義
        ├── memory.py                # セッション・永続メモリ管理
        ├── formatter.py             # 結果の表示フォーマッター
        └── custom_logger.py         # ロガーのセットアップ
```

---

## 2. エントリポイント

### `main.py`

**役割:** アプリケーションのエントリポイント。問題設定の定義と CLI フィードバックループを担当する。

**主な処理フロー:**

1. `ProblemInput` に問題設定（合計金額・単位・役職リスト）を定義する
2. `DrinkPaymentAgent` を初期化し、`run()` で初回の最適化を実行する
3. 結果をコンソールに出力する
4. `while True` ループでユーザーのフィードバックを受け付ける
   - フィードバックあり → `apply_feedback()` を呼んで再最適化
   - 空 Enter → `finalize()` を呼んで確定・終了

---

## 3. `src/` — ソースコード

### `src/llm.py`

**役割:** LangChain の `init_chat_model` を使った LLM クライアントの初期化ヘルパー。

**主な関数:**

| 関数 | 説明 |
|------|------|
| `get_llm_client(model, provider, **kwargs)` | LLM クライアント（`BaseChatModel`）を生成して返す |

**環境変数との対応:**

| 環境変数 | デフォルト値 | 説明 |
|---------|------------|------|
| `LLM_MODEL` | `gpt-4o-mini` | 使用するモデル名 |
| `LLM_MODEL_PROVIDER` | `azure_openai` | プロバイダー（`azure_openai` / `openai` など） |
| `AZURE_OPENAI_API_KEY` | — | Azure OpenAI の API キー |
| `AZURE_OPENAI_ENDPOINT` | — | Azure OpenAI のエンドポイント URL |
| `OPENAI_API_KEY` | — | OpenAI の API キー（OpenAI 使用時） |

---

## 4. `src/drink_payment_agent/` — Agent コア

### `agent.py`

**役割:** Agent 全体のオーケストレーション。LangGraph の `StateGraph` を使って各ノードを結線する。

**主なクラス:**

| クラス | 役割 |
|--------|------|
| `ConstraintGeneratorNode` | LLM を呼び出してソフト制約パラメータ（`SolverWeights`・`SolverParams`）を生成する |
| `SolverNode` | `solver.py` の `solve()` を呼び、整数計画問題を解く |
| `EvaluatorNode` | LLM を呼び出してソルバー結果を定性的に評価し、`Evaluation` を返す |
| `AdjusterNode` | 評価 NG の場合に LLM を使ってパラメータを修正する |
| `FeedbackParserNode` | ユーザーのフィードバック文を LLM で解析し、`FeedbackAnalysis` に変換する |
| `DrinkPaymentAgent` | 上記ノードを束ねる最上位クラス。`run()` / `apply_feedback()` / `finalize()` を公開する |

**LangGraph グラフ構造（最適化ループ）:**

```
START
  └─► generate_constraints
        └─► run_solver
              └─► evaluate ──(OK)──► format_output ──► END
                    └──(NG)──► adjust_params
                                    └─► generate_constraints（リトライ、最大5回）
```

**`DrinkPaymentAgent` の公開メソッド:**

| メソッド | 説明 |
|---------|------|
| `run(problem: ProblemInput) -> AgentState` | 初回の最適化を実行し、結果状態を返す |
| `apply_feedback(state, feedback: str) -> AgentState` | フィードバックを解析・適用して再最適化する |
| `finalize(state)` | 最終結果を成功として永続メモリに記録する |

---

### `models.py`

**役割:** プロジェクト全体で使う Pydantic データモデルを定義する。

**主なモデル一覧:**

| モデル | 説明 |
|--------|------|
| `Role` | 役職 1 件分（名前・人数・ゲストフラグ） |
| `ProblemInput` | ユーザーからの問題設定（合計金額・単位・役職リスト） |
| `ConstraintType` | ユーザー制約の種類（`exact` / `min` / `max`） |
| `UserConstraint` | ユーザー指定の金額制約（HC5） |
| `SolverWeights` | ソフト制約のペナルティ重み（w1〜w4 / lambda） |
| `SolverParams` | ソフト制約のパラメータ（比率目標・プレミアム目標など） |
| `ConstraintGeneratorOutput` | LLM が出力する制約パラメータ（structured output 用） |
| `SolverInput` | ソルバーへの入力全体 |
| `Allocation` | 1 役職分の配分結果（人数・1 人当たり額・小計） |
| `PatternResult` | 1 パターン（余剰 or 不足）の結果 |
| `SolverOutput` | ソルバーが返す 2 パターン結果 |
| `Evaluation` | Agent による定性評価結果（合否・問題点・スコア） |
| `FeedbackAnalysis` | LLM によるフィードバック解析結果 |
| `MemoryRecord` | 1 試行分のメモリレコード |
| `AgentState` | LangGraph が管理する状態（TypedDict） |

---

### `solver.py`

**役割:** PuLP（CBC バックエンド）を使って整数計画問題を構築・求解する。

**主な関数:**

| 関数 | 説明 |
|------|------|
| `solve(solver_input: SolverInput) -> SolverOutput` | 余剰パターン・不足パターンの 2 つを解いて返す |
| `validate_user_constraints(solver_input: SolverInput) -> list[str]` | ユーザー制約（HC5）の矛盾を事前チェックし、エラーメッセージのリストを返す |
| `_build_and_solve(...)` | 1 パターン分の LP 問題を組み立てて求解する（内部関数） |

**ハード制約（必ず満たす）:**

| 制約 ID | 内容 |
|--------|------|
| HC1 | 予算制約（余剰パターン: `Σ ≥ T` / 不足パターン: `Σ ≤ T`） |
| HC2 | 順序制約（高い役職 ≥ 低い役職、同額許容） |
| HC3 | ゲスト 0 円制約（ソルバー変数から除外して固定） |
| HC4 | 非負・下限制約（全員最低 1 単位 = `unit` 円） |
| HC5 | ユーザー指定金額制約（`exact` / `min` / `max`） |

**ソフト制約（目的関数のペナルティ項）:**

| 制約 ID | 内容 |
|--------|------|
| SC1 | 隣接役職間の目標比率からの乖離を最小化 |
| SC2 | 最上位プレミアム（最上位と 2 位の差）を促進 |
| SC3 | 2 位以下の隣接間隔の均等化 |
| SC4 | 一人当たり平均からの極端な乖離を抑制 |

---

### `prompts.py`

**役割:** 各 LLM ノードで使うシステムプロンプトとユーザープロンプトを一元管理する。

**定義されているプロンプト:**

| 定数名 | 対応ノード | 内容 |
|--------|-----------|------|
| `CONSTRAINT_GENERATOR_SYSTEM_PROMPT` | `ConstraintGeneratorNode` | ソフト制約パラメータ生成の指示 |
| `CONSTRAINT_GENERATOR_USER_PROMPT` | `ConstraintGeneratorNode` | 問題設定・メモリ・フィードバック情報のテンプレート |
| `EVALUATOR_SYSTEM_PROMPT` | `EvaluatorNode` | 配分結果の定性評価の評価基準 |
| `EVALUATOR_USER_PROMPT` | `EvaluatorNode` | 評価対象の結果と問題設定のテンプレート |
| `ADJUSTER_SYSTEM_PROMPT` | `AdjusterNode` | パラメータ調整の方針 |
| `ADJUSTER_USER_PROMPT` | `AdjusterNode` | 現在のパラメータ・評価結果・メモリコンテキストのテンプレート |
| `FEEDBACK_PARSER_SYSTEM_PROMPT` | `FeedbackParserNode` | フィードバック解析の指示と分類方法 |
| `FEEDBACK_PARSER_USER_PROMPT` | `FeedbackParserNode` | 現在の結果・役職一覧・フィードバック文のテンプレート |

---

### `memory.py`

**役割:** セッション内の短期メモリと、セッション横断の永続メモリを管理する。

**主なクラス・関数:**

| 名前 | 種類 | 説明 |
|------|------|------|
| `SessionMemory` | クラス | 現在のセッション内の試行履歴をインメモリで管理する |
| `PersistentMemory` | クラス | `data/history.json` を読み書きして成功事例を永続化する |
| `build_memory_context(...)` | 関数 | セッションメモリ・永続メモリからプロンプト用のコンテキスト文字列を生成する |

**`SessionMemory` の主なメソッド:**

| メソッド | 説明 |
|---------|------|
| `next_trial_id()` | 連番の試行 ID を生成する（例: `session-abc1_trial-001`） |
| `add(record)` | メモリレコードを追加する |
| `recent(n=5)` | 直近 n 件のレコードを返す |
| `failed_records()` | 失敗と評価された全レコードを返す |

**`PersistentMemory` の主なメソッド:**

| メソッド | 説明 |
|---------|------|
| `add_success(record)` | 成功レコードを永続ファイルに追記する（上限 100 件、FIFO） |
| `find_similar(num_payers, num_roles, avg_per_payer, n=3)` | 特徴量のユークリッド距離で類似事例を上位 n 件返す |

---

### `formatter.py`

**役割:** `SolverOutput` をユーザーが読みやすいテキスト形式に整形する。

**主な関数:**

| 関数 | 説明 |
|------|------|
| `format_pattern(pattern, total_amount) -> str` | 1 パターン分（余剰 or 不足）の整形文字列を返す |
| `format_result(solver_output, total_amount) -> str` | 2 パターン分（または実行不可能メッセージ）の整形文字列を返す |

**出力フォーマット例:**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 パターンA（+500円余り）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  部長   ×2名:  8,000円/人  → 小計  16,000円
  課長   ×3名:  6,000円/人  → 小計  18,000円
  一般   ×8名:  3,500円/人  → 小計  28,000円
  若手   ×5名:  2,500円/人  → 小計  12,500円
  ゲスト ×2名:      0円/人  → 小計       0円
  ──────────────────────────────────────
  合計: 75,000円（総額 74,000円 → +500円余り）
```

---

### `custom_logger.py`

**役割:** 各モジュールで統一したロガーを設定する。

**主な関数:**

| 関数 | 説明 |
|------|------|
| `setup_logger(name) -> Logger` | 指定した名前のロガーを返す。`src/logs/` にファイル出力する |

---

## 5. データフロー概要

```
main.py
  │ ProblemInput
  ▼
DrinkPaymentAgent.run()
  │
  ├─ ConstraintGeneratorNode  ←→  メモリ（SessionMemory / PersistentMemory）
  │      │ SolverWeights + SolverParams
  ▼
  ├─ SolverNode（solver.py）
  │      │ SolverOutput（PatternResult × 2）
  ▼
  ├─ EvaluatorNode            →    メモリへ記録
  │      │ Evaluation
  ▼
  ├─ [OK] → format_output（formatter.py）
  │               │ result_text (str)
  │               ▼
  │         AgentState（result_text）
  │
  └─ [NG] → AdjusterNode → ConstraintGeneratorNode（リトライ）


DrinkPaymentAgent.apply_feedback()
  │ feedback (str)
  ▼
  ├─ FeedbackParserNode  →  FeedbackAnalysis（hard_constraints + soft_adjustments）
  │
  └─ run() と同じ最適化ループ（ユーザー制約を上書き後）
```
