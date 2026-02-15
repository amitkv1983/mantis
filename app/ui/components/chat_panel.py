"""Chat panel UI component for Milestone 2."""

from __future__ import annotations

import streamlit as st

from app.core.types import ChatResponse


def _open_page(manual_id: str, page: int) -> None:
    st.session_state["viewer_manual_id"] = manual_id
    st.session_state["viewer_page"] = page


def _render_closest_matches(response: ChatResponse, prefix: str) -> None:
    if not response.closest_matches:
        return
    st.markdown("Closest matches:")
    for idx, item in enumerate(response.closest_matches):
        section = " -> ".join(item.section_path) if item.section_path else "(No section)"
        st.markdown(f"- **{item.manual_name}** pages `{item.page_start}-{item.page_end}` | {section}")
        if st.button(
            f"Open Page {item.page_start} ({item.manual_name})",
            key=f"{prefix}_closest_{idx}_{item.chunk_id}",
        ):
            _open_page(item.manual_id, item.page_start)


def _render_suggestions(response: ChatResponse, prefix: str) -> None:
    if not response.open_page_suggestions:
        return
    st.markdown("Open page suggestions:")
    for idx, suggestion in enumerate(response.open_page_suggestions):
        if st.button(
            f"Open {suggestion.manual_name} p.{suggestion.page}",
            key=f"{prefix}_suggest_{idx}_{suggestion.manual_id}_{suggestion.page}",
        ):
            _open_page(suggestion.manual_id, suggestion.page)


def _render_assistant_response(response: ChatResponse, prefix: str) -> None:
    if response.kind == "answer":
        st.markdown(response.answer_markdown)
        if response.evidence_quotes:
            st.markdown("Evidence Quotes:")
            for quote in response.evidence_quotes:
                st.markdown(f"> {quote.quote}")
                st.caption(f"{quote.manual_name} (page {quote.page})")
        if response.citations:
            st.markdown("Citations:")
            for citation in response.citations:
                pages = ", ".join(str(p) for p in citation.pages)
                st.markdown(f"- {citation.manual_name}: {pages}")
        _render_suggestions(response, prefix)
        return

    if response.kind == "not_ready":
        st.info(response.answer_markdown or "No manuals are READY.")
    elif response.kind == "not_found":
        st.warning(response.answer_markdown or "No results found.")
    elif response.kind == "weak_match":
        st.warning(response.answer_markdown or "No strong match found.")
    else:
        st.warning(response.answer_markdown or "Insufficient evidence to answer confidently.")

    _render_closest_matches(response, prefix)
    _render_suggestions(response, prefix)


def render_chat_panel(chat_service) -> None:
    """Render chat panel and execute two-stage evidence-first flow."""
    st.subheader("Chat")

    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = []

    for i, message in enumerate(st.session_state["chat_messages"]):
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.markdown(message["content"])
            else:
                response = ChatResponse.model_validate(message["response"])
                _render_assistant_response(response, prefix=f"history_{i}")

    user_question = st.chat_input("Ask a question about the indexed manuals")
    if not user_question:
        return

    st.session_state["chat_messages"].append({"role": "user", "content": user_question})
    with st.chat_message("user"):
        st.markdown(user_question)

    with st.chat_message("assistant"):
        with st.spinner("Analyzing evidence..."):
            response = chat_service.ask(user_question)
        _render_assistant_response(response, prefix="live")

    st.session_state["chat_messages"].append(
        {
            "role": "assistant",
            "response": response.model_dump(),
        }
    )
