"""Dispatches tool calls to existing DataCatalog/SQLValidator/QueryExecutor."""

import json
import time
from typing import Any

from core.schema_context import DataCatalog, RELATIONSHIPS
from core.sql_validator import SQLValidator
from core.query_executor import QueryExecutor


class ToolExecutor:
    """Routes tool calls to the appropriate backend class."""

    def __init__(self, catalog: DataCatalog, validator: SQLValidator, executor: QueryExecutor):
        self.catalog = catalog
        self.validator = validator
        self.executor = executor
        self._valid_tables = None

    @property
    def valid_tables(self) -> list[str]:
        if self._valid_tables is None:
            self._valid_tables = self.catalog.get_table_names()
        return self._valid_tables

    def execute_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict:
        """Execute a tool call and return result with timing.

        Returns: {"tool_name", "arguments", "result", "latency_ms", "error"}
        """
        start = time.perf_counter()
        error = None
        result = None

        try:
            handler = {
                "list_tables": self._list_tables,
                "get_table_schema": self._get_table_schema,
                "validate_sql": self._validate_sql,
                "execute_sql": self._execute_sql,
                "get_relationships": self._get_relationships,
            }.get(tool_name)

            if handler is None:
                error = f"Unknown tool: {tool_name}"
                result = {"error": error}
            elif arguments:
                result = handler(**arguments)
            else:
                result = handler()
        except Exception as e:
            error = str(e)
            result = {"error": error}

        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        return {
            "tool_name": tool_name,
            "arguments": arguments,
            "result": result,
            "latency_ms": latency_ms,
            "error": error,
        }

    def _list_tables(self) -> list[dict]:
        tables = []
        for name in self.valid_tables:
            info = self.catalog.get_table_info(name)
            tables.append({
                "name": name,
                "description": info["description"],
                "row_count": info["row_count"],
                "column_count": len(info["columns"]),
            })
        return tables

    def _get_table_schema(self, table_name: str, include_samples: bool = True) -> dict:
        if table_name not in self.valid_tables:
            return {"error": f"Table '{table_name}' not found. Available: {self.valid_tables}"}
        info = self.catalog.get_table_info(table_name)
        result = {
            "name": info["name"],
            "description": info["description"],
            "row_count": info["row_count"],
            "columns": info["columns"],
        }
        if include_samples:
            result["sample_rows"] = self.catalog.get_sample_rows(table_name, limit=3)
        return result

    def _validate_sql(self, sql: str) -> dict:
        is_valid, issues, cleaned_sql = self.validator.validate(sql, self.valid_tables)
        return {"is_valid": is_valid, "issues": issues, "cleaned_sql": cleaned_sql}

    def _execute_sql(self, sql: str) -> dict:
        # Always validate before executing
        is_valid, issues, cleaned_sql = self.validator.validate(sql, self.valid_tables)
        if not is_valid:
            return {"error": "SQL validation failed", "issues": issues, "rows": [], "columns": []}

        exec_result = self.executor.execute(cleaned_sql)

        # Truncate large result sets to avoid blowing up context
        if exec_result["rows"] and len(exec_result["rows"]) > 50:
            exec_result["rows"] = exec_result["rows"][:50]
            exec_result["truncated"] = True
        return exec_result

    def _get_relationships(self) -> list[str]:
        return RELATIONSHIPS
