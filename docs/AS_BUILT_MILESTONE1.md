# AS-Built Implementation Report: MANTIS Milestone 1

## 1) Executive Summary

### Implemented and working (code evidence)
- Streamlit application orchestrates Milestone 1 end-to-end processing and retrieval in `app/ui/streamlit_app.py` (`main`, `process_manual`, `save_uploaded_manual`).
- Manual upload, registry persistence, remove, reprocess, and process-all/selected workflows are implemented in `app/ui/components/manual_library.py` (`render_manual_library`) and `app/ui/streamlit_app.py` (`save_uploaded_manual`, `delete_manual_artifacts`, `process_manual`).
- PDF text extraction uses PyMuPDF (`fitz`) page-by-page in `app/core/pdf_extract.py` (`extract_pages_to_jsonl`).
- Heading detection with text-only heuristics is implemented in `app/core/heading_detect.py` (`build_noise_line_set`, `infer_heading_level`, `detect_headings`).
- Section-aware chunking is implemented in `app/core/chunking.py` (`_build_paragraphs`, `build_chunks`, `write_chunks_jsonl`).
- Ollama embeddings provider is implemented with endpoint compatibility and fallback behavior in `app/core/embeddings_ollama.py` (`OllamaEmbeddingProvider.embed_texts`, `_embed_batch`, `_embed_batch_api`, `_embed_legacy_api`, `_embed_openai_compat_api`).
- Persistent Chroma vector storage is implemented in `app/core/vectordb_chroma.py` (`ChromaVectorStore.__init__`, `upsert_chunks`, `query`, `delete_manual`).
- BM25 indexing/retrieval is implemented in `app/core/bm25_index.py` (`BM25Index.rebuild`, `BM25Index.search`, `simple_tokenize`).
- Hybrid retrieval (semantic + lexical weighted merge + normalization + badge assignment + threshold signal) is implemented in `app/core/hybrid_retriever.py` (`HybridRetriever.search`, `_normalize`) and surfaced in UI via `app/ui/components/search_panel.py` (`render_search_results`).
- Right-panel page viewer is implemented as rendered page image (not embedded PDF jump) in `app/ui/components/pdf_viewer.py` (`render_pdf_page`).

### Missing or stubbed
- Chat answer generation is **Not implemented**; UI is stub-only in `app/ui/components/chat_panel.py` (`render_chat_stub`) and provider stub in `app/core/chat_stub.py` (`StubChatProvider.generate`).
- MCP server/tools are **Not implemented** (stubs): `app/mcp/server.py` (`main` raises `NotImplementedError`), `app/mcp/tools/retrieve_text.py` (`run` placeholder), `app/mcp/tools/open_page.py` (`run` placeholder).
- Formal automated test suite is **Not found**. Only smoke script exists: `app/core/smoke_ollama.py` (`main`).

## 2) Repository Structure

### Key tree (as built)
```text
app/
  core/
    bm25_index.py
    chat_stub.py
    chunking.py
    config.py
    embeddings_ollama.py
    guardrails.py
    heading_detect.py
    hybrid_retriever.py
    pdf_extract.py
    registry.py
    smoke_ollama.py
    types.py
    vectordb_chroma.py
  ui/
    streamlit_app.py
    components/
      manual_library.py
      search_panel.py
      pdf_viewer.py
      chat_panel.py
  mcp/
    server.py
    tools/
      retrieve_text.py
      open_page.py
config.yaml
requirements.txt
restart_mantis.ps1
data/
  manuals/
  extracted/
  chroma/
  meta/
```

### Entrypoint(s)
- Main UI entrypoint: `app/ui/streamlit_app.py` (`main`, `if __name__ == "__main__": main()`).
- Restart/helper script: `restart_mantis.ps1` (creates venv, installs deps, starts Streamlit).

### Run commands (from repo content)
- `streamlit run app/ui/streamlit_app.py` from `README.md`.
- `./restart_mantis.ps1` from `README.md` and `restart_mantis.ps1`.

## 3) Configuration

### Config source
- YAML config loaded by `app/core/config.py` (`load_config`) from `config.yaml`.

