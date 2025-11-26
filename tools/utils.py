"""
場所: duckdb_tools/tools/utils.py
内容: DuckDB ツール群で共通利用するユーティリティ。
目的: ローダ SQL 組み立て、パラメータ検証、プレビュー生成などの重複を排除する。
"""

from __future__ import annotations

import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any
import csv

SUPPORTED_FORMATS = {"csv", "parquet", "json", "ndjson"}
_PARAM_PATTERN = re.compile(r":([a-zA-Z_][a-zA-Z0-9_]*)")


def merge_aws_credentials(provider_creds: dict[str, Any] | None, tool_params: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    provider_creds = provider_creds or {}
    for key in ("aws_access_key_id", "aws_secret_access_key", "aws_region", "endpoint_url"):
        if key in tool_params and tool_params[key] not in (None, ""):
            merged[key] = tool_params[key]
        elif key in provider_creds and provider_creds[key] not in (None, ""):
            merged[key] = provider_creds[key]
    return merged


def ensure_select_statement(sql: str) -> str:
    if not sql or not sql.strip():
        raise ValueError("sql is required and must be a non-empty SELECT statement.")
    normalized = sql.strip().lower()
    if not (normalized.startswith("select") or normalized.startswith("with")):
        raise ValueError("Only SELECT (or WITH ... SELECT) statements are allowed.")
    return sql


def detect_format(format_hint: str | None, path_or_uri: str) -> str:
    if format_hint:
        fmt = format_hint.strip().lower()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported format '{format_hint}'. Supported: {', '.join(sorted(SUPPORTED_FORMATS))}.")
        return "json" if fmt == "ndjson" else fmt

    suffix = Path(path_or_uri).suffix.lower()
    if suffix in (".csv", ".tsv"):
        return "csv"
    if suffix == ".parquet":
        return "parquet"
    if suffix in (".json", ".ndjson"):
        return "json"
    raise ValueError("Unable to detect format; specify format explicitly (csv/parquet/json).")


def rows_to_csv(rows: list[dict[str, Any]], columns: list[str], quoting: str | None = None) -> str:
    """結果を CSV 文字列に変換（ヘッダー付き）。quoting は csv 定数名の文字列で受け取る。エスケープはバックスラッシュ固定。"""

    import io

    quoting_map = {
        None: csv.QUOTE_MINIMAL,
        "QUOTE_MINIMAL": csv.QUOTE_MINIMAL,
        "QUOTE_ALL": csv.QUOTE_ALL,
        "QUOTE_NONNUMERIC": csv.QUOTE_NONNUMERIC,
        "QUOTE_NONE": csv.QUOTE_NONE,
    }
    q = quoting_map.get(quoting, csv.QUOTE_MINIMAL)

    buf = io.StringIO()
    writer = csv.writer(buf, quoting=q, lineterminator="\n", escapechar="\\")
    if columns:
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(col) for col in columns])
    return buf.getvalue().rstrip("\n")


def write_temp_bytes(content: bytes, suffix: str) -> str:
    """一時ファイルにバイト列を書き込む。呼び出し側で削除責任がある。"""
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(content)
    return path


@contextmanager
def temp_file(content: bytes, suffix: str):
    """
    一時ファイルをコンテキストマネージャーとして管理する。
    エラー発生時も確実にクリーンアップされる。
    """
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
        yield path
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def validate_path_exists(path: str) -> str:
    """
    ファイルパスを検証し、正規化されたパスを返す。
    セキュリティ強化: シンボリックリンクの解決と検証を実施。
    """
    normalized = Path(path).expanduser().resolve()
    
    # シンボリックリンクの解決
    if normalized.is_symlink():
        normalized = normalized.readlink().resolve()
    
    if not normalized.exists():
        raise FileNotFoundError(f"File not found: {normalized}")
    if not normalized.is_file():
        raise IsADirectoryError(f"Path is not a file: {normalized}")
    return str(normalized)


