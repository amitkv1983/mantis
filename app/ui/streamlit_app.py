"""Main Streamlit app for MANTIS Milestone 1 + Milestone 2 chat."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from uuid import uuid4

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from app.core.bm25_index import BM25Index
from app.core.chat_ollama import OllamaChatProvider
from app.core.chat_service import ChatService
from app.core.chat_stub import StubChatProvider
from app.core.chunking import build_chunks, write_chunks_jsonl
from app.core.config import load_config
from app.core.embeddings_ollama import OllamaEmbeddingProvider
from app.core.guardrails import RetrievalGuardrails
from app.core.heading_detect import detect_headings
from app.core.hybrid_retriever import HybridRetriever
from app.core.pdf_extract import extract_pages_to_jsonl
from app.core.registry import ManualRegistry
from app.core.types import ManualSettings, ManualStatus
from app.core.vectordb_chroma import ChromaVectorStore
from app.ui.components.chat_panel import render_chat_panel
from app.ui.components.manual_library import render_manual_library
from app.ui.components.pdf_viewer import render_pdf_page
from app.ui.components.search_panel import render_search_panel, render_search_results

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("mantis.app")


def ensure_dirs(cfg) -> None:
    Path(cfg.app.data_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.app.manuals_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.app.extracted_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.app.chroma_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.app.meta_dir).mkdir(parents=True, exist_ok=True)


@st.cache_resource
def get_config():
    cfg = load_config(str(ROOT / "config.yaml"))
    ensure_dirs(cfg)
    return cfg


@st.cache_resource
def get_runtime():
    cfg = get_config()
    registry = ManualRegistry(meta_dir=Path(cfg.app.meta_dir))
    embedder = OllamaEmbeddingProvider(
        model=cfg.providers.embeddings.model,
        base_url=cfg.providers.embeddings.base_url,
        batch_size=cfg.providers.embeddings.batch_size,
    )
    vectordb = ChromaVectorStore(
        path=Path(cfg.app.chroma_dir),
        collection_name=cfg.vector_store.collection_name,
    )
    bm25 = BM25Index()
    retriever = HybridRetriever(
        embedding_provider=embedder,
        vector_store=vectordb,
        bm25_index=bm25,
        semantic_weight=cfg.retrieval.semantic_weight,
        lexical_weight=cfg.retrieval.lexical_weight,
        semantic_top_n=cfg.retrieval.semantic_top_n,
        lexical_top_n=cfg.retrieval.lexical_top_n,
        guardrails=RetrievalGuardrails(strong_match_threshold=cfg.retrieval.strong_match_threshold),
    )

    if cfg.providers.chat.provider == "ollama":
        chat_provider = OllamaChatProvider(
            model=cfg.providers.chat.model,
            base_url=cfg.providers.chat.base_url,
        )
    else:
        chat_provider = StubChatProvider(model=cfg.providers.chat.model)

    chat_service = ChatService(
        registry=registry,
        retriever=retriever,
        vector_store=vectordb,
        bm25_index=bm25,
        embedding_provider=embedder,
        chat_provider=chat_provider,
        cfg=cfg,
    )

    return cfg, registry, embedder, vectordb, bm25, retriever, chat_provider, chat_service


def save_uploaded_manual(uploaded_file, registry: ManualRegistry, manuals_dir: Path) -> str | None:
    file_bytes = uploaded_file.getvalue()
    file_hash = registry.compute_sha256(file_bytes)
    existing = registry.find_by_hash(file_hash)
    if existing:
        return existing.manual_id
    manual_id = f"m_{uuid4().hex[:10]}"
    filename = f"{manual_id}.pdf"
    path = manuals_dir / filename
    path.write_bytes(file_bytes)
    record = registry.build_manual_record(
        manual_id=manual_id,
        filename=filename,
        original_name=uploaded_file.name,
        file_hash=file_hash,
    )
    registry.upsert_manual(record)
    return manual_id


def delete_manual_artifacts(cfg, manual_id: str, filename: str) -> None:
    manual_pdf = Path(cfg.app.manuals_dir) / filename
    pages_path = Path(cfg.app.extracted_dir) / f"{manual_id}.pages.jsonl"
    chunks_path = Path(cfg.app.extracted_dir) / f"{manual_id}.chunks.jsonl"
    for p in [manual_pdf, pages_path, chunks_path]:
        if p.exists():
            p.unlink()


def process_manual(
    cfg,
    registry: ManualRegistry,
    vectordb: ChromaVectorStore,
    embedder: OllamaEmbeddingProvider,
    manual_id: str,
    settings: ManualSettings,
    progress,
    status,
) -> None:
    manual = registry.get_manual(manual_id)
    if not manual:
        raise ValueError(f"Unknown manual_id={manual_id}")

    manual.settings = settings
    manual.status = ManualStatus.INDEXING
    manual.last_error = None
    registry.upsert_manual(manual)

    pdf_path = Path(cfg.app.manuals_dir) / manual.filename
    pages_path = Path(cfg.app.extracted_dir) / f"{manual_id}.pages.jsonl"
    chunks_path = Path(cfg.app.extracted_dir) / f"{manual_id}.chunks.jsonl"
    if pages_path.exists():
        pages_path.unlink()
    if chunks_path.exists():
        chunks_path.unlink()

    status.write(f"[{manual_id}] extracting pages")
    progress.progress(0.1)
    pages = extract_pages_to_jsonl(pdf_path, pages_path)

    status.write(f"[{manual_id}] heading detection")
    progress.progress(0.25)
    headings = detect_headings(pages)

    status.write(f"[{manual_id}] chunking")
    progress.progress(0.4)
    chunks = build_chunks(
        manual_id=manual.manual_id,
        manual_name=manual.original_name,
        pages=pages,
        headings=headings,
        chunk_size=settings.chunk_size,
        overlap=settings.overlap,
    )
    write_chunks_jsonl(chunks, chunks_path)

    status.write(f"[{manual_id}] embedding")
    progress.progress(0.6)
    embedder.model = settings.embedding_model
    texts = [chunk.text for chunk in chunks]
    embeddings = embedder.embed_texts(texts)

    status.write(f"[{manual_id}] chroma upsert")
    progress.progress(0.78)
    vectordb.delete_manual(manual_id)
    vectordb.upsert_chunks(chunks, embeddings)

    status.write(f"[{manual_id}] done")
    progress.progress(1.0)
    registry.update_status(manual_id, ManualStatus.READY)


def main() -> None:
    st.set_page_config(page_title="MANTIS", layout="wide")
    st.title("MANTIS - Manual-Anchored Navigation & Technical Intelligence System")

    cfg, registry, embedder, vectordb, bm25, retriever, chat_provider, chat_service = get_runtime()
    manuals = registry.list_manuals()
    bm25.rebuild(manuals, Path(cfg.app.extracted_dir))

    if "viewer_manual_id" not in st.session_state:
        st.session_state["viewer_manual_id"] = None
    if "viewer_page" not in st.session_state:
        st.session_state["viewer_page"] = 1
    if "search_results" not in st.session_state:
        st.session_state["search_results"] = []
    if "strong_match" not in st.session_state:
        st.session_state["strong_match"] = True

    left, center, right = st.columns([1.1, 1.2, 1.3])

    with left:
        actions = render_manual_library(manuals)
        settings = ManualSettings.model_validate(actions["settings"])

        for uploaded in actions["uploaded_files"]:
            mid = save_uploaded_manual(uploaded, registry, Path(cfg.app.manuals_dir))
            if mid:
                st.success(f"Saved: {uploaded.name} ({mid})")

        for manual_id in actions["remove_ids"]:
            manual = registry.get_manual(manual_id)
            if not manual:
                continue
            vectordb.delete_manual(manual_id)
            delete_manual_artifacts(cfg, manual_id, manual.filename)
            registry.remove_manual(manual_id)
            st.warning(f"Removed manual {manual_id}")

        process_targets: list[str] = []
        if actions["process_all"]:
            process_targets = [m.manual_id for m in registry.list_manuals()]
        elif actions["process_selected"]:
            process_targets = actions["selected_ids"]
        process_targets.extend(actions["reprocess_ids"])
        process_targets = list(dict.fromkeys(process_targets))

        if process_targets:
            progress = st.progress(0.0)
            status = st.empty()
            for idx, manual_id in enumerate(process_targets):
                try:
                    process_manual(
                        cfg=cfg,
                        registry=registry,
                        vectordb=vectordb,
                        embedder=embedder,
                        manual_id=manual_id,
                        settings=settings,
                        progress=progress,
                        status=status,
                    )
                    status.write(f"[{manual_id}] bm25 rebuild")
                    progress.progress(0.9)
                    bm25.rebuild(registry.list_manuals(), Path(cfg.app.extracted_dir))
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Processing failed for manual_id=%s", manual_id)
                    registry.update_status(manual_id, ManualStatus.ERROR, error=str(exc))
                    st.error(f"Failed processing {manual_id}: {exc}")
                status.write(f"Processed {idx + 1}/{len(process_targets)} manuals")
            progress.progress(1.0)
            st.success("Processing complete.")

    with center:
        query, top_k, submitted = render_search_panel(default_top_k=actions["top_k"])
        if submitted:
            results, strong_match = retriever.search(query=query, top_k=top_k)
            st.session_state["search_results"] = results
            st.session_state["strong_match"] = strong_match
            if not strong_match and results:
                st.warning("No strong match found. Showing closest matches.")
            if not results:
                st.info("No results.")
        open_manual_id, open_page = render_search_results(st.session_state["search_results"])
        if open_manual_id:
            st.session_state["viewer_manual_id"] = open_manual_id
            st.session_state["viewer_page"] = open_page or 1

        render_chat_panel(chat_service=chat_service)

    with right:
        target_manual = registry.get_manual(st.session_state["viewer_manual_id"])
        if target_manual:
            manual_path = Path(cfg.app.manuals_dir) / target_manual.filename
            render_pdf_page(manual_path=manual_path, page_num=int(st.session_state["viewer_page"]))
        else:
            st.subheader("PDF Viewer")
            st.info("Run a search and click Open Page to render a manual page.")


if __name__ == "__main__":
    main()
