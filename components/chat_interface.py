"""Chat interface component for NL2SQL interaction."""

import streamlit as st

EXAMPLE_QUESTIONS = [
    "What are the top 5 cities by completed trips?",
    "Show average revenue per trip by vehicle type",
    "Which drivers have the highest ratings with 100+ trips?",
    "What's the average surge multiplier by city?",
    "Total revenue breakdown by payment method",
    "How many trips were cancelled vs completed?",
    "Top 10 busiest pickup locations across all cities",
    "Average trip distance and duration in San Francisco",
]


def render_example_questions():
    """Render clickable example question chips above the chat input.

    Always visible — shows a compact row of suggestions that users can click
    at any time, not just on first load.
    """
    # Pick 4 suggestions to keep it compact
    suggestions = EXAMPLE_QUESTIONS[:4]
    cols = st.columns(len(suggestions))
    for i, question in enumerate(suggestions):
        with cols[i]:
            if st.button(question, key=f"example_{i}", use_container_width=True):
                st.session_state["pending_question"] = question
                st.rerun()


def render_chat_history():
    """Render the chat message history."""
    for msg in st.session_state.get("messages", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and "result" in msg:
                if msg.get("mode") == "agentic":
                    from components.results_display import render_agentic_result
                    render_agentic_result(msg["result"])
                else:
                    from components.results_display import render_query_result
                    render_query_result(msg["result"])