### Configured providers/paths/defaults
- App paths in `config.yaml` and schema `app/core/config.py` (`AppPathsConfig`).
- Embeddings provider config in `config.yaml` and schema `ProviderModelConfig`:
  - `provider: ollama`
  - `model: nomic-embed-text`
  - `base_url: http://localhost:11434`
  - `batch_size: 32`
- Chat provider config exists in `config.yaml` (`providers.chat`) but is not used for generation in Milestone 1.
- Vector store config:
  - `provider: chroma`
  - `collection_name: mantis_chunks`
- Retrieval config defaults:
  - `semantic_weight: 0.55`
  - `lexical_weight: 0.45`
  - `semantic_top_n: 8`
  - `lexical_top_n: 8`
  - `default_top_k: 5`
  - `strong_match_threshold: 0.45`

### Environment variables
- Environment variable usage is **Not found** in application logic.
- `python-dotenv` dependency exists in `requirements.txt`, but dotenv loading is **Not implemented / Not found**.

### Chroma persist dir / collection
- Persist dir: `./data/chroma` (`config.yaml`, used by `app/ui/streamlit_app.py:get_runtime` when creating `ChromaVectorStore`).
- Collection name: `mantis_chunks` (`config.yaml`, consumed by `app/ui/streamlit_app.py:get_runtime` and `app/core/vectordb_chroma.py:ChromaVectorStore.__init__`).

## 4) Manual Registry / Library

### Registry file location
- Registry path is `data/meta/manuals.json`, created/managed in `app/core/registry.py` (`ManualRegistry.__init__`, `self.registry_path = self.meta_dir / "manuals.json"`).

### Manual schema fields
- Canonical schema: `app/core/types.py` (`ManualRecord`, `ManualSettings`).
- Fields present in `ManualRecord`:
  - `manual_id`, `filename`, `original_name`, `file_hash`, `status`, `created_at`, `last_indexed_at`, `last_error`, `settings`.
- Field `manual_name` in registry is **Not implemented / Not found** (manual display name is `original_name` in registry; `manual_name` exists on chunks/results, not manual records).

### Status transitions
- Enum values: `NEW`, `INDEXING`, `READY`, `ERROR` in `app/core/types.py` (`ManualStatus`).
- Transitions in processing path:
  - Set to `INDEXING` at start of `app/ui/streamlit_app.py` (`process_manual`).
  - Set to `READY` on success via `app/core/registry.py` (`ManualRegistry.update_status`).
  - Set to `ERROR` on exception in `app/ui/streamlit_app.py` (`main` exception handler around `process_manual`).

### Add/remove/reprocess behavior
- Add/upload:
  - File hash computed and deduplicated by hash in `app/ui/streamlit_app.py` (`save_uploaded_manual`) using `ManualRegistry.compute_sha256` and `find_by_hash`.
  - Saved as `data/manuals/<manual_id>.pdf` in `save_uploaded_manual`.
- Remove:
  - Vector entries deleted (`vectordb.delete_manual`), files deleted (`delete_manual_artifacts`), registry entry removed (`registry.remove_manual`) in `app/ui/streamlit_app.py` (`main`).
- Reprocess:
  - Triggered from UI action `reprocess_ids` in `app/ui/components/manual_library.py`.
  - Per-manual full rebuild behavior includes deleting extracted files and deleting vectors for that manual before upsert in `app/ui/streamlit_app.py` (`process_manual`) and `app/core/vectordb_chroma.py` (`delete_manual`).

### Hashing implementation
- SHA256 implemented in `app/core/registry.py` (`ManualRegistry.compute_sha256`).
- Stored in registry field `file_hash` (`ManualRecord`).

## 5) Processing Pipeline (Full Rebuild)

### Stage orchestration
- Orchestrated in `app/ui/streamlit_app.py` (`process_manual`), with stage messages/progress updates.

### 5.1 PDF extraction
- Library: PyMuPDF (`fitz`) in `app/core/pdf_extract.py`.
- Method: `page.get_text("text")` page-wise in `extract_pages_to_jsonl`.
- Output path: `data/extracted/<manual_id>.pages.jsonl` from `process_manual`.