def safe_int(value: Any, fallback: int | None = None) -> int | None:
    if value is None:
        return fallback
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def normalize_parameters(raw: Any) -> dict[str, Any]:
    """
    parameters フィールドを標準化する。
    - 空文字列や None は「未入力」とみなし {} を返す。
    - Studio が variable ラッパー {"type": "variable", "value": ...} を渡す場合に備え、
      value が空なら {}、dict ならそのまま、その他は {} にフォールバックする。
    - dict ならそのまま返す（通常ケース）。
    """
    # 未入力（空欄）は {} と解釈
    if raw is None:
        return {}
    if isinstance(raw, str):
        return {}  # 文字列は常に空として扱う
    if isinstance(raw, (list, tuple)) and len(raw) == 0:
        return {}
    # variable ラッパーへの対処
    if isinstance(raw, dict) and raw.get("type") == "variable":
        val = raw.get("value")
        if val is None or (isinstance(val, str) and not val.strip()) or val == {}:
            return {}
        if isinstance(val, dict):
            return val
        return {}
    # 通常の dict はそのまま使用
    if isinstance(raw, dict):
        return raw
    # 想定外は空として扱う（安全側）
    return {}


def prepare_sql_with_params(sql: str, params: dict[str, Any]) -> tuple[str, list[Any]]:
    """
    DuckDB はプレースホルダに `?` を用いるため、`:name` を `?` へ置換しつつ args を生成する。
    ただし文字列リテラル内や `::type` の type cast 部は置換しない（セキュリティ/バグ対策）。
    """
    params = params or {}
    args: list[Any] = []
    out: list[str] = []

    i = 0
    in_single = False
    in_double = False
    length = len(sql)

    while i < length:
        ch = sql[i]

        # 文字列リテラルのトグル処理（エスケープ '' / "" を考慮）
        if ch == "'" and not in_double:
            if in_single and i + 1 < length and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single = not in_single
            out.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            if in_double and i + 1 < length and sql[i + 1] == '"':
                out.append('""')
                i += 2
                continue
            in_double = not in_double
            out.append(ch)
            i += 1
            continue

        # 文字列リテラル内はそのままコピー
        if in_single or in_double:
            out.append(ch)
            i += 1
            continue

        # ::type の cast はスキップ
        if ch == ":" and i + 1 < length and sql[i + 1] == ":":
            out.append("::")
            i += 2
            continue

        # :param を検出し ? に置換
        if ch == ":" and i + 1 < length and re.match(r"[a-zA-Z_]", sql[i + 1]):
            j = i + 2
            while j < length and re.match(r"[a-zA-Z0-9_]", sql[j]):
                j += 1
            key = sql[i + 1 : j]
            if key not in params:
                raise KeyError(f"Missing parameter: {key}")
            args.append(params[key])
            out.append("?")
            i = j
            continue

        out.append(ch)
        i += 1

    return "".join(out), args


def sql_string_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_loader_sql(fmt: str, path: str) -> str:
    literal = sql_string_literal(path)
    if fmt == "csv":
        return f"CREATE OR REPLACE TEMP VIEW input AS SELECT * FROM read_csv_auto({literal}, IGNORE_ERRORS=true)"
    if fmt == "parquet":
        return f"CREATE OR REPLACE TEMP VIEW input AS SELECT * FROM read_parquet({literal})"
    if fmt == "json":
        return f"CREATE OR REPLACE TEMP VIEW input AS SELECT * FROM read_json_auto({literal})"
    raise ValueError(f"Unsupported format: {fmt}")


def suffix_for(fmt: str) -> str:
    return ".csv" if fmt == "csv" else ".json"


def fetch_rows_in_chunks(cursor, chunk_size: int = 500) -> tuple[list[dict[str, Any]], list[str]]:
    """
    DuckDB Cursor から fetchmany を用いて行をチャンク取得し、辞書リストに変換する。
    - chunk_size: 1 回の fetchmany で取得する行数
    - 戻り値: (row_dicts, columns)
    """
    columns = [desc[0] for desc in cursor.description]
    row_dicts: list[dict[str, Any]] = []
    while True:
        batch = cursor.fetchmany(chunk_size)
        if not batch:
            break
        for row in batch:
            row_dicts.append(dict(zip(columns, row)))
    return row_dicts, columns
