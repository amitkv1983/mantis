# Milestone 2: Evidence-First Conservative Chat

This milestone adds two-stage local chat on top of Milestone 1 retrieval.

## Flow

1. User asks a question in chat.
2. `HybridRetriever.search(question, top_k)` runs first.
3. Conservative gates apply before LLM calls:
   - If no READY manuals: `kind=not_ready`.
   - If no retrieval results: `kind=not_found`.
   - If `strong_match=False`: `kind=weak_match` and closest matches shown.
4. If strong retrieval exists, Stage 1 evidence selection runs (LLM JSON mode).
5. If Stage 1 says not answerable or confidence < `0.55`: `kind=refusal`.
6. Otherwise Stage 2 answer generation runs using only selected chunks.

## Strong Match Gating

- Uses existing `strong_match_threshold` from `config.yaml` under `retrieval.strong_match_threshold`.
- Logic source: `app/core/hybrid_retriever.py` + `app/core/guardrails.py`.

## Stage 1 JSON Schema

Stage 1 must output strict JSON only:

```json
{
  "answerable": true,
  "confidence": 0.82,
  "selected_chunks": [
    {
      "chunk_id": "...",
      "manual_id": "...",
      "manual_name": "...",
      "page_start": 10,
      "page_end": 10,
      "section_path": ["..."],
      "heading": "...",
      "reason": "..."
    }
  ],
  "notes": "..."
}
```

- Parser: `app/core/evidence_selector.py`.
- Invalid JSON is treated as non-answerable (`confidence=0`).

## Stage 2 Output Format

Stage 2 returns markdown with exact sections:

- `## Answer:`
- `## Evidence:`
- `## Citations:`

Rules enforced by prompt and post-processing in `app/core/answer_generator.py`:
- Use only selected chunks.
- Evidence quotes are short (<= 25 words).
- Citations include manual + page list.

## Conservative Thresholds

- Stage 1 confidence threshold is fixed at `0.55` in `app/core/chat_service.py`.
- Below threshold triggers `kind=refusal` and closest matches.

## Open Page Buttons

Chat output includes page navigation buttons.
- Clicking sets:
  - `st.session_state["viewer_manual_id"]`
  - `st.session_state["viewer_page"]`
- UI source: `app/ui/components/chat_panel.py`.

## Manual Test Checklist

1. READY gate:
   - With no READY manuals, ask any question.
   - Expected: `not_ready` message, no LLM answer.

2. Not found:
   - Ask unrelated query against indexed corpus.
   - Expected: `not_found`.

3. Weak match:
   - Ask very broad/vague query.
   - Expected: warning (`weak_match`) and closest matches with Open Page buttons.

4. Refusal:
   - Ask query requiring unavailable details.
   - Expected: `refusal` if Stage 1 confidence < 0.55.

5. Answer:
   - Ask direct question covered by indexed text.
   - Expected: `answer` markdown with Evidence and Citations sections plus Open Page suggestions.