### 5.2 Heading detection
- Implemented in `app/core/heading_detect.py` (`detect_headings`).
- Repeated noise lines (header/footer-like) removed via `build_noise_line_set` using page-frequency threshold `max(3, int(len(pages)*0.4))`.
- Heuristics used:
  - Numbered patterns (`NUMBERED_PATTERNS`): `^\d+(\.\d+)*\s+.+`, `^\d+-\d+\s+.+`, `^[A-Z]\.\s+.+`.
  - Keyword pattern (`KEYWORD_PATTERN`): `CHAPTER|SECTION|PART|APPENDIX`.
  - All-caps short line (`_is_all_caps_short`).
  - Blank-line context bonus (`prev_blank` + `next_blank`).
- Heading level inference in `infer_heading_level` returns 1/2/3/0.

### 5.3 Section-aware chunking
- Implemented in `app/core/chunking.py` (`_build_paragraphs`, `build_chunks`).
- Paragraphing behavior:
  - Text accumulated until blank line or heading line; flushes paragraph on blank line or heading.
- Section stack behavior:
  - Stack keyed by level; unknown levels coerced to level 3 in `_build_paragraphs`.
  - Level 1/2 heading updates set `hard_key` boundary (`current_hard_key = f"{l1}|{l2}"`).
- Boundary behavior:
  - Hard boundaries are enforced by grouping paragraphs by `hard_key` in `build_chunks`.
  - Level 3 acts soft (does not change `hard_key`).
- Chunking behavior:
  - Greedy accumulation until `chunk_size` threshold.
  - Overlap prepended from previous chunk text tail (`prev_chunk_text[-overlap:]`).
  - `min_size = int(chunk_size * 0.45)` with carryover to next hard group.
- Paragraph splitting inside a single oversized paragraph is **Not implemented / Not found**.

### 5.4 Extracted artifacts and schemas
- Pages JSONL path: `data/extracted/<manual_id>.pages.jsonl` from `process_manual`.
- Chunks JSONL path: `data/extracted/<manual_id>.chunks.jsonl` from `process_manual` and `write_chunks_jsonl`.
- Page schema (`PageRecord` in `app/core/types.py`):
  - `{ "page_num": int, "text": str }`
- Chunk schema (`ChunkRecord` in `app/core/types.py`):
  - `{ "chunk_id": str, "manual_id": str, "manual_name": str, "page_start": int, "page_end": int, "section_path": list[str], "heading": str, "text": str }`

### 5.5 Embedding logic (Ollama)
- Provider class: `app/core/embeddings_ollama.py` (`OllamaEmbeddingProvider`).
- Endpoint support in `_embed_batch`:
  - Primary: `/api/embed` (`_embed_batch_api`, payload `{model, input: [texts]}`)
  - Legacy fallback: `/api/embeddings` (`_embed_legacy_api`, payload `{model, prompt}` per item)
  - OpenAI-compat fallback: `/v1/embeddings` (`_embed_openai_compat_api`, payload `{model, input}`)
- Batch size source:
  - Configurable via `config.yaml providers.embeddings.batch_size`, wired in `app/ui/streamlit_app.py:get_runtime`.
- Retry/error behavior in `embed_texts`:
  - Sanitization via `_sanitize_text`.
  - Recursive batch splitting on HTTP 400/413/422 and `RequestException`.
  - Single-item truncation retries at lengths `[12000, 8000, 4000, 2000, 1000]`.
  - Last-resort placeholder embedding (`"manual chunk placeholder"`) attempted before raising runtime error.
  - Model missing error detection in `_is_model_missing_error` with explicit guidance message.

### 5.6 Chroma upsert/delete (rebuild semantics)
- Manual-level delete before upsert in `app/ui/streamlit_app.py` (`process_manual`: `vectordb.delete_manual(manual_id)` then `vectordb.upsert_chunks`).
- Vector delete implementation filters by metadata `manual_id` in `app/core/vectordb_chroma.py` (`delete_manual`).

