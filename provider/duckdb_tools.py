from typing import Any

from dify_plugin import ToolProvider


class DuckDBToolsProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        """プロバイダー設定を使用しないため、常に許可する。"""
        return
