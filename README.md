# MANTIS

Manual-Anchored Navigation & Technical Intelligence System.

MANTIS is a local-first, cloud-ready Python prototype for indexing PDF manuals and retrieving grounded text spans with hybrid search.

## Milestones

### Milestone 1 (implemented)
- Upload one or more manuals.
- Extract text from PDFs with PyMuPDF.
- Detect likely headings (text-only heuristics).
- Build section-aware chunks.
- Embed chunks with local Ollama embeddings.
- Store vectors in persistent Chroma.
- Build in-memory BM25 index.
- Run hybrid retrieval (semantic + lexical).
- Open target page in a right-panel viewer.

### Milestone 2 (implemented)
- Evidence-first conservative chat with two stages.
- Stage 1: strict JSON evidence selection.
- Stage 2: answer generation using only selected evidence.
- Conservative gates for not-ready / not-found / weak-match / refusal.
- Chat output includes citations and Open Page buttons.

## Local Setup

1. Create and activate a virtual environment:
```bash
python -m venv .venv
.venv\\Scripts\\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Install and start Ollama:
```bash
ollama serve
```

4. Pull the embedding model:
```bash
ollama pull nomic-embed-text
```

5. Pull the chat model (Milestone 2):
```bash
ollama pull qwen2.5:7b-instruct
```

6. Run Streamlit:
```bash
streamlit run app/ui/streamlit_app.py
```

## One-Command Restart (Windows PowerShell)

From repo root:
```powershell
.\restart_mantis.ps1
```

Optional:
```powershell
.\restart_mantis.ps1 -SkipInstall
.\restart_mantis.ps1 -Port 8502
```

## Usage

1. Upload PDF manuals in the left panel.
2. Adjust processing settings if needed.
3. Select manuals and click **Process Selected** (or **Process All**).
4. Enter a query in the center panel and run search.
5. Click **Open Page** on a result to render a manual page in the right panel.
6. Use chat for evidence-first Q&A:
   - No READY manuals => `not_ready` (no LLM answer generation).
   - No results => `not_found`.
   - Weak retrieval match => `weak_match` + closest matches.
   - Stage 1 confidence < 0.55 => `refusal` + closest matches.
   - Otherwise => grounded answer with evidence and citations.

## Data Layout

- `data/manuals/` stores source PDFs.
- `data/extracted/` stores extracted pages and chunk JSONL files.
- `data/chroma/` stores persistent Chroma data.
- `data/meta/manuals.json` stores the manual registry.

## Smoke Test (Ollama embeddings endpoint)

Use:
```bash
python -m app.core.smoke_ollama
```

This checks connectivity to Ollama and validates that embedding output is returned.
