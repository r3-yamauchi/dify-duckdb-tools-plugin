"""
場所: duckdb_tools/tools/query_duckdb_text.py
内容: CSV または JSON の文字列を DuckDB に読み込み、SELECT を実行して結果を返すツール。
目的: Dify のテキスト入力（LLM生成含む）を直接クエリできるようにする。
"""

from __future__ import annotations

import json

import duckdb
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .utils import (
    build_loader_sql,
    ensure_select_statement,
    prepare_sql_with_params,
    rows_to_csv,
    safe_int,
    normalize_parameters,
    suffix_for,
    write_temp_bytes,
    fetch_rows_in_chunks,
)


class QueryDuckDBText(Tool):
    def _invoke(self, tool_parameters: dict) -> list[ToolInvokeMessage]:
        # text_content パラメータを取得
        try:
            text_content = _extract_text_content(tool_parameters.get("text_content"))
        except Exception as exc:
            yield self.create_text_message(f"Validation error: {exc}")
            return
        
        # sql パラメータを取得
        try:
            sql = ensure_select_statement(tool_parameters.get("sql", ""))
        except Exception as exc:
            yield self.create_text_message(f"Validation error: {exc}")
            return
        
        # timeout_ms パラメータを取得
        timeout_ms = safe_int(tool_parameters.get("timeout_ms"))
        
        # parameters パラメータを取得
        params = normalize_parameters(tool_parameters.get("parameters"))
        
        # quoting パラメータを取得（デフォルト: QUOTE_MINIMAL）
        quoting = tool_parameters.get("quoting", "QUOTE_MINIMAL")
        
        # フォーマットを自動判別
        try:
            fmt = _detect_format_from_text(text_content)
        except Exception as exc:
            yield self.create_text_message(f"Format detection error: {exc}")
            return
        
        temp_path: str | None = None
        try:
            # 文字列を一時ファイルに保存（DuckDB のファイルリーダーを再利用）
            encoding = "utf-8"
            temp_path = write_temp_bytes(text_content.encode(encoding), suffix=suffix_for(fmt))

            conn = duckdb.connect(database=":memory:")
            try:
                if timeout_ms:
                    conn.execute(f"SET statement_timeout='{timeout_ms}ms'")

                create_view_sql = build_loader_sql(fmt, temp_path)
                conn.execute(create_view_sql)

                prepared_sql, args = prepare_sql_with_params(sql, params)
                try:
                    result_cursor = conn.execute(prepared_sql, args)
                except Exception as exc:
                    yield self.create_text_message(f"Query failed: {exc}")
                    return
                row_dicts, columns = fetch_rows_in_chunks(result_cursor)

                payload = {
                    "source": "text_content",
                    "format": fmt,
                    "row_count": len(row_dicts),
                    "data": row_dicts,
                }
                yield self.create_json_message(payload)

                text_csv = rows_to_csv(row_dicts, columns, quoting=quoting)
                yield self.create_text_message(text_csv)
            finally:
                conn.close()
        except Exception as exc:  # pragma: no cover - 想定外エラー
            yield self.create_text_message(f"Query failed: {exc}")
        finally:
            if temp_path:
                import os

                try:
                    os.remove(temp_path)
                except OSError:
                    pass

        return


def _detect_format_from_text(text_content: str) -> str:
    """
    テキスト内容からフォーマット（csv または json）を自動判別する。
    - 先頭の空白を除去
    - JSON としてパースできるか試す
    - 成功すれば json、失敗すれば csv と判断
    """
    stripped = text_content.strip()
    if not stripped:
        raise ValueError("text_content is empty")
    
    # JSON としてパースできるか試す
    try:
        json.loads(stripped)
        return "json"
    except (json.JSONDecodeError, ValueError):
        # JSON としてパースできない場合は CSV と判断
        return "csv"


def _extract_text_content(raw: object) -> str:
    """text_content を柔軟に受け取り、文字列を返す。"""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, (list, tuple)) and raw:
        first = raw[0]
        if isinstance(first, str):
            return first
    raise ValueError("text_content is required and must be a string (or list/tuple of strings)")
