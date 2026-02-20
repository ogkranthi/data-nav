"""Agentic NL2SQL pipeline using Fireworks function calling."""

import json
import re
import time
import uuid
from typing import Generator

from core.llm_client import FireworksClient
from core.tool_definitions import TOOL_SCHEMAS, AGENTIC_SYSTEM_PROMPT
from core.tool_executor import ToolExecutor
from core.schema_context import DataCatalog
from core.sql_validator import SQLValidator
from core.query_executor import QueryExecutor

MAX_ITERATIONS = 10

# Tool names the model is allowed to call
VALID_TOOL_NAMES = {s["function"]["name"] for s in TOOL_SCHEMAS}


class AgenticPipeline:
    """NL2SQL pipeline where the LLM decides its own workflow via tool calls.

    The LLM receives tool definitions and iterates: calling tools to explore
    the schema, validate SQL, and execute queries until it produces a final
    text answer.

    Includes a fallback parser for models that emit tool calls as JSON text
    instead of using the structured function calling API.
    """

    def __init__(self, llm: FireworksClient, catalog: DataCatalog,
                 validator: SQLValidator, executor: QueryExecutor):
        self.llm = llm
        self.tool_executor = ToolExecutor(catalog, validator, executor)

    def run(self, question: str, temperature: float = 0.0) -> dict:
        """Run the agentic loop to completion. Returns full result dict."""
        start = time.perf_counter()

        messages = [
            {"role": "system", "content": AGENTIC_SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        tool_trace = []
        last_sql = None
        last_results = None
        total_prompt_tokens = 0
        total_completion_tokens = 0
        answer = ""

        for iteration in range(1, MAX_ITERATIONS + 1):
            response = self.llm.generate_with_tools(
                messages=messages,
                tools=TOOL_SCHEMAS,
                temperature=temperature,
            )

            choice = response.choices[0]
            message = choice.message

            if response.usage:
                total_prompt_tokens += response.usage.prompt_tokens
                total_completion_tokens += response.usage.completion_tokens

            # --- Determine tool calls (structured or text-fallback) ---
            structured_calls = message.tool_calls or []
            text_calls = []

            if not structured_calls and message.content:
                text_calls = _parse_text_tool_calls(message.content)

            if not structured_calls and not text_calls:
                # Genuine text answer — we're done
                answer = message.content or ""
                break

            if structured_calls:
                # Standard path: model used the function calling API properly
                messages.append(_serialize_assistant_message(message))

                for tool_call in structured_calls:
                    fn_name = tool_call.function.name
                    try:
                        fn_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        fn_args = {}

                    tool_result = self.tool_executor.execute_tool(fn_name, fn_args)
                    tool_trace.append({
                        "iteration": iteration,
                        "tool_name": fn_name,
                        "arguments": fn_args,
                        "result": tool_result["result"],
                        "latency_ms": tool_result["latency_ms"],
                        "error": tool_result["error"],
                    })

                    if fn_name == "execute_sql" and not tool_result["error"]:
                        last_sql = fn_args.get("sql")
                        last_results = tool_result["result"]

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(tool_result["result"], default=str),
                    })
            else:
                # Fallback path: model emitted tool call as text
                synthetic_calls = []
                for tc in text_calls:
                    tc_id = f"call_{uuid.uuid4().hex[:8]}"
                    synthetic_calls.append({
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"]),
                        },
                    })

                messages.append({
                    "role": "assistant",
                    "content": "",
                    "tool_calls": synthetic_calls,
                })

                for tc, sc in zip(text_calls, synthetic_calls):
                    fn_name = tc["name"]
                    fn_args = tc["arguments"]

                    tool_result = self.tool_executor.execute_tool(fn_name, fn_args)
                    tool_trace.append({
                        "iteration": iteration,
                        "tool_name": fn_name,
                        "arguments": fn_args,
                        "result": tool_result["result"],
                        "latency_ms": tool_result["latency_ms"],
                        "error": tool_result["error"],
                    })

                    if fn_name == "execute_sql" and not tool_result["error"]:
                        last_sql = fn_args.get("sql")
                        last_results = tool_result["result"]

                    messages.append({
                        "role": "tool",
                        "tool_call_id": sc["id"],
                        "content": json.dumps(tool_result["result"], default=str),
                    })
        else:
            answer = f"Reached maximum iterations ({MAX_ITERATIONS}). Partial results may be available in the tool trace."

        total_latency = time.perf_counter() - start

        return {
            "question": question,
            "answer": answer.strip(),
            "tool_trace": tool_trace,
            "generated_sql": last_sql,
            "formatted_sql": self.tool_executor.validator.format_sql(last_sql) if last_sql else None,
            "results": last_results,
            "iterations": min(iteration, MAX_ITERATIONS),
            "total_tool_calls": len(tool_trace),
            "metadata": {
                "model": self.llm.model_key,
                "total_prompt_tokens": total_prompt_tokens,
                "total_completion_tokens": total_completion_tokens,
                "total_tokens": total_prompt_tokens + total_completion_tokens,
                "total_latency_seconds": round(total_latency, 3),
                "iterations": min(iteration, MAX_ITERATIONS),
                "total_tool_calls": len(tool_trace),
            },
        }

    def run_stream(self, question: str, temperature: float = 0.0) -> Generator:
        """Streaming version that yields events for real-time UI rendering.

        Yields:
            ("tool_call_start", {"iteration", "tool_name", "arguments"})
            ("tool_call_end", {"iteration", "tool_name", "result", "latency_ms", "error"})
            ("text_token", {"token"})
            ("done", {full result dict})
        """
        start = time.perf_counter()

        messages = [
            {"role": "system", "content": AGENTIC_SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        tool_trace = []
        last_sql = None
        last_results = None
        total_prompt_tokens = 0
        total_completion_tokens = 0
        answer = ""

        for iteration in range(1, MAX_ITERATIONS + 1):
            response = self.llm.generate_with_tools(
                messages=messages,
                tools=TOOL_SCHEMAS,
                temperature=temperature,
            )

            choice = response.choices[0]
            message = choice.message

            if response.usage:
                total_prompt_tokens += response.usage.prompt_tokens
                total_completion_tokens += response.usage.completion_tokens

            # --- Determine tool calls (structured or text-fallback) ---
            structured_calls = message.tool_calls or []
            text_calls = []

            if not structured_calls and message.content:
                text_calls = _parse_text_tool_calls(message.content)

            if not structured_calls and not text_calls:
                answer = message.content or ""
                for chunk in _chunk_text(answer):
                    yield ("text_token", {"token": chunk})
                break

            # Build the list of calls to execute (unified for both paths)
            calls_to_run = []
            if structured_calls:
                messages.append(_serialize_assistant_message(message))
                for tc in structured_calls:
                    fn_name = tc.function.name
                    try:
                        fn_args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        fn_args = {}
                    calls_to_run.append({"id": tc.id, "name": fn_name, "arguments": fn_args})
            else:
                synthetic_calls = []
                for tc in text_calls:
                    tc_id = f"call_{uuid.uuid4().hex[:8]}"
                    synthetic_calls.append({
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"]),
                        },
                    })
                    calls_to_run.append({"id": tc_id, "name": tc["name"], "arguments": tc["arguments"]})

                messages.append({
                    "role": "assistant",
                    "content": "",
                    "tool_calls": synthetic_calls,
                })

            for call in calls_to_run:
                fn_name = call["name"]
                fn_args = call["arguments"]

                yield ("tool_call_start", {
                    "iteration": iteration,
                    "tool_name": fn_name,
                    "arguments": fn_args,
                })

                tool_result = self.tool_executor.execute_tool(fn_name, fn_args)

                tool_trace.append({
                    "iteration": iteration,
                    "tool_name": fn_name,
                    "arguments": fn_args,
                    "result": tool_result["result"],
                    "latency_ms": tool_result["latency_ms"],
                    "error": tool_result["error"],
                })

                if fn_name == "execute_sql" and not tool_result["error"]:
                    last_sql = fn_args.get("sql")
                    last_results = tool_result["result"]

                yield ("tool_call_end", {
                    "iteration": iteration,
                    "tool_name": fn_name,
                    "result": tool_result["result"],
                    "latency_ms": tool_result["latency_ms"],
                    "error": tool_result["error"],
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(tool_result["result"], default=str),
                })
        else:
            answer = f"Reached maximum iterations ({MAX_ITERATIONS})."
            yield ("text_token", {"token": answer})

        total_latency = time.perf_counter() - start

        yield ("done", {
            "question": question,
            "answer": answer.strip(),
            "tool_trace": tool_trace,
            "generated_sql": last_sql,
            "formatted_sql": self.tool_executor.validator.format_sql(last_sql) if last_sql else None,
            "results": last_results,
            "iterations": min(iteration, MAX_ITERATIONS),
            "total_tool_calls": len(tool_trace),
            "metadata": {
                "model": self.llm.model_key,
                "total_prompt_tokens": total_prompt_tokens,
                "total_completion_tokens": total_completion_tokens,
                "total_tokens": total_prompt_tokens + total_completion_tokens,
                "total_latency_seconds": round(total_latency, 3),
                "iterations": min(iteration, MAX_ITERATIONS),
                "total_tool_calls": len(tool_trace),
            },
        })


def _parse_text_tool_calls(content: str) -> list[dict]:
    """Detect tool calls embedded as JSON text when the model doesn't use
    the structured function calling API.

    Handles formats like:
      {"type": "function", "name": "list_tables", "parameters": {}}
      {"name": "get_table_schema", "arguments": {"table_name": "trips"}}
      ```json\n{...}\n```
    """
    calls = []

    # Try the whole content as a single JSON object
    calls = _try_parse_json_tool_call(content.strip())
    if calls:
        return calls

    # Try to find JSON in code blocks
    code_blocks = re.findall(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', content)
    for block in code_blocks:
        parsed = _try_parse_json_tool_call(block.strip())
        if parsed:
            calls.extend(parsed)
    if calls:
        return calls

    # Try to find bare JSON objects in the text
    json_candidates = re.findall(r'\{[^{}]*"name"\s*:\s*"[^"]+?"[^{}]*\}', content)
    for candidate in json_candidates:
        parsed = _try_parse_json_tool_call(candidate.strip())
        if parsed:
            calls.extend(parsed)

    return calls


def _try_parse_json_tool_call(text: str) -> list[dict]:
    """Try to parse a single JSON string as a tool call."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []

    if isinstance(data, dict) and data.get("name") in VALID_TOOL_NAMES:
        args = data.get("parameters") or data.get("arguments") or {}
        return [{"name": data["name"], "arguments": args}]

    if isinstance(data, list):
        calls = []
        for item in data:
            if isinstance(item, dict) and item.get("name") in VALID_TOOL_NAMES:
                args = item.get("parameters") or item.get("arguments") or {}
                calls.append({"name": item["name"], "arguments": args})
        return calls

    return []


def _serialize_assistant_message(message) -> dict:
    """Convert a ChatCompletionMessage with tool_calls to a dict for the messages list."""
    msg = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        msg["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in message.tool_calls
        ]
    return msg


def _chunk_text(text: str, chunk_size: int = 4) -> Generator:
    """Split text into small chunks for simulated streaming."""
    for i in range(0, len(text), chunk_size):
        yield text[i:i + chunk_size]
