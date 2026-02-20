"""Display component for agentic tool call traces (Querybook-style)."""

import json
import streamlit as st
import pandas as pd


def render_tool_trace(tool_trace: list[dict]):
    """Render the full tool call trace as a vertical timeline."""
    if not tool_trace:
        return

    for call in tool_trace:
        tool_name = call["tool_name"]
        latency = call["latency_ms"]
        iteration = call["iteration"]
        error = call.get("error")

        css_class = "trace-step-error" if error else "trace-step-active"
        args_preview = ""
        if call["arguments"]:
            args_preview = ", ".join(f"{k}={_truncate(v)}" for k, v in call["arguments"].items())

        st.markdown(
            f'<div class="trace-step {css_class}">'
            f'<strong>Step {iteration}</strong> &nbsp; '
            f'<code>{tool_name}({args_preview})</code> &nbsp; '
            f'<span class="cell-meta">{latency}ms</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Show detailed result in an expander
        result = call["result"]
        with st.expander("Show result", expanded=bool(error)):
            if tool_name == "execute_sql" and isinstance(result, dict) and result.get("rows"):
                df = pd.DataFrame(result["rows"])
                st.dataframe(df, use_container_width=True, height=200, hide_index=True)
                st.caption(f"{result.get('row_count', len(result['rows']))} rows, {result.get('execution_time_ms', 0)}ms")
            elif tool_name == "list_tables" and isinstance(result, list):
                df = pd.DataFrame(result)
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.code(json.dumps(result, indent=2, default=str), language="json")

            if error:
                st.error(f"Error: {error}")


def render_tool_trace_live(event_type: str, event_data: dict):
    """Render a single tool call event during streaming."""
    if event_type == "tool_call_start":
        args_str = json.dumps(event_data.get("arguments", {}), default=str)
        st.markdown(
            f'<div class="trace-step trace-step-active">'
            f'<strong>Step {event_data["iteration"]}</strong> &nbsp; '
            f'Calling <code>{event_data["tool_name"]}({args_str})</code>...'
            f'</div>',
            unsafe_allow_html=True,
        )
    elif event_type == "tool_call_end":
        latency = event_data.get("latency_ms", 0)
        error = event_data.get("error")
        if error:
            st.markdown(
                f'<div class="trace-step trace-step-error">'
                f'Error: {error} &nbsp; <span class="cell-meta">{latency}ms</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="trace-step">'
                f'Completed &nbsp; <span class="cell-meta">{latency}ms</span>'
                f'</div>',
                unsafe_allow_html=True,
            )


def render_agentic_metrics(metadata: dict):
    """Render agentic-specific metrics (kept for backward compatibility)."""
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Iterations", metadata.get("iterations", "N/A"))
    col2.metric("Tool Calls", metadata.get("total_tool_calls", "N/A"))
    col3.metric("Total Latency", f"{metadata.get('total_latency_seconds', 'N/A')}s")
    col4.metric("Total Tokens", metadata.get("total_tokens", "N/A"))


def _truncate(value, max_len=40):
    """Truncate a value for display in trace step headers."""
    s = str(value)
    return s if len(s) <= max_len else s[:max_len] + "..."
