"""Evaluation harness for NL2SQL accuracy testing."""

import json
import os
import sqlite3
import time

from config import Config


def load_test_cases() -> list[dict]:
    path = os.path.join(os.path.dirname(__file__), "test_cases.json")
    with open(path, "r") as f:
        return json.load(f)


def _execute_sql(db_path: str, sql: str) -> tuple[list[dict] | None, str | None]:
    """Execute SQL and return (rows, error)."""
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(sql)
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return rows, None
    except Exception as e:
        return None, str(e)


def _values_match(generated_rows: list[dict], expected_rows: list[dict],
                  tolerance: float = 0.01) -> bool:
    """Compare result sets by values, ignoring column name differences.

    Checks that each row in expected has a matching row in generated
    with the same values (order-insensitive within each row).
    """
    if len(generated_rows) != len(expected_rows):
        return False

    def normalize(v):
        if isinstance(v, float):
            return round(v, 2)
        return v

    def row_values(row: dict) -> list:
        return sorted(str(normalize(v)) for v in row.values())

    gen_sorted = sorted(row_values(r) for r in generated_rows)
    exp_sorted = sorted(row_values(r) for r in expected_rows)

    for gen_row, exp_row in zip(gen_sorted, exp_sorted):
        if gen_row != exp_row:
            return False
    return True


def run_evaluation(pipeline) -> dict:
    """Run all test cases against the pipeline and compute metrics."""
    test_cases = load_test_cases()
    db_path = Config.DB_PATH
    results = []

    for tc in test_cases:
        start = time.perf_counter()
        try:
            result = pipeline.run(tc["question"])
            elapsed = time.perf_counter() - start

            sql_valid = result["validation"]["is_valid"]
            sql_executes = result["results"]["error"] is None
            generated_rows = result["results"]["rows"] if sql_executes else None

            # Run expected SQL and compare actual data
            result_match = False
            expected_sql = tc.get("expected_sql")
            if expected_sql and generated_rows is not None:
                expected_rows, exp_err = _execute_sql(db_path, expected_sql)
                if expected_rows is not None:
                    result_match = _values_match(generated_rows, expected_rows)

            results.append({
                "id": tc["id"],
                "question": tc["question"],
                "difficulty": tc["difficulty"],
                "generated_sql": result["generated_sql"],
                "expected_sql": expected_sql or "",
                "sql_valid": sql_valid,
                "sql_executes": sql_executes,
                "result_match": result_match,
                "row_count": result["results"]["row_count"],
                "latency": round(elapsed, 2),
                "error": result["results"].get("error"),
            })
        except Exception as e:
            results.append({
                "id": tc["id"],
                "question": tc["question"],
                "difficulty": tc["difficulty"],
                "generated_sql": "",
                "expected_sql": tc.get("expected_sql", ""),
                "sql_valid": False,
                "sql_executes": False,
                "result_match": False,
                "row_count": 0,
                "latency": round(time.perf_counter() - start, 2),
                "error": str(e),
            })

    total = len(results)
    valid_count = sum(1 for r in results if r["sql_valid"])
    exec_count = sum(1 for r in results if r["sql_executes"])
    match_count = sum(1 for r in results if r["result_match"])

    summary = {
        "total_cases": total,
        "sql_validity_rate": round(valid_count / total * 100, 1),
        "execution_success_rate": round(exec_count / total * 100, 1),
        "result_accuracy": round(match_count / total * 100, 1),
        "avg_latency": round(sum(r["latency"] for r in results) / total, 2),
    }

    return {"results": results, "summary": summary}