### 5.7 BM25 rebuild
- Rebuild implementation in `app/core/bm25_index.py` (`BM25Index.rebuild`).
- Scope: all manuals in status `READY` only.
- Trigger points:
  - At app load in `app/ui/streamlit_app.py` (`main`).
  - After each processed manual in `main` loop (`status.write("[manual] bm25 rebuild")`, then `bm25.rebuild(...)`).

### 5.8 Progress reporting in UI
- Progress bar and status messages implemented in `app/ui/streamlit_app.py` (`main`, `process_manual`) using `st.progress` and `st.empty().write(...)`.
- Stages shown: extracting pages, heading detection, chunking, embedding, chroma upsert, done, bm25 rebuild.

## 6) Vector DB (Chroma)

### Client instantiation and persistence
- `chromadb.PersistentClient(path=str(self.path))` in `app/core/vectordb_chroma.py` (`ChromaVectorStore.__init__`).
- Persist path comes from config (`cfg.app.chroma_dir`) in `app/ui/streamlit_app.py:get_runtime`.

### Collection(s)
- Single configured collection: `mantis_chunks` by default (`config.yaml`, `ChromaVectorStore.__init__`).

### Stored metadata schema
- Metadata per chunk in `upsert_chunks` includes:
  - `manual_id`, `manual_name`, `page_start`, `page_end`, `heading`, `section_path` (JSON string).
- Document text stored as chunk text; IDs stored as `chunk_id`.

### Delete/rebuild semantics
- Reprocess/delete is per manual ID (`delete(where={"manual_id": manual_id})`).
- Global full collection wipe is **Not implemented / Not found**.

## 7) BM25 / Hybrid Retrieval

### BM25 implementation
- Library: `rank_bm25.BM25Okapi` in `app/core/bm25_index.py`.
- Tokenization: regex `[a-z0-9]+` lowercased via `simple_tokenize`.

### Semantic retrieval
- Query embedding generated via `EmbeddingProvider.embed_query` path in `app/core/hybrid_retriever.py` (`HybridRetriever.search`).
- Vector query via `VectorStore.query` with `semantic_top_n`.

### Hybrid merge details
- Semantic raw score transformed from distance as `1/(1+distance)` in `HybridRetriever.search`.
- Both semantic and lexical scores normalized to `[0,1]` via `_normalize`.
- Union key space: `chunk_id` from semantic and lexical results.
- Combined score: `semantic_weight * sem_norm + lexical_weight * lex_norm`.
- Weights default to `0.55` / `0.45` from config and constructor wiring in `app/ui/streamlit_app.py:get_runtime`.
- Top-N candidates before merge: semantic 8 / lexical 8 by default from config.

### Thresholding behavior
- Strong match check: `best_score >= strong_match_threshold` in `app/core/guardrails.py` (`RetrievalGuardrails.has_strong_match`) and returned by `HybridRetriever.search`.
- UI behavior: warning shown if not strong but results exist (`"No strong match found. Showing closest matches."`) in `app/ui/streamlit_app.py` (`main`).
- Results are still displayed when below threshold (no hard suppression).

### Result schema and UI display
- Result object: `SearchResult` in `app/core/types.py`.
- Fields include: chunk/manual identifiers, page range, section path, heading, snippet, semantic/lexical/combined scores, badge.
- Badge assignment in `HybridRetriever.search`: `SEM`, `LEX`, `BOTH`.
- UI formatting in `app/ui/components/search_panel.py` (`render_search_results`):
  - Section path joined with `→`.
  - Badge labels shown as `SEM only`, `LEX only`, `BOTH`.
  - `Open Page` action returns manual/page target.

## 8) UI Behavior

### 3-panel layout
- Implemented in `app/ui/streamlit_app.py` (`main`) using `st.columns([1.1, 1.2, 1.3])`:
  - Left: manual library + processing controls.
  - Center: search + results + chat stub.
  - Right: PDF viewer.

### PDF viewer implementation
- Implemented as page image rendering (PyMuPDF pixmap) in `app/ui/components/pdf_viewer.py` (`render_pdf_page`).
- Embedded PDF component with direct page parameter is **Not implemented / Not found**.

