"""Manual library UI component."""

from __future__ import annotations

import streamlit as st

from app.core.types import ManualRecord


def render_manual_library(manuals: list[ManualRecord]) -> dict:
    """Render left panel controls for upload, settings, and manual actions."""
    st.subheader("Manual Library")
    uploaded_files = st.file_uploader(
        "Add PDF manual(s)",
        type=["pdf"],
        accept_multiple_files=True,
        key="manual_upload",
    )

    st.markdown("Processing Settings")
    chunk_size = st.number_input("Chunk size (chars)", min_value=400, max_value=3000, value=1100, step=50)
    overlap = st.number_input("Overlap (chars)", min_value=0, max_value=600, value=180, step=20)
    embedding_model = st.text_input("Embedding model", value="nomic-embed-text")
    top_k = st.number_input("Top K", min_value=1, max_value=20, value=5, step=1)

    rows = []
    selected_ids = []
    remove_ids = []
    reprocess_ids = []

    for manual in manuals:
        rows.append(f"- `{manual.manual_id}` | **{manual.original_name}** | `{manual.status.value}`")
    if rows:
        st.markdown("\n".join(rows))
        selected_ids = st.multiselect(
            "Select manuals",
            options=[m.manual_id for m in manuals],
            default=[m.manual_id for m in manuals if m.status.value in {"NEW", "ERROR"}],
        )
    else:
        st.info("No manuals uploaded yet.")

    for manual in manuals:
        c1, c2 = st.columns(2)
        if c1.button(f"Remove {manual.manual_id}", key=f"remove_{manual.manual_id}"):
            remove_ids.append(manual.manual_id)
        if c2.button(f"Reprocess {manual.manual_id}", key=f"reprocess_{manual.manual_id}"):
            reprocess_ids.append(manual.manual_id)

    process_selected = st.button("Process Selected", use_container_width=True)
    process_all = st.button("Process All", use_container_width=True)

    return {
        "uploaded_files": uploaded_files or [],
        "settings": {
            "chunk_size": int(chunk_size),
            "overlap": int(overlap),
            "embedding_model": embedding_model.strip() or "nomic-embed-text",
        },
        "top_k": int(top_k),
        "selected_ids": selected_ids,
        "remove_ids": remove_ids,
        "reprocess_ids": reprocess_ids,
        "process_selected": process_selected,
        "process_all": process_all,
    }
