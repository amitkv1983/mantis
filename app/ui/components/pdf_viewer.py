"""PDF viewer component."""

from __future__ import annotations

from pathlib import Path

import fitz
import streamlit as st


def render_pdf_page(manual_path: Path, page_num: int) -> None:
    """Render a single page image for practical page-jump behavior."""
    st.subheader("PDF Viewer")
    if not manual_path.exists():
        st.warning("PDF file not found.")
        return
    with fitz.open(manual_path) as doc:
        if not doc.page_count:
            st.warning("PDF has no pages.")
            return
        safe_page = max(1, min(page_num, doc.page_count))
        page = doc.load_page(safe_page - 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4))
        st.caption(f"Manual: `{manual_path.name}` | Page {safe_page} / {doc.page_count}")
        st.image(pix.tobytes("png"), use_container_width=True)
