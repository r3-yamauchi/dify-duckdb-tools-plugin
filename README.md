# duckdb_tools

**Author:** r3-yamauchi
**Version:** 0.0.1
**Type:** tool

English | [Japanese](https://github.com/r3-yamauchi/dify-duckdb-tools-plugin/blob/main/readme/README_ja_JP.md)

## Description

Dify toolset for running `SELECT` queries with DuckDB against CSV / Parquet / JSON from three sources:
- Local files passed from upstream nodes (first file in `files` array).
- S3 objects downloaded to a temp file, then loaded into DuckDB.
- CSV/JSON text content passed directly as a string.

Only `SELECT` (or `WITH ... SELECT`) is allowed.  
**Text output** returns all rows as CSV (with header). To reduce output size, add `LIMIT` in your SQL.

The source code of this plugin is available in the [GitHub repository](https://github.com/r3-yamauchi/dify-duckdb-tools-plugin).

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/r3-yamauchi/dify-duckdb-tools-plugin)

## Included tools
- `query_duckdb_file`: Load local CSV/Parquet/JSON, create temp view `input`, run SELECT.
- `query_duckdb_s3`: Fetch CSV/Parquet/JSON from S3, create temp view `input`, run SELECT. Provider AWS creds can be overridden per call.
- `query_duckdb_text`: Load CSV/JSON provided as text, create temp view `input`, run SELECT.

## Usage details
### query_duckdb_file
- Required: `files` (array from upstream; first is used), `sql`
- Optional: `format` (csv/parquet/json; auto-detected if omitted), `parameters`, `timeout_ms`, `quoting` (default: `QUOTE_MINIMAL`)
- Example: `sql = SELECT region, COUNT(*) AS cnt FROM input WHERE status='shipped' GROUP BY region`

### query_duckdb_s3
- Required: `s3_uri`, `sql`, `aws_access_key_id`, `aws_secret_access_key`
- Optional: `format` (csv/parquet/json; auto-detected if omitted), `parameters`, `timeout_ms`, `aws_region`, `endpoint_url`, `quoting` (default: `QUOTE_MINIMAL`)
  - Use `endpoint_url` for S3-compatible services (e.g., Cloudflare R2, Sakura Cloud Object Storage).
- Example: `s3_uri = s3://logs-bkt/2025/11/24/app_events.json`, `sql = SELECT user_id, COUNT(*) AS actions FROM input GROUP BY user_id`

### query_duckdb_text
- Required: `text_content` (CSV/JSON string), `sql`
- Optional: `parameters`, `timeout_ms`, `quoting` (default: `QUOTE_MINIMAL`)
- Note: Format (CSV or JSON) is automatically detected from the content.
- Example: `text_content = "id,score\n1,10\n2,30"`, `sql = SELECT AVG(score) FROM input`

## Common parameters
- `sql` (required, SELECT-only)
- `parameters` (optional named bindings, use `:name` in SQL)
- `timeout_ms` (optional)
- `quoting` (optional; default `QUOTE_MINIMAL`). Choices:
  - `QUOTE_MINIMAL` (default): quote only when needed (delimiter/newline/leading space).
  - `QUOTE_ALL`: quote every field.
  - `QUOTE_NONNUMERIC`: quote non-numeric fields (string-like).
  - `QUOTE_NONE`: never quote; delimiters/newlines are escaped with backslash.

## Outputs
- JSON: full result set (`data`, `row_count`, source info)
- Text: full result set as CSV. Use `LIMIT` in SQL if you want fewer rows.

## License
MIT License. See `LICENSE` for details.
