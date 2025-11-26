"""
場所: duckdb_tools/tools/query_duckdb_file.py
内容: ローカルの CSV/Parquet/JSON ファイルを DuckDB に読み込み、SELECT を実行して結果を返すツール。
目的: 先行ノードから渡された一時ファイルをそのままクエリできるようにする。
"""

from __future__ import annotations

import duckdb

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .utils import (
    build_loader_sql,
    detect_format,
    ensure_select_statement,
    prepare_sql_with_params,
    rows_to_csv,
    safe_int,
    normalize_parameters,
    validate_path_exists,
    fetch_rows_in_chunks,
)


class QueryDuckDBFile(Tool):
    def _invoke(self, tool_parameters: dict) -> list[ToolInvokeMessage]:
        # バリデーション
        try:
            files = tool_parameters.get("files") or []
            if not isinstance(files, (list, tuple)) or not files:
                raise ValueError("files is required and must be a non-empty list")
            file_path = validate_path_exists(files[0])
            fmt = detect_format(tool_parameters.get("format"), file_path)
            sql = ensure_select_statement(tool_parameters.get("sql", ""))
            params = normalize_parameters(tool_parameters.get("parameters"))
            timeout_ms = safe_int(tool_parameters.get("timeout_ms"))
        except ValueError as exc:
            yield self.create_text_message(f"Validation error: {exc}")
            return
        except FileNotFoundError as exc:
            yield self.create_text_message(f"File not found: {exc}")
            return
        except IsADirectoryError as exc:
            yield self.create_text_message(f"Path is not a file: {exc}")
            return

        # クエリ実行
        conn = duckdb.connect(database=":memory:")
        try:
            if timeout_ms:
                conn.execute(f"SET statement_timeout='{timeout_ms}ms'")

            create_view_sql = build_loader_sql(fmt, file_path)
            conn.execute(create_view_sql)

            prepared_sql, args = prepare_sql_with_params(sql, params)
            try:
                result_cursor = conn.execute(prepared_sql, args)
            except Exception as exc:
                yield self.create_text_message(f"Query execution failed: {exc}")
                return
            row_dicts, columns = fetch_rows_in_chunks(result_cursor)

            payload = {
                "source": file_path,
                "format": fmt,
                "row_count": len(row_dicts),
                "data": row_dicts,
            }
            yield self.create_json_message(payload)

            quoting = tool_parameters.get("quoting", "QUOTE_MINIMAL")
            text_csv = rows_to_csv(row_dicts, columns, quoting=quoting)
            yield self.create_text_message(text_csv)
        except Exception as exc:  # pragma: no cover - 想定外エラー
            yield self.create_text_message(f"Query failed: {exc}")
        finally:
            conn.close()