### Page jump mechanism
- Search results provide `Open Page {page_start}` button in `app/ui/components/search_panel.py` (`render_search_results`).
- Selection stored in session state and rendered in right panel (`viewer_manual_id`, `viewer_page`) in `app/ui/streamlit_app.py` (`main`).
- Mechanism is image render of selected page; not native PDF scroll/jump.

### Search workflow (actual flow)
1. User submits query form in `render_search_panel`.
2. `main` calls `retriever.search(query, top_k)`.
3. Results saved in `st.session_state["search_results"]`.
4. If weak top score, warning shown; if none, info shown.
5. Each result card can trigger `Open Page`, updating viewer session state.
6. Right panel renders selected page image via `render_pdf_page`.

## 9) Logging / Error Handling

### Logging
- Root logging configured in `app/ui/streamlit_app.py` (`logging.basicConfig(level=logging.INFO, format=...)`).
- Module loggers used in core modules (`registry`, `pdf_extract`, `vectordb_chroma`, `embeddings_ollama`).
- File-based logging is **Not implemented / Not found**.

### Exception handling
- Manual processing loop catches broad exceptions per manual in `app/ui/streamlit_app.py` (`main`, `except Exception as exc`).
- On failure:
  - Logs stack trace via `logger.exception`.
  - Updates manual status to `ERROR` and stores `last_error` via `registry.update_status`.
  - Shows `st.error` to user.

### User-visible errors
- Processing errors shown via Streamlit `st.error` in `main`.
- Viewer file/page issues shown via `st.warning` in `render_pdf_page`.

## 10) Tests / Smoke Checks

- Smoke script exists: `app/core/smoke_ollama.py` (`main`), validates embedding endpoint by executing one embedding query.
- Automated unit/integration tests are **Not implemented / Not found**.
- Chroma persistence validation script is **Not found**.

## 11) Known Limitations (Code Evidence)

- Chat generation pipeline is **Not implemented** (`app/ui/components/chat_panel.py`, `app/core/chat_stub.py`).
- MCP runtime server/tools are **Not implemented** (`app/mcp/server.py`, `app/mcp/tools/*`).
- No OCR/image understanding pipeline is present; PDF handling is text extraction and page image render only (`app/core/pdf_extract.py`, `app/ui/components/pdf_viewer.py`).
- No asynchronous/background job orchestration is present; processing runs inline in UI callback path (`app/ui/streamlit_app.py:main`, `process_manual`).
- Chunking does not split very large single paragraphs before embedding; oversized inputs rely on embedding fallback logic (`app/core/chunking.py`, `app/core/embeddings_ollama.py`).
- Registry deduplication is by file hash only; versioning/history of reprocessed artifacts is **Not implemented / Not found** (`app/ui/streamlit_app.py:save_uploaded_manual`, `app/core/registry.py`).

## 12) Milestone 2 Readiness Checklist

### Reusable components already present
- Typed interfaces/protocols ready for provider abstraction:
  - `EmbeddingProvider`, `ChatProvider`, `VectorStore` in `app/core/types.py`.
- Retrieval primitives ready:
  - `HybridRetriever`, `BM25Index`, `ChromaVectorStore`, chunk metadata and snippets.
- Registry/manual lifecycle and processing settings persistence in `ManualRegistry` and `ManualRecord.settings`.
- Guardrail container exists (`ChatGuardrails` placeholder in `app/core/guardrails.py`).

### Gaps before two-stage evidence-first chat
- Chat service orchestration layer is **Not implemented / Not found** (no `ChatService` module).
- Stage-1 evidence selection schema/output (structured JSON) is **Not implemented / Not found**.
- Stage-2 grounded answer synthesizer (with citation formatting and refusal policies) is **Not implemented / Not found**.
- Retrieval-to-chat contract/model is implicit in UI state and not formalized in core service boundary.
- MCP integration with live retrieval/page-open backends is stub-only.

### Refactor pressure points for Milestone 2
- `app/ui/streamlit_app.py` currently coordinates both UI and orchestration logic directly (upload/process/retrieve/view), increasing coupling.
- No dedicated application service layer for:
  - index orchestration,
  - retrieval session state,
  - future chat stage control.
- Suggestion (planning note): extract orchestration services under `app/core/` before adding multi-stage chat execution paths.
