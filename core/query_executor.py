"""Safe SQL execution against SQLite database."""

import sqlite3
import time


class QueryExecutor:
    """Executes validated SQL against the SQLite database."""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def execute(self, sql: str, timeout: int = 10) -> dict:
        """Execute SQL and return results with metadata.

        Returns dict with: columns, rows, row_count, execution_time_ms, error
        """
        start = time.perf_counter()
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=timeout)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(sql)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = [dict(row) for row in cursor.fetchall()]
            execution_time = (time.perf_counter() - start) * 1000

            return {
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "execution_time_ms": round(execution_time, 2),
                "error": None,
            }
        except Exception as e:
            return {
                "columns": [],
                "rows": [],
                "row_count": 0,
                "execution_time_ms": round((time.perf_counter() - start) * 1000, 2),
                "error": str(e),
            }
        finally:
            if conn:
                conn.close()
