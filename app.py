"""UberAI Navigator - AI Pair Programmer for Uber Data Teams.

Streamlit demo showcasing NL2SQL powered by Fireworks.ai inference.
"""

import streamlit as st
import os

st.set_page_config(
    page_title="UberAI Navigator",
    page_icon=":compass:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Querybook-inspired styling ---
st.markdown("""
<style>
/* ---- Global tweaks ---- */
[data-testid="stAppViewContainer"] {
    background: #fafbfc;
}
section[data-testid="stSidebar"] {
    background: #f4f5f7;
    border-right: 1px solid #e1e4e8;
}

/* ---- Cell headers ---- */
.cell-header {
    font-size: 0.78rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #586069;
    padding: 6px 0 2px 0;
    margin-top: 0.8rem;
    border-top: 1px solid #e8eaed;
}
.cell-meta {
    font-weight: 400;
    text-transform: none;
    letter-spacing: normal;
    color: #8b949e;
    font-size: 0.74rem;
}

/* ---- Validation badges ---- */
.status-badge {
    display: inline-block;
    font-size: 0.72rem;
    padding: 2px 8px;
    border-radius: 10px;
    margin: 2px 4px 4px 0;
}
.status-pass { background: #dafbe1; color: #1a7f37; }
.status-warn { background: #fff8c5; color: #9a6700; }

/* ---- Metadata bar ---- */
.metadata-bar {
    font-size: 0.72rem;
    color: #8b949e;
    padding: 6px 10px;
    margin-top: 4px;
    background: #f6f8fa;
    border-radius: 6px;
    border: 1px solid #e8eaed;
}

/* ---- Agent trace steps ---- */
.trace-step {
    font-size: 0.78rem;
    padding: 4px 10px;
    margin: 2px 0;
    border-left: 3px solid #d0d7de;
    background: #f6f8fa;
    border-radius: 0 4px 4px 0;
}
.trace-step-active {
    border-left-color: #0969da;
    background: #ddf4ff;
}
.trace-step-error {
    border-left-color: #cf222e;
    background: #ffebe9;
}

/* ---- Sidebar schema tree ---- */
.schema-col {
    font-size: 0.78rem;
    padding: 1px 0;
    color: #24292f;
}
.schema-col-name { font-weight: 600; font-family: monospace; }
.schema-col-type {
    display: inline-block;
    font-size: 0.68rem;
    background: #ddf4ff;
    color: #0969da;
    padding: 0 5px;
    border-radius: 3px;
    margin-left: 4px;
    font-family: monospace;
}
.schema-col-desc {
    color: #656d76;
    font-size: 0.72rem;
    padding-left: 12px;
}

/* ---- Tighten code blocks ---- */
[data-testid="stCodeBlock"] {
    margin-top: 2px;
    margin-bottom: 4px;
}

/* ---- Example chips ---- */
.stButton > button {
    font-size: 0.8rem;
}
</style>
""", unsafe_allow_html=True)

from config import Config
from core.schema_context import DataCatalog
from core.llm_client import FireworksClient
from core.sql_validator import SQLValidator
from core.query_executor import QueryExecutor
from core.nl2sql_pipeline import NL2SQLPipeline
from core.agentic_pipeline import AgenticPipeline
from core.monitoring import QueryMonitor
from components.sidebar import render_sidebar
from components.chat_interface import render_example_questions, render_chat_history
from components.results_display import render_query_result, render_agentic_result
from components.tool_trace_display import render_tool_trace_live
from components.eval_dashboard import render_eval_dashboard
from components.monitoring_panel import render_monitoring_panel


# --- Initialize session state ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "model" not in st.session_state:
    st.session_state.model = Config.FIREWORKS_MODEL
if "query_monitor" not in st.session_state:
    st.session_state.query_monitor = QueryMonitor()


# --- Initialize components (cached) ---
@st.cache_resource
def get_catalog():
    db_path = Config.DB_PATH
    if not os.path.exists(db_path):
        from db.setup_db import setup_database
        setup_database()
    return DataCatalog(db_path)


def _get_session_id():
    """Get or create a stable session ID for prompt caching affinity."""
    if "fw_session_id" not in st.session_state:
        import uuid
        st.session_state.fw_session_id = f"uber-nav-{uuid.uuid4().hex[:8]}"
    return st.session_state.fw_session_id


def get_pipeline(model_key: str, api_key: str):
    """Create pipeline with current model selection (not cached - model can change)."""
    use_caching = st.session_state.get("use_prompt_caching", True)
    session_id = _get_session_id() if use_caching else None
    monitor = st.session_state.query_monitor
    llm = FireworksClient(api_key=api_key, model_key=model_key,
                          session_id=session_id, monitor=monitor)
    catalog = get_catalog()
    validator = SQLValidator()
    executor = QueryExecutor(Config.DB_PATH)
    return NL2SQLPipeline(llm=llm, catalog=catalog, validator=validator, executor=executor)


def get_agentic_pipeline(model_key: str, api_key: str):
    """Create agentic pipeline with function-calling-capable model."""
    use_caching = st.session_state.get("use_prompt_caching", True)
    session_id = _get_session_id() if use_caching else None
    monitor = st.session_state.query_monitor
    llm = FireworksClient(api_key=api_key, model_key=model_key,
                          session_id=session_id, monitor=monitor)
    catalog = get_catalog()
    validator = SQLValidator()
    executor = QueryExecutor(Config.DB_PATH)
    return AgenticPipeline(llm=llm, catalog=catalog, validator=validator, executor=executor)


# --- Sidebar ---
catalog = get_catalog()
render_sidebar(catalog)

# Monitoring panel in sidebar
render_monitoring_panel(st.session_state.query_monitor)

# Eval dashboard in sidebar (needs pipeline)
if Config.FIREWORKS_API_KEY:
    eval_pipeline = get_pipeline(st.session_state.model, Config.FIREWORKS_API_KEY)
    render_eval_dashboard(eval_pipeline)

# --- Main area ---
st.markdown(
    '<h2 style="margin-bottom:0;">UberAI Navigator</h2>'
    '<p style="color:#586069; font-size:0.88rem; margin-top:2px;">'
    'AI Pair Programmer for Uber Data Teams &nbsp;·&nbsp; Powered by Fireworks.ai</p>',
    unsafe_allow_html=True,
)

# Check API key
if not Config.FIREWORKS_API_KEY:
    st.warning("Please set your Fireworks.ai API key in `.env` file. See `.env.example` for the template.")
    st.stop()

# Render chat history
render_chat_history()

# --- Suggested questions (always visible, above chat input) ---
render_example_questions()

# --- Handle pending question from example buttons ---
pending = st.session_state.pop("pending_question", None)

# --- Chat input ---
user_input = st.chat_input("Ask a question about Uber data...")
question = pending or user_input

if question:
    # Add user message
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    # Generate response
    with st.chat_message("assistant"):
        pipeline_mode = st.session_state.get("pipeline_mode", "Direct SQL")
        use_streaming = st.session_state.get("use_streaming", True)

        if pipeline_mode == "Agentic (Function Calling)":
            # --- AGENTIC MODE ---
            agentic_model = st.session_state.get("agentic_model", Config.FIREWORKS_AGENTIC_MODEL)
            agentic_pipeline = get_agentic_pipeline(agentic_model, Config.FIREWORKS_API_KEY)

            if use_streaming:
                trace_container = st.container()
                answer_placeholder = st.empty()
                accumulated_answer = ""
                final_result = None

                for event_type, event_data in agentic_pipeline.run_stream(question):
                    if event_type in ("tool_call_start", "tool_call_end"):
                        with trace_container:
                            render_tool_trace_live(event_type, event_data)
                    elif event_type == "text_token":
                        accumulated_answer += event_data["token"]
                        answer_placeholder.markdown(accumulated_answer)
                    elif event_type == "done":
                        final_result = event_data

                if final_result:
                    render_agentic_result(final_result)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": final_result.get("answer", ""),
                        "result": final_result,
                        "mode": "agentic",
                    })
            else:
                with st.spinner("Agent is working... exploring schema, writing SQL, executing..."):
                    result = agentic_pipeline.run(question)

                st.markdown(result["answer"])
                render_agentic_result(result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result.get("answer", ""),
                    "result": result,
                    "mode": "agentic",
                })

        else:
            # --- DIRECT SQL MODE ---
            pipeline = get_pipeline(st.session_state.model, Config.FIREWORKS_API_KEY)
            use_json_mode = st.session_state.get("use_json_mode", False)
            use_grammar_mode = st.session_state.get("use_grammar_mode", False)

            if use_json_mode:
                # JSON Mode: non-streaming (structured output can't stream)
                with st.spinner("Generating structured SQL response..."):
                    result = pipeline.run(question, use_json_mode=True)

                if result.get("nl_answer"):
                    st.markdown(result["nl_answer"])

                render_query_result(result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result.get("nl_answer", "Query executed."),
                    "result": result,
                })
            elif use_grammar_mode:
                # Grammar Mode: non-streaming (grammar-constrained decoding can't stream)
                with st.spinner("Generating grammar-constrained SQL..."):
                    result = pipeline.run(question, use_grammar_mode=True)

                if result.get("nl_answer"):
                    st.markdown(result["nl_answer"])

                render_query_result(result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result.get("nl_answer", "Query executed."),
                    "result": result,
                })
            elif use_streaming:
                st.markdown("**Generating SQL...**")
                sql_placeholder = st.empty()
                accumulated_sql = ""
                stream_metadata = {}

                for token, meta in pipeline.generate_sql_stream(question):
                    if token is not None:
                        accumulated_sql += token
                        sql_placeholder.code(accumulated_sql, language="sql")
                    else:
                        stream_metadata = meta
                        accumulated_sql = meta.get("response", accumulated_sql)

                with st.spinner("Validating and executing..."):
                    result = pipeline.validate_and_execute(accumulated_sql, question)
                    result["metadata"] = stream_metadata

                if result.get("nl_answer"):
                    st.markdown(result["nl_answer"])

                render_query_result(result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result.get("nl_answer", "Query executed."),
                    "result": result,
                })
            else:
                with st.spinner("Generating SQL and executing query..."):
                    result = pipeline.run(question)

                if result.get("nl_answer"):
                    st.markdown(result["nl_answer"])

                render_query_result(result)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result.get("nl_answer", "Query executed."),
                    "result": result,
                })
