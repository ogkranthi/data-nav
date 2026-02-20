"""Monitoring panel — shows API call log, token usage, and prompt caching metrics."""

import streamlit as st
from core.monitoring import QueryMonitor


def render_monitoring_panel(monitor: QueryMonitor):
    """Render the monitoring section in the sidebar."""

    with st.sidebar:
        st.divider()
        st.markdown("#### Monitoring")

        summary = monitor.get_summary()

        if summary["total_calls"] == 0:
            st.caption("No API calls yet. Ask a question to start.")
            return

        # --- Key metrics ---
        col1, col2 = st.columns(2)
        col1.metric("API Calls", summary["total_calls"])
        col2.metric("Total Tokens", f"{summary['total_tokens']:,}")

        col3, col4 = st.columns(2)
        col3.metric("Avg Latency", f"{summary['avg_latency']}s")
        cache_display = f"{summary['cache_hit_rate']}%" if summary["total_cached_tokens"] > 0 else "—"
        col4.metric("Cache Hit", cache_display)

        # --- Prompt caching breakdown ---
        if summary["total_cached_tokens"] > 0:
            st.markdown(
                f'<div class="metadata-bar">'
                f'Prompt tokens: {summary["total_prompt_tokens"]:,} &nbsp;·&nbsp; '
                f'Cached: {summary["total_cached_tokens"]:,} &nbsp;·&nbsp; '
                f'Cache rate: {summary["cache_hit_rate"]}%'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            # No cached tokens detected — show helpful note
            st.markdown(
                f'<div class="metadata-bar">'
                f'Prompt tokens: {summary["total_prompt_tokens"]:,} &nbsp;·&nbsp; '
                f'Cache headers not returned (serverless). '
                f'Caching still active — check TTFT for speedup.'
                f'</div>',
                unsafe_allow_html=True,
            )

        # --- Recent calls log ---
        with st.expander("Query Log", expanded=False):
            recent = monitor.get_recent(15)
            for call in recent:
                features_str = ""
                if call.features:
                    features_str = " · ".join(call.features)

                cached_pct = 0
                if call.prompt_tokens > 0:
                    cached_pct = round((call.cached_prompt_tokens / call.prompt_tokens) * 100)

                cache_indicator = ""
                if call.cached_prompt_tokens > 0:
                    cache_indicator = f' <span class="status-badge status-pass">cached {cached_pct}%</span>'

                st.markdown(
                    f'<div class="trace-step">'
                    f'<strong>{call.endpoint}</strong> · {call.model} · {call.latency_seconds}s'
                    f'{cache_indicator}<br>'
                    f'<span style="color:#8b949e; font-size:0.7rem;">'
                    f'{call.prompt_tokens}p + {call.completion_tokens}c = {call.total_tokens} tokens'
                    f'{" · " + features_str if features_str else ""}'
                    f'</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # --- Debug: Raw Fireworks headers ---
        with st.expander("Debug: Fireworks Headers", expanded=False):
            recent = monitor.get_recent(5)
            if not recent:
                st.caption("No calls recorded yet.")
            for i, call in enumerate(recent):
                if call.fw_headers:
                    st.markdown(f"**Call {i+1}** ({call.endpoint})")
                    for k, v in call.fw_headers.items():
                        st.code(f"{k}: {v}", language="text")
                else:
                    st.markdown(
                        f"**Call {i+1}** ({call.endpoint}) — "
                        f"no fireworks-* headers returned"
                    )

        # --- Clear button ---
        if st.button("Clear Monitor", key="clear_monitor", use_container_width=True):
            monitor.clear()
            st.rerun()
