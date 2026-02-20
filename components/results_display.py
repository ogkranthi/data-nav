"""Display component for SQL results — Querybook-style notebook cells."""

import streamlit as st
import pandas as pd


def render_query_result(result: dict):
    """Render a query result as vertical notebook cells (Querybook-style).

    Layout: SQL cell → Results cell → Metadata bar (all inline, no tabs).
    """

    metadata = result.get("metadata", {})

    # --- Structured Output Cell (JSON Mode) ---
    raw_json = metadata.get("raw_json_response")
    if raw_json:
        st.markdown(
            '<div class="cell-header">Structured Output '
            '<span class="status-badge status-pass">JSON Mode</span></div>',
            unsafe_allow_html=True,
        )
        st.code(raw_json, language="json")

    # --- SQL Cell ---
    sql = result.get("formatted_sql", result.get("generated_sql", ""))
    if sql:
        grammar_mode = metadata.get("grammar_mode")
        if raw_json:
            header_label = "Extracted SQL"
        elif grammar_mode:
            header_label = "SQL <span class=\"status-badge status-pass\">Grammar Mode</span>"
        else:
            header_label = "SQL"
        st.markdown(f'<div class="cell-header">{header_label}</div>', unsafe_allow_html=True)
        st.code(sql, language="sql")

        validation = result.get("validation", {})
        if validation.get("is_valid"):
            st.markdown(
                '<span class="status-badge status-pass">&#10003; Valid</span>',
                unsafe_allow_html=True,
            )
        elif validation.get("issues"):
            for issue in validation["issues"]:
                st.markdown(
                    f'<span class="status-badge status-warn">&#9888; {issue}</span>',
                    unsafe_allow_html=True,
                )

    # --- Results Cell ---
    results_data = result.get("results", {})
    if results_data.get("error"):
        st.markdown('<div class="cell-header">Results</div>', unsafe_allow_html=True)
        st.error(f"Execution error: {results_data['error']}")
    elif results_data.get("rows"):
        row_count = results_data.get("row_count", len(results_data["rows"]))
        exec_ms = results_data.get("execution_time_ms", "—")
        st.markdown(
            f'<div class="cell-header">Results '
            f'<span class="cell-meta">{row_count} rows · {exec_ms}ms</span></div>',
            unsafe_allow_html=True,
        )
        df = pd.DataFrame(results_data["rows"])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="cell-header">Results</div>', unsafe_allow_html=True)
        st.info("Query returned no results.")

    # --- Metadata Bar ---
    _render_metadata_bar(metadata, results_data)


def render_agentic_result(result: dict):
    """Render an agentic pipeline result as vertical notebook cells."""
    from components.tool_trace_display import render_tool_trace

    # --- Agent Trace Cell ---
    tool_trace = result.get("tool_trace", [])
    if tool_trace:
        meta = result.get("metadata", {})
        iterations = meta.get("iterations", "—")
        calls = meta.get("total_tool_calls", len(tool_trace))
        st.markdown(
            f'<div class="cell-header">Agent Trace '
            f'<span class="cell-meta">{iterations} iterations · {calls} tool calls</span></div>',
            unsafe_allow_html=True,
        )
        render_tool_trace(tool_trace)

    # --- SQL Cell ---
    sql = result.get("formatted_sql") or result.get("generated_sql")
    if sql:
        st.markdown('<div class="cell-header">SQL</div>', unsafe_allow_html=True)
        st.code(sql, language="sql")

    # --- Results Cell ---
    results_data = result.get("results")
    if results_data is None:
        pass  # No results section needed
    elif results_data.get("error"):
        st.markdown('<div class="cell-header">Results</div>', unsafe_allow_html=True)
        st.error(f"Execution error: {results_data['error']}")
    elif results_data.get("rows"):
        row_count = results_data.get("row_count", len(results_data["rows"]))
        st.markdown(
            f'<div class="cell-header">Results '
            f'<span class="cell-meta">{row_count} rows</span></div>',
            unsafe_allow_html=True,
        )
        df = pd.DataFrame(results_data["rows"])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="cell-header">Results</div>', unsafe_allow_html=True)
        st.info("Query returned no results.")

    # --- Metadata Bar ---
    metadata = result.get("metadata", {})
    _render_agentic_metadata_bar(metadata)


