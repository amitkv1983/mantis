# Open Questions and Gaps for Milestone 2

## A) Gaps to Implement

- `ChatService` orchestration module is **Not implemented / Not found**.
  - Existing stubs: `app/core/chat_stub.py` (`StubChatProvider`) and UI placeholder `app/ui/components/chat_panel.py` (`render_chat_stub`).
- Stage-1 evidence planner/extractor output schema (JSON contract) is **Not implemented / Not found**.
- Stage-2 grounded answer composer is **Not implemented / Not found**.
- Conservative gating/refusal policy for low-evidence responses is **Not implemented / Not found**.
  - Current guardrail exists only for retrieval score threshold: `app/core/guardrails.py` (`RetrievalGuardrails`).
- Citation formatter / traceable quote builder is **Not implemented / Not found**.
- Conversation/session memory model for chat turns is **Not implemented / Not found**.

## B) Suggested Module Placement (for planning)

- Core layer (`app/core/`):
  - `chat_service.py`:
    - stage orchestration,
    - prompt/context assembly,
    - gating decisions.
  - `evidence_selector.py`:
    - consumes `HybridRetriever` outputs,
    - emits Stage-1 structured evidence JSON.
  - `answer_generator.py`:
    - Stage-2 answer synthesis from approved evidence.
  - `citation_format.py`:
    - normalize references to manual/page/chunk.
- UI layer (`app/ui/components/`):
  - replace `chat_panel.py` stub with interactive chat component,
  - keep UI stateless where possible, delegating logic to core services.

## C) MCP Readiness

### What exists
- MCP placeholders only:
  - `app/mcp/server.py` (`main` raises `NotImplementedError`).
  - `app/mcp/tools/retrieve_text.py` (`run` placeholder response).
  - `app/mcp/tools/open_page.py` (`run` placeholder response).

### What needs to be added
- Concrete MCP server bootstrap and transport wiring.
- Tool implementations that call existing core services:
  - retrieval tool wrapping `HybridRetriever.search`,
  - open-page tool wrapping manual lookup + page render/open behavior.
- Stable schemas for MCP tool inputs/outputs and error envelopes.

## D) Refactoring Risks / Coupling Observed

- `app/ui/streamlit_app.py` currently mixes UI rendering and domain orchestration (`process_manual`, runtime assembly, retrieval execution).
- Adding two-stage chat into this file directly risks:
  - state complexity growth,
  - duplicated error handling,
  - reduced testability.
- `OllamaEmbeddingProvider` has significant fallback logic in one class; similar complexity may emerge for chat unless separated into smaller strategy helpers.
- Chunking and embedding limits are loosely coupled today; large-chunk behavior can still push complexity into embedding fallback.

## E) Decisions Needed Before Milestone 2

- Stage-1 JSON schema definition:
  - required fields (chunk IDs, rationale, confidence, page anchors).
- Stage-2 answer policy:
  - refusal threshold,
  - citation density/format,
  - handling conflicting evidence.
- Chat model/provider default and configurability path:
  - `config.yaml` already includes `providers.chat`, but runtime usage is pending.
- Session behavior:
  - per-manual scoping vs global corpus scope,
  - multi-turn memory retention policy.
- Streaming vs non-streaming UI behavior for chat responses.
- Whether to introduce automated tests now for retrieval/chat contracts before feature expansion.
