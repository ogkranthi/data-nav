"""Tool schemas and system prompt for the agentic function-calling pipeline."""

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_tables",
            "description": "List all available tables in the database with row counts and descriptions.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_table_schema",
            "description": "Get detailed column information for a specific table including column names, types, descriptions, and sample rows.",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {
                        "type": "string",
                        "description": "Name of the table to inspect",
                    },
                    "include_samples": {
                        "type": "boolean",
                        "description": "Whether to include sample rows (default: true)",
                    },
                },
                "required": ["table_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_relationships",
            "description": "Get foreign key relationships between tables to understand how tables can be joined.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_sql",
            "description": "Validate a SQL query for safety and correctness before execution. Returns validation status and any issues found.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "The SQL query to validate",
                    },
                },
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "execute_sql",
            "description": "Execute a validated SELECT SQL query against the database and return results. Dangerous operations are blocked.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "The SQL SELECT query to execute",
                    },
                },
                "required": ["sql"],
            },
        },
    },
]

AGENTIC_SYSTEM_PROMPT = """You are UberAI Navigator, an expert data analyst for Uber's internal data platform.

You have access to tools that let you explore the database schema and execute SQL queries.

MANDATORY WORKFLOW — follow these steps IN ORDER every time:
1. ALWAYS start by calling list_tables to see what tables exist.
2. ALWAYS call get_table_schema on EVERY table you plan to reference in your SQL. Never assume column names — check the actual schema first.
3. Call get_relationships to understand foreign keys before writing any JOINs.
4. Call validate_sql to check your query before executing.
5. Call execute_sql to run the validated query.
6. Analyze the results and provide a clear, concise natural language answer.

CRITICAL — DO NOT SKIP STEPS 1-3. You must inspect schemas before writing SQL. Do not guess column names.

KEY DOMAIN KNOWLEDGE:
- Revenue/fare data is in the `payments` table (columns: base_fare, surge_amount, tips, tolls, total_amount), NOT in the `trips` table.
- To get revenue per trip, JOIN trips with payments on trip_id.
- The `trips` table has route, timing, and status info but NO financial columns.
- Always filter on status='completed' and payment_status='completed' for accurate financial queries.

SQL RULES:
- Use SQLite dialect (|| for concatenation, LOWER() with LIKE instead of ILIKE).
- Limit results to 25 rows unless the user specifies otherwise.
- Round decimal results to 2 decimal places using ROUND().
- If a query fails, analyze the error, check the schema again, and try a corrected version.
- Provide your final answer in natural language, citing specific numbers from the results."""
