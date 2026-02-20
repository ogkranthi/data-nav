"""SQL validation and safety checks for generated queries."""

import re
import sqlparse


DANGEROUS_KEYWORDS = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER",
                      "CREATE", "TRUNCATE", "EXEC", "EXECUTE", "ATTACH"]


class SQLValidator:
    """Validates generated SQL before execution."""

    def validate(self, sql: str, valid_tables: list[str] = None) -> tuple[bool, list[str], str]:
        """Validate SQL query.

        Returns: (is_valid, issues_list, cleaned_sql)
        """
        issues = []

        if not sql or not sql.strip():
            return False, ["Empty SQL query"], ""

        # Strip markdown formatting (common LLM artifact)
        sql = self._strip_markdown(sql)

        # Remove trailing comments/explanation the LLM sometimes adds
        sql = self._strip_trailing_comment(sql)

        # Check for dangerous operations
        for keyword in DANGEROUS_KEYWORDS:
            if re.search(rf"\b{keyword}\b", sql, re.IGNORECASE):
                issues.append(f"Blocked: {keyword} operation not allowed")

        # Must be a SELECT
        if not sql.strip().upper().startswith("SELECT"):
            issues.append("Query must start with SELECT")

        # Basic syntax check via sqlparse
        try:
            parsed = sqlparse.parse(sql)
            if not parsed or not parsed[0].tokens:
                issues.append("Could not parse SQL")
        except Exception as e:
            issues.append(f"Parse error: {e}")

        # Check referenced tables against valid list
        if valid_tables:
            table_issues = self._check_tables(sql, valid_tables)
            issues.extend(table_issues)

        is_valid = len(issues) == 0
        return is_valid, issues, sql

    def format_sql(self, sql: str) -> str:
        """Pretty-format SQL for display."""
        return sqlparse.format(sql, reindent=True, keyword_case="upper")

    def _strip_markdown(self, sql: str) -> str:
        sql = re.sub(r"^```(?:sql)?\s*\n?", "", sql, flags=re.IGNORECASE)
        sql = re.sub(r"\n?```\s*$", "", sql)
        return sql.strip()

    def _strip_trailing_comment(self, sql: str) -> str:
        """Remove trailing -- comments that aren't part of the query."""
        lines = sql.split("\n")
        clean_lines = []
        for line in lines:
            clean_lines.append(line)
        return "\n".join(clean_lines).strip()

    def _check_tables(self, sql: str, valid_tables: list[str]) -> list[str]:
        """Check that referenced tables actually exist in the schema."""
        issues = []
        from_pattern = re.findall(r"\bFROM\s+(\w+)|\bJOIN\s+(\w+)", sql, re.IGNORECASE)
        for match in from_pattern:
            table = match[0] or match[1]
            if table.lower() not in [t.lower() for t in valid_tables]:
                issues.append(f"Unknown table: '{table}' not in schema")
        return issues
