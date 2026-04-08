# セットアップ・実行ガイド

## 1. 動作要件

| 項目 | バージョン |
|------|-----------|
| Python | 3.13 以上 |
| パッケージ管理 | [uv](https://docs.astral.sh/uv/) |
| LLM バックエンド | Azure OpenAI または OpenAI API |

---

## 2. 環境構築

### 2.1 リポジトリのクローン

```bash
git clone <repository-url>
cd drink_payment_agent2
```

### 2.2 依存パッケージのインストール

本プロジェクトはパッケージ管理に `uv` を使用しています。  
`pip` は使用せず、必ず以下のコマンドを使ってください。

```bash
uv sync
```

`pyproject.toml` に記載された依存関係が一括でインストールされます。

パッケージを追加する場合は以下を使用してください：

```bash
uv add <package-name>
```

### 2.3 主要な依存パッケージ

| パッケージ | 目的 |
|-----------|------|
| `pulp` | 整数計画ソルバー（CBC バックエンド） |
| `pydantic` | データモデル定義・バリデーション |
| `langchain` / `langchain-core` / `langchain-openai` | LLM クライアント |
| `langgraph` | Agent の状態グラフ管理 |
| `python-dotenv` | 環境変数の読み込み |

---

## 3. 環境変数の設定

プロジェクトルートに `.env` ファイルを作成し、LLM の接続情報を記述してください。

### Azure OpenAI を使う場合（デフォルト）

```env
LLM_MODEL_PROVIDER=azure_openai
LLM_MODEL=gpt-4o-mini

AZURE_OPENAI_API_KEY=<your-api-key>
AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
```

### OpenAI を使う場合

```env
LLM_MODEL_PROVIDER=openai
LLM_MODEL=gpt-4o-mini

OPENAI_API_KEY=<your-api-key>
```

> **注:** `LLM_MODEL_PROVIDER` を省略するとデフォルトで `azure_openai` が使用されます。  
> `LLM_MODEL` を省略するとデフォルトで `gpt-4o-mini` が使用されます。

---

## 4. 実行方法

### 4.1 基本的な実行

```bash
uv run main.py
```

スクリプトが起動すると、まずデフォルトの問題設定で最適化を実行し、結果を表示します。  
その後、CLIのプロンプトが表示されてフィードバックループに入ります。

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 パターンA（+500円余り）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  マネージャー ×1名: 12,000円/人  → 小計  12,000円
  主査         ×5名:  7,500円/人  → 小計  37,500円
  社1以下      ×3名:  2,500円/人  → 小計   7,500円
  ゲスト       ×1名:      0円/人  → 小計       0円
  ──────────────────────────────────────
  合計: 57,500円（総額 57,000円 → +500円余り）
...

フィードバックを入力してください（OKなら空Enter）:
```

### 4.2 フィードバックの入力例

| 目的 | 入力例 |
|------|--------|
| 特定役職の金額を固定したい | `社1以下は2000円にしてください` |
| 下限を指定したい | `主査は6000円以上にしてください` |
| 上限を指定したい | `マネージャーは10000円以下にして` |
| 全体の傾斜を緩めたい | `もう少し差を均等にしてほしい` |
| 結果を承認する | `（空Enter）` |

承認すると「✅ 配分が確定しました。」と表示されて終了します。

### 4.3 問題設定の変更

`main.py` の `ProblemInput` オブジェクトを編集して任意の問題設定で試すことができます。

```python
problem = ProblemInput(
    total_amount=50000,   # 合計金額（円）
    unit=500,             # 最小単位（円）
    roles=[
        Role(name="部長",   count=2),
        Role(name="課長",   count=3),
        Role(name="一般",   count=8),
        Role(name="若手",   count=5),
        Role(name="ゲスト", count=2, is_guest=True),
    ],
)
```

`roles` は**高い役職から低い役職の順**に記述してください。  
`is_guest=True` の役職は 0 円固定となります。

---

## 5. ログの確認

実行ログは `src/logs/` 以下に保存されます。  
デバッグ時は各ノードの LLM 呼び出し内容・ソルバー結果・評価詳細をログで追跡できます。

---

## 6. 永続メモリのリセット

`data/history.json` がセッションをまたいだ成功履歴を保存します。  
履歴をリセットしたい場合はこのファイルを削除してください。

```bash
Remove-Item data/history.json  # PowerShell
rm data/history.json           # bash
```

ファイルが存在しない場合はアプリ起動時に自動的に空の状態で初期化されます。
