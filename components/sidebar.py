"""Sidebar component: model settings and schema browser (Querybook-style)."""

import streamlit as st
from core.schema_context import DataCatalog
from config import Config


def render_sidebar(catalog: DataCatalog):
    """Render the sidebar with settings and schema browser."""

    with st.sidebar:
        # --- Settings ---
        st.markdown("#### Settings")

        model = st.selectbox(
            "Model",
            options=list(Config.SUPPORTED_MODELS.keys()),
            index=list(Config.SUPPORTED_MODELS.keys()).index(
                st.session_state.get("model", Config.FIREWORKS_MODEL)
            ) if st.session_state.get("model", Config.FIREWORKS_MODEL) in Config.SUPPORTED_MODELS else 0,
            key="model_selector",
            help="Switch models to compare speed vs. accuracy",
        )
        st.session_state["model"] = model

        col_a, col_b = st.columns(2)
        with col_a:
            st.slider(
                "Temperature", 0.0, 1.0, 0.0, 0.1,
                key="temperature",
                help="0.0 = deterministic, higher = more creative",
            )
        with col_b:
            st.toggle("Streaming", value=True, key="use_streaming",
                       help="Stream tokens for fast time-to-first-token")

        st.divider()

        # --- Pipeline Mode ---
        st.markdown("#### Pipeline Mode")
        pipeline_mode = st.radio(
            "Mode",
            options=["Direct SQL", "Agentic (Function Calling)"],
            index=0,
            key="pipeline_mode",
            help="Direct SQL: one-shot generation. Agentic: LLM uses tools to explore, validate, and execute.",
            label_visibility="collapsed",
        )

        if pipeline_mode == "Agentic (Function Calling)":
            fc_models = list(Config.FUNCTION_CALLING_MODELS.keys())
            default_idx = fc_models.index(Config.FIREWORKS_AGENTIC_MODEL) if Config.FIREWORKS_AGENTIC_MODEL in fc_models else 0
            agentic_model = st.selectbox(
                "Agentic Model",
                options=fc_models,
                index=default_idx,
                key="agentic_model_selector",
                help="Models optimized for function calling",
            )
            st.session_state["agentic_model"] = agentic_model

        st.divider()

        # --- Fireworks Features ---
        st.markdown("#### Fireworks Features")

        col_j, col_c = st.columns(2)
        with col_j:
            st.toggle(
                "JSON Mode",
                value=False,
                key="use_json_mode",
                help="Structured Output: LLM returns guaranteed JSON {sql, explanation}. Eliminates parsing errors.",
            )
        with col_c:
            st.toggle(
                "Prompt Cache",
                value=True,
                key="use_prompt_caching",
                help="Session affinity routes requests to same replica for 5-10x faster TTFT on repeated prompts.",
            )

        col_g, _ = st.columns(2)
        with col_g:
            st.toggle(
                "Grammar Mode",
                value=False,
                key="use_grammar_mode",
                help="GBNF grammar constrains decoding to only produce valid SQLite SELECT statements. Zero syntax errors.",
            )

        # JSON and Grammar modes are mutually exclusive
        if st.session_state.get("use_json_mode") and st.session_state.get("use_grammar_mode"):
            st.session_state["use_grammar_mode"] = False
            st.caption("Grammar Mode disabled — cannot use with JSON Mode.")

        # Show active features as badges
        features = []
        if st.session_state.get("use_json_mode"):
            features.append('<span class="status-badge status-pass">JSON Mode</span>')
        if st.session_state.get("use_grammar_mode"):
            features.append('<span class="status-badge status-pass">Grammar Mode</span>')
        if st.session_state.get("use_prompt_caching", True):
            features.append('<span class="status-badge status-pass">Prompt Cache</span>')
        if features:
            st.markdown(" ".join(features), unsafe_allow_html=True)

        st.divider()

        # --- Schema Browser (Querybook-style tree) ---
        st.markdown("#### Schema Browser")

        tables = catalog.get_table_names()
        for table_name in tables:
            info = catalog.get_table_info(table_name)
            with st.expander(f"**{table_name}** ({info['row_count']} rows)"):
                st.caption(info["description"])
                for col in info["columns"]:
                    type_badge = col["type"] or "TEXT"
                    st.markdown(
                        f'<div class="schema-col">'
                        f'<span class="schema-col-name">{col["name"]}</span>'
                        f'<span class="schema-col-type">{type_badge}</span>'
                        f'</div>'
                        f'<div class="schema-col-desc">{col["description"]}</div>',
                        unsafe_allow_html=True,
                    )

                if st.button(f"Preview", key=f"preview_{table_name}", use_container_width=True):
                    import pandas as pd
                    samples = catalog.get_sample_rows(table_name, limit=5)
                    if samples:
                        st.dataframe(pd.DataFrame(samples), use_container_width=True, hide_index=True)

        st.divider()
        col1, col2 = st.columns(2)
        col1.metric("Tables", len(tables))
        total_cols = sum(len(catalog.get_table_info(t)["columns"]) for t in tables)
        col2.metric("Columns", total_cols)
        st.caption("SQLite · Fireworks.ai")
