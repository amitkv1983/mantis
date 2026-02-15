"""Search panel UI component."""

from __future__ import annotations

import streamlit as st

from app.core.types import SearchResult


def render_search_panel(default_top_k: int) -> tuple[str, int, bool]:
    """Render query input controls."""
    st.subheader("Hybrid Search")
    with st.form("search_form"):
        query = st.text_input("Query manuals")
        top_k = st.number_input("Results", min_value=1, max_value=20, value=default_top_k, step=1)
        submitted = st.form_submit_button("Search")
    return query, int(top_k), submitted


def render_search_results(results: list[SearchResult]) -> tuple[str | None, int | None]:
    """Render result cards and return selected manual/page target."""
    selected_manual_id = None
    selected_page = None
    for idx, item in enumerate(results):
        badge_label = {"SEM": "SEM only", "LEX": "LEX only", "BOTH": "BOTH"}[item.badge.value]
        section = " \u2192 ".join(item.section_path) if item.section_path else "(No section)"
        st.markdown(f"**{item.manual_name}** | pages `{item.page_start}-{item.page_end}`")
        st.caption(f"Section: {section}")
        st.caption(
            f"Badge: `{badge_label}` | Score: `{item.combined_score:.3f}` "
            f"(SEM={item.semantic_score:.3f}, LEX={item.lexical_score:.3f})"
        )
        st.write(item.snippet)
        if st.button(f"Open Page {item.page_start}", key=f"open_page_{idx}_{item.chunk_id}"):
            selected_manual_id = item.manual_id
            selected_page = item.page_start
        st.divider()
    return selected_manual_id, selected_page
