"""Minimal smoke test for Ollama embeddings endpoint."""

from __future__ import annotations

import argparse
import sys

from app.core.embeddings_ollama import OllamaEmbeddingProvider


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:11434")
    parser.add_argument("--model", default="nomic-embed-text")
    args = parser.parse_args()

    provider = OllamaEmbeddingProvider(
        model=args.model,
        base_url=args.base_url,
        batch_size=1,
    )
    try:
        vec = provider.embed_query("mantis smoke test")
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: {exc}")
        return 1
    print(f"OK: embedding_dim={len(vec)} model={args.model} base_url={args.base_url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
