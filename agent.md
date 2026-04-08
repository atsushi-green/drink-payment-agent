## Python利用時の注意事項
- 本プロジェクトでは、Python環境をuvで管理しています。
    - `pip`コマンドを直接使用せず、`uv add`コマンドを使用してパッケージをインストールしてください。
    - 各スクリプトの実行は`uv run python <script>`の形式で行います。
- Pythonのデータ処理においては`pandas`は極力使わないようにし、`polars`を使用してください。
- 図を作成する場合は、`matplotlib`を使用してください。
    - `seaborn`を併用することで、より美しいグラフを簡単に作成できます。
    - いずれにせよ、保守性の観点から`plt.figure(figsize=(14, 7))`のような記法は絶対に避け、**必ず`fig, ax = plt.subplots(figsize=(14, 7))`のように記述してください。**
- ファイルパスの指定は文字列を用いず、`pathlib.Path`を使用してください。
- コメントは必要に応じて記述し、記述する場合は日本語で記述してください。
- 関数へのコメント（docstring）は、Googleスタイルを採用してください。

```python
    """_summary_

    Args:
        val (@type): _description_

    Returns:
        @type: _description_
    """
```
