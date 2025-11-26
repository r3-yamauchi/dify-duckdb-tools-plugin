"""
場所: duckdb_tools/tools/query_duckdb_s3.py
内容: S3 上の CSV/Parquet/JSON を取得し、DuckDB で SELECT を実行して結果を返すツール。
目的: 外部ストレージにあるデータをローカルへ保存せずに簡易クエリできるようにする。
"""

from __future__ import annotations

import duckdb
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .utils import (
    build_loader_sql,
    detect_format,
    ensure_select_statement,
    merge_aws_credentials,
    prepare_sql_with_params,
    rows_to_csv,
    safe_int,
    suffix_for,
    temp_file,
    normalize_parameters,
    fetch_rows_in_chunks,
)


class QueryDuckDBS3(Tool):
    def _invoke(self, tool_parameters: dict) -> list[ToolInvokeMessage]:
        # バリデーション
        try:
            s3_uri = _extract_s3_uri(tool_parameters.get("s3_uri"))
            fmt = detect_format(tool_parameters.get("format"), s3_uri)
            sql = ensure_select_statement(tool_parameters.get("sql", ""))
            params = normalize_parameters(tool_parameters.get("parameters"))
            timeout_ms = safe_int(tool_parameters.get("timeout_ms"))
        except ValueError as exc:
            yield self.create_text_message(f"Validation error: {exc}")
            return

        # S3 オブジェクト取得とクエリ実行
        try:
            provider_creds = getattr(self, "provider_credentials", None)
            credentials = merge_aws_credentials(provider_creds, tool_parameters)
            boto_kwargs = {}
            if "aws_region" in credentials:
                boto_kwargs["region_name"] = credentials["aws_region"]
            if credentials.get("aws_access_key_id") and credentials.get("aws_secret_access_key"):
                boto_kwargs["aws_access_key_id"] = credentials["aws_access_key_id"]
                boto_kwargs["aws_secret_access_key"] = credentials["aws_secret_access_key"]
            if "endpoint_url" in credentials:
                boto_kwargs["endpoint_url"] = credentials["endpoint_url"]
            
            import boto3
            from botocore.client import Config
            from botocore.exceptions import ClientError
            from botocore.response import StreamingBody

            # 明示的に署名バージョン v4 を指定して互換性を高める。
            boto_kwargs["config"] = Config(signature_version="s3v4")
            s3 = boto3.client("s3", **boto_kwargs)
            bucket, key = _split_s3_uri(s3_uri)
            try:
                response = s3.get_object(Bucket=bucket, Key=key)
            except ClientError as exc:
                error_message = exc.response.get("Error", {}).get("Message", str(exc))
                yield self.create_text_message(f"S3 get_object failed: {error_message}")
                return

            body: StreamingBody = response["Body"]
            content = body.read()
            
            # 一時ファイルをコンテキストマネージャーで管理（確実なクリーンアップ）
            with temp_file(content, suffix_for(fmt)) as temp_path:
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
                        yield self.create_text_message(f"Query execution failed: {exc}")
                        return
                    row_dicts, columns = fetch_rows_in_chunks(result_cursor)

                    payload = {
                        "source": s3_uri,
                        "format": fmt,
                        "row_count": len(row_dicts),
                        "data": row_dicts,
                    }
                    yield self.create_json_message(payload)

                    quoting = tool_parameters.get("quoting", "QUOTE_MINIMAL")
                    text_csv = rows_to_csv(row_dicts, columns, quoting=quoting)
                    yield self.create_text_message(text_csv)
                finally:
                    conn.close()
        except Exception as exc:  # pragma: no cover - 想定外エラー
            yield self.create_text_message(f"Query failed: {exc}")
        return


def _split_s3_uri(s3_uri: str) -> tuple[str, str]:
    stripped = s3_uri[len("s3://") :]
    parts = stripped.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError("s3_uri must be in the form s3://bucket/key")
    return parts[0], parts[1]


def _extract_s3_uri(raw: object) -> str:
    if isinstance(raw, str):
        candidate = raw.strip()
    elif isinstance(raw, (list, tuple)) and raw:
        first = raw[0]
        if not isinstance(first, str):
            raise ValueError("s3_uri must be a string or list/tuple of strings")
        candidate = first.strip()
    else:
        raise ValueError("s3_uri is required and must be a string")

    if not candidate.startswith("s3://"):
        raise ValueError("s3_uri must start with s3://bucket/key")
    return candidate
