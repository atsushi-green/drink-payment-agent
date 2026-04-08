# 飲み会 会費傾斜配分 Agent

飲み会の会費を役職に応じて傾斜配分する AI Agent です。  
整数計画法（PuLP / CBC）で最適な配分を計算し、LLM（LangChain + LangGraph）が制約パラメータの調整・評価・フィードバック解析を担当します。

---

## 特徴

- **自動最適化**: LLM がソフト制約パラメータを生成し、ソルバーで整数計画問題を解きます（最大 5 回リトライ）
- **2 パターン提示**: 「少し多めに集める」「少し少なめに集める」の 2 パターンを同時に提示します
- **自然言語フィードバック対応**: 「若手は 2000 円にしてください」「もう少し差を均等に」などの指示をそのまま入力できます
- **メモリ機能**: セッション内の試行履歴と過去セッションの成功例を参照して、初期パラメータの精度を向上させます

---

## クイックスタート

```bash
# 依存パッケージのインストール
uv sync

# .env に LLM の接続情報を設定
cp .env.example .env  # 存在する場合
# （あるいは直接 .env を作成）

# 実行
uv run main.py
```

> 詳しいセットアップ手順は [docs/setup.md](docs/setup.md) を参照してください。

---

## ドキュメント

| ドキュメント | 内容 |
|------------|------|
| [docs/overview.md](docs/overview.md) | 実装仕様書（アーキテクチャ・数理定式化・Agent 設計の詳細） |
| [docs/sequence.md](docs/sequence.md) | シーケンス図（Mermaid） |
| [docs/setup.md](docs/setup.md) | セットアップ・実行ガイド |
| [docs/components.md](docs/components.md) | コンポーネント構成リファレンス（各ファイルの役割） |

---

## 技術スタック

| コンポーネント | 技術 |
|--------------|------|
| 言語 | Python 3.13+ |
| ソルバー | PuLP（CBC） |
| LLM フレームワーク | LangChain / LangGraph |
| LLM モデル | Azure OpenAI（gpt-4o-mini など） |
| パッケージ管理 | uv |

---

## 開発上の規約

- パッケージのインストールは `uv add <package>` を使用（`pip` 不可）
- スクリプトの実行は `uv run <script>` 形式で行う
- データ処理には `polars` を優先（`pandas` 不使用）
- ファイルパスは `pathlib.Path` を使用
- コメント・docstring は日本語で記述（Google スタイル）