def _render_metadata_bar(metadata: dict, results_data: dict):
    """Compact single-line metadata bar below results."""
    # Feature badges
    badges = []
    if metadata.get("structured_output"):
        badges.append('<span class="status-badge status-pass">JSON Mode</span>')
    if metadata.get("grammar_mode"):
        badges.append('<span class="status-badge status-pass">Grammar Mode</span>')
    if metadata.get("session_id"):
        badges.append('<span class="status-badge status-pass">Cached</span>')
    if badges:
        st.markdown(" ".join(badges), unsafe_allow_html=True)

    parts = []
    model = metadata.get("model")
    if model:
        parts.append(f"Model: {model}")

    ttft = metadata.get("ttft") or metadata.get("latency_seconds")
    if ttft is not None:
        parts.append(f"TTFT: {ttft}s")

    latency = metadata.get("total_time") or metadata.get("latency_seconds")
    if latency is not None:
        parts.append(f"Latency: {latency}s")

    tokens = metadata.get("total_tokens")
    if tokens is not None:
        prompt_t = metadata.get("prompt_tokens", "")
        comp_t = metadata.get("completion_tokens", "")
        token_str = f"Tokens: {tokens}"
        if prompt_t and comp_t:
            token_str += f" ({prompt_t}p + {comp_t}c)"
        parts.append(token_str)

    cached = metadata.get("cached_prompt_tokens", 0)
    if cached and cached > 0:
        prompt_t = metadata.get("prompt_tokens", 0) or metadata.get("fw_prompt_tokens", 0)
        pct = round((cached / prompt_t) * 100) if prompt_t else 0
        parts.append(f"Cached: {cached} tokens ({pct}%)")

    if parts:
        bar_text = " &nbsp;·&nbsp; ".join(parts)
        st.markdown(
            f'<div class="metadata-bar">{bar_text}</div>',
            unsafe_allow_html=True,
        )

    # Debug: show Fireworks response headers if present
    fw_headers = metadata.get("fw_headers")
    if fw_headers:
        with st.expander("Fireworks Headers", expanded=False):
            for k, v in fw_headers.items():
                st.code(f"{k}: {v}", language="text")


def _render_agentic_metadata_bar(metadata: dict):
    """Compact single-line metadata bar for agentic results."""
    # Feature badges
    badges = []
    if metadata.get("session_id"):
        badges.append('<span class="status-badge status-pass">Cached</span>')
    if badges:
        st.markdown(" ".join(badges), unsafe_allow_html=True)

    parts = []
    model = metadata.get("model")
    if model:
        parts.append(f"Model: {model}")

    iterations = metadata.get("iterations")
    if iterations is not None:
        parts.append(f"Iterations: {iterations}")

    tool_calls = metadata.get("total_tool_calls")
    if tool_calls is not None:
        parts.append(f"Tool calls: {tool_calls}")

    latency = metadata.get("total_latency_seconds")
    if latency is not None:
        parts.append(f"Latency: {latency}s")

    tokens = metadata.get("total_tokens")
    if tokens is not None:
        prompt_t = metadata.get("total_prompt_tokens", "")
        comp_t = metadata.get("total_completion_tokens", "")
        token_str = f"Tokens: {tokens}"
        if prompt_t and comp_t:
            token_str += f" ({prompt_t}p + {comp_t}c)"
        parts.append(token_str)

    if parts:
        bar_text = " &nbsp;·&nbsp; ".join(parts)
        st.markdown(
            f'<div class="metadata-bar">{bar_text}</div>',
            unsafe_allow_html=True,
        )
