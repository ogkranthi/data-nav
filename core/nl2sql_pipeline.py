"""Orchestrates the full NL2SQL pipeline: Question -> SQL -> Validate -> Execute -> Answer."""

import json

from core.llm_client import FireworksClient
from core.schema_context import DataCatalog
from core.sql_validator import SQLValidator
from core.query_executor import QueryExecutor
from core.prompt_templates import (
    build_system_prompt,
    build_json_system_prompt,
    build_user_prompt,
    build_nl_response_prompt,
    SQL_TO_NL_SYSTEM,
    JSON_RESPONSE_FORMAT,
)
from core.sql_grammar import GRAMMAR_RESPONSE_FORMAT


class NL2SQLPipeline:
    """End-to-end pipeline for natural language to SQL conversion."""

    def __init__(self, llm: FireworksClient, catalog: DataCatalog,
                 validator: SQLValidator, executor: QueryExecutor):
        self.llm = llm
        self.catalog = catalog
        self.validator = validator
        self.executor = executor
        self._schema_context = None
        self._system_prompt = None
        self._json_system_prompt = None

    @property
    def schema_context(self) -> str:
        if self._schema_context is None:
            self._schema_context = self.catalog.get_full_schema_context()
        return self._schema_context

    @property
    def system_prompt(self) -> str:
        if self._system_prompt is None:
            self._system_prompt = build_system_prompt(self.schema_context)
        return self._system_prompt

    @property
    def json_system_prompt(self) -> str:
        if self._json_system_prompt is None:
            self._json_system_prompt = build_json_system_prompt(self.schema_context)
        return self._json_system_prompt

    def run(self, question: str, use_json_mode: bool = False,
            use_grammar_mode: bool = False) -> dict:
        """Run full pipeline (non-streaming). Returns complete result dict."""
        valid_tables = self.catalog.get_table_names()

        if use_json_mode:
            return self._run_json_mode(question, valid_tables)
        if use_grammar_mode:
            return self._run_grammar_mode(question, valid_tables)

        # Step 1: Generate SQL
        user_prompt = build_user_prompt(question)
        sql, llm_meta = self.llm.generate(self.system_prompt, user_prompt)

        # Step 2: Validate
        is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Step 3: Retry once if validation fails
        if not is_valid:
            retry_prompt = build_user_prompt(question, previous_error="; ".join(issues))
            sql, llm_meta = self.llm.generate(self.system_prompt, retry_prompt)
            is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Step 4: Execute SQL
        results = None
        if is_valid:
            results = self.executor.execute(sql)

            # Step 5: Retry once if execution fails
            if results["error"]:
                retry_prompt = build_user_prompt(question, previous_error=results["error"])
                sql, llm_meta = self.llm.generate(self.system_prompt, retry_prompt)
                is_valid, issues, sql = self.validator.validate(sql, valid_tables)
                if is_valid:
                    results = self.executor.execute(sql)

        # Step 6: Generate NL answer
        nl_answer = None
        if results and not results["error"] and results["rows"]:
            nl_prompt = build_nl_response_prompt(question, sql, results["rows"])
            nl_answer, _ = self.llm.generate(SQL_TO_NL_SYSTEM, nl_prompt, temperature=0.3)

        formatted_sql = self.validator.format_sql(sql) if is_valid else sql

        return {
            "question": question,
            "generated_sql": sql,
            "formatted_sql": formatted_sql,
            "validation": {"is_valid": is_valid, "issues": issues},
            "results": results or {"columns": [], "rows": [], "row_count": 0,
                                    "execution_time_ms": 0, "error": "Validation failed"},
            "nl_answer": nl_answer,
            "metadata": llm_meta,
        }

    def _run_json_mode(self, question: str, valid_tables: list[str]) -> dict:
        """Run pipeline using Fireworks Structured Output (JSON Mode).

        The LLM returns {"sql": "...", "explanation": "..."} guaranteed by schema.
        This skips the separate NL answer generation call — the explanation IS the answer.
        """
        user_prompt = build_user_prompt(question)

        raw_json, llm_meta = self.llm.generate(
            self.json_system_prompt, user_prompt,
            response_format=JSON_RESPONSE_FORMAT,
        )
        llm_meta["structured_output"] = True
        llm_meta["raw_json_response"] = raw_json

        # Parse the structured JSON response
        sql, explanation = _parse_json_response(raw_json)

        if not sql:
            return {
                "question": question,
                "generated_sql": raw_json,
                "formatted_sql": raw_json,
                "validation": {"is_valid": False, "issues": ["Failed to parse JSON response"]},
                "results": {"columns": [], "rows": [], "row_count": 0,
                            "execution_time_ms": 0, "error": "JSON parse error"},
                "nl_answer": None,
                "metadata": llm_meta,
            }

        # Validate
        is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Retry once if validation fails (fall back to non-JSON for retry)
        if not is_valid:
            retry_prompt = build_user_prompt(question, previous_error="; ".join(issues))
            raw_json, llm_meta_retry = self.llm.generate(
                self.json_system_prompt, retry_prompt,
                response_format=JSON_RESPONSE_FORMAT,
            )
            llm_meta_retry["structured_output"] = True
            sql_retry, explanation_retry = _parse_json_response(raw_json)
            if sql_retry:
                sql = sql_retry
                explanation = explanation_retry
                is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Execute
        results = None
        if is_valid:
            results = self.executor.execute(sql)

            if results["error"]:
                retry_prompt = build_user_prompt(question, previous_error=results["error"])
                raw_json, _ = self.llm.generate(
                    self.json_system_prompt, retry_prompt,
                    response_format=JSON_RESPONSE_FORMAT,
                )
                sql_retry, explanation_retry = _parse_json_response(raw_json)
                if sql_retry:
                    sql = sql_retry
                    explanation = explanation_retry
                    is_valid, issues, sql = self.validator.validate(sql, valid_tables)
                    if is_valid:
                        results = self.executor.execute(sql)

        # Build NL answer from results + explanation
        nl_answer = explanation
        if results and not results["error"] and results["rows"]:
            nl_prompt = build_nl_response_prompt(question, sql, results["rows"])
            nl_answer, _ = self.llm.generate(SQL_TO_NL_SYSTEM, nl_prompt, temperature=0.3)

        formatted_sql = self.validator.format_sql(sql) if is_valid else sql

        return {
            "question": question,
            "generated_sql": sql,
            "formatted_sql": formatted_sql,
            "validation": {"is_valid": is_valid, "issues": issues},
            "results": results or {"columns": [], "rows": [], "row_count": 0,
                                    "execution_time_ms": 0, "error": "Validation failed"},
            "nl_answer": nl_answer,
            "metadata": llm_meta,
        }

    def _run_grammar_mode(self, question: str, valid_tables: list[str]) -> dict:
        """Run pipeline using Fireworks Grammar Mode (GBNF).

        The model is constrained at the decoding level to only produce
        syntactically valid SQLite SELECT statements. No parsing needed —
        the raw output IS the SQL.
        """
        user_prompt = build_user_prompt(question)

        sql, llm_meta = self.llm.generate(
            self.system_prompt, user_prompt,
            response_format=GRAMMAR_RESPONSE_FORMAT,
        )
        llm_meta["grammar_mode"] = True

        # Validate (grammar guarantees syntax, but we still check table/column names)
        is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Retry once if validation fails
        if not is_valid:
            retry_prompt = build_user_prompt(question, previous_error="; ".join(issues))
            sql, llm_meta = self.llm.generate(
                self.system_prompt, retry_prompt,
                response_format=GRAMMAR_RESPONSE_FORMAT,
            )
            llm_meta["grammar_mode"] = True
            is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        # Execute
        results = None
        if is_valid:
            results = self.executor.execute(sql)

            if results["error"]:
                retry_prompt = build_user_prompt(question, previous_error=results["error"])
                sql, llm_meta = self.llm.generate(
                    self.system_prompt, retry_prompt,
                    response_format=GRAMMAR_RESPONSE_FORMAT,
                )
                llm_meta["grammar_mode"] = True
                is_valid, issues, sql = self.validator.validate(sql, valid_tables)
                if is_valid:
                    results = self.executor.execute(sql)

        # Generate NL answer
        nl_answer = None
        if results and not results["error"] and results["rows"]:
            nl_prompt = build_nl_response_prompt(question, sql, results["rows"])
            nl_answer, _ = self.llm.generate(SQL_TO_NL_SYSTEM, nl_prompt, temperature=0.3)

        formatted_sql = self.validator.format_sql(sql) if is_valid else sql

        return {
            "question": question,
            "generated_sql": sql,
            "formatted_sql": formatted_sql,
            "validation": {"is_valid": is_valid, "issues": issues},
            "results": results or {"columns": [], "rows": [], "row_count": 0,
                                    "execution_time_ms": 0, "error": "Validation failed"},
            "nl_answer": nl_answer,
            "metadata": llm_meta,
        }

    def generate_sql_stream(self, question: str):
        """Stream SQL generation token by token. Yields (token, metadata).

        The final yield has token=None and includes the complete response.
        Validation and execution happen after streaming completes.
        """
        user_prompt = build_user_prompt(question)
        yield from self.llm.generate_stream(self.system_prompt, user_prompt)

    def validate_and_execute(self, sql: str, question: str) -> dict:
        """Validate and execute SQL after streaming generation completes."""
        valid_tables = self.catalog.get_table_names()
        is_valid, issues, sql = self.validator.validate(sql, valid_tables)

        results = None
        if is_valid:
            results = self.executor.execute(sql)

            if results["error"]:
                retry_prompt = build_user_prompt(question, previous_error=results["error"])
                sql, _ = self.llm.generate(self.system_prompt, retry_prompt)
                is_valid, issues, sql = self.validator.validate(sql, valid_tables)
                if is_valid:
                    results = self.executor.execute(sql)

        nl_answer = None
        if results and not results["error"] and results["rows"]:
            nl_prompt = build_nl_response_prompt(question, sql, results["rows"])
            nl_answer, _ = self.llm.generate(SQL_TO_NL_SYSTEM, nl_prompt, temperature=0.3)

        formatted_sql = self.validator.format_sql(sql) if is_valid else sql

        return {
            "generated_sql": sql,
            "formatted_sql": formatted_sql,
            "validation": {"is_valid": is_valid, "issues": issues},
            "results": results or {"columns": [], "rows": [], "row_count": 0,
                                    "execution_time_ms": 0, "error": "Validation failed"},
            "nl_answer": nl_answer,
        }


def _parse_json_response(raw: str) -> tuple[str, str]:
    """Parse a JSON-mode response into (sql, explanation).

    Returns ("", "") if parsing fails.
    """
    try:
        data = json.loads(raw)
        sql = data.get("sql", "").strip()
        explanation = data.get("explanation", "").strip()
        return sql, explanation
    except (json.JSONDecodeError, AttributeError):
        return "", ""
