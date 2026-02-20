"""Evaluation dashboard component for the sidebar."""

import streamlit as st
import pandas as pd
from evaluation.evaluator import run_evaluation


def render_eval_dashboard(pipeline):
    """Render evaluation section in the sidebar."""

    with st.sidebar:
        st.divider()
        st.markdown("### Evaluation")

        if st.button("Run Evaluation Suite", key="run_eval", use_container_width=True):
            with st.spinner("Running 15 test cases..."):
                eval_result = run_evaluation(pipeline)
                st.session_state["eval_results"] = eval_result

        if "eval_results" in st.session_state:
            results = st.session_state["eval_results"]
            summary = results["summary"]

            col1, col2 = st.columns(2)
            col1.metric("SQL Valid", f"{summary['sql_validity_rate']}%")
            col2.metric("Executes", f"{summary['execution_success_rate']}%")

            col3, col4 = st.columns(2)
            col3.metric("Data Accuracy", f"{summary['result_accuracy']}%")
            col4.metric("Avg Latency", f"{summary['avg_latency']}s")

            with st.expander("Detailed Results"):
                df = pd.DataFrame(results["results"])
                display_cols = ["id", "difficulty", "sql_valid", "sql_executes",
                                "result_match", "latency"]
                st.dataframe(
                    df[display_cols],
                    use_container_width=True,
                    hide_index=True,
                )
