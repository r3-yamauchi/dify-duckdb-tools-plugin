# duckdb_tools

**Author:** r3-yamauchi
**Version:** 0.0.1
**Type:** tool

英語版は `duckdb_tools/README.md` を参照してください。

## 概要
DuckDB を使って CSV / Parquet / JSON に対し SELECT クエリを実行する Dify 用プラグインです。サポートするデータソース:
- ローカル（先行ノードから渡された）ファイル: `files` 配列の先頭を使用
- S3 オブジェクト: 取得して一時ファイル経由でロード
- テキスト入力: CSV/JSON の文字列をそのまま読み込み

`SELECT` または `WITH ... SELECT` のみ許可。  
テキスト出力は取得した全行をヘッダー付き CSV として返します。行数を減らしたい場合は SQL に `LIMIT` を入れてください。

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/r3-yamauchi/dify-duckdb-tools-plugin)

## 同梱ツール
- `query_duckdb_file`: ローカルの CSV/Parquet/JSON を `input` ビューとしてロードし SELECT。
- `query_duckdb_s3`: S3 の CSV/Parquet/JSON を `input` ビューとしてロードし SELECT（プロバイダー AWS 資格情報はツール入力で上書き可）。
- `query_duckdb_text`: テキストの CSV/JSON 文字列を `input` ビューとしてロードし SELECT。

## 詳細な使い方
### query_duckdb_file
- 必須: `files`（先行ノードのファイル配列、先頭を使用）, `sql`
- 任意: `format`(csv/parquet/json; 省略時は拡張子自動判定)
- 例: `SELECT region, COUNT(*) AS cnt FROM input WHERE status='shipped' GROUP BY region`

### query_duckdb_s3
- 必須: `s3_uri`, `sql`, `aws_access_key_id`, `aws_secret_access_key`
- 任意: `format`(csv/parquet/json; 省略時は拡張子自動判定), `aws_region`, `endpoint_url`
  - `endpoint_url` は Cloudflare R2 などの S3 互換サービスを使用する際に指定
- 例: `s3://logs-bkt/2025/11/24/app_events.json` を `SELECT user_id, COUNT(*) AS actions FROM input GROUP BY user_id`

### query_duckdb_text
- 必須: `text_content`（CSV/JSON 文字列）, `sql`
- 注意: フォーマット（CSV または JSON）は内容から自動判別されます。
- 例: `text_content="id,score\n1,10\n2,30"`, `sql="SELECT AVG(score) FROM input"`

## 共通パラメータ
- `sql`（必須, SELECT 限定）
- `parameters`（任意, 名前付きバインド。SQLでは `:name` で参照）
- `timeout_ms`（任意）
- `quoting`（任意, 既定 `最小限`）。選択肢:
  - `最小限`（デフォルト）: 区切り文字・改行・先頭空白を含む場合のみ引用符で囲む
  - `全て`: 全てのフィールドを引用符で囲む
  - `数値でないもの`: 非数値フィールドを引用符で囲む
  - `なし`: 引用符で囲まない。区切り文字や改行はバックスラッシュでエスケープする

## 出力
- JSON: 全行（`data`、`row_count`、source 情報）
- テキスト: 全行を CSV で返却。出力量を抑えたい場合は SQL に `LIMIT` を指定してください。

## ライセンス
MIT License。詳細は `LICENSE` を参照してください。
