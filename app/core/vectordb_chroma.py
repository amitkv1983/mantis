"""Persistent Chroma vector store implementation."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import chromadb

from app.core.types import ChunkRecord, VectorStore, VectorStoreQueryResult

logger = logging.getLogger(__name__)


class ChromaVectorStore(VectorStore):
    """Embedded ChromaDB vector storage."""

    def __init__(self, path: Path, collection_name: str = "mantis_chunks"):
        self.path = path
        self.path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(self.path))
        self.collection = self.client.get_or_create_collection(name=collection_name)

    def upsert_chunks(
        self,
        chunks: list[ChunkRecord],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings length mismatch.")
        if not chunks:
            return
        ids = [chunk.chunk_id for chunk in chunks]
        docs = [chunk.text for chunk in chunks]
        metas = [
            {
                "manual_id": chunk.manual_id,
                "manual_name": chunk.manual_name,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "heading": chunk.heading,
                "section_path": json.dumps(chunk.section_path, ensure_ascii=False),
            }
            for chunk in chunks
        ]
        self.collection.upsert(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)
        logger.info("Upserted %s chunks into Chroma.", len(chunks))

    def query(self, query_embedding: list[float], top_k: int) -> list[VectorStoreQueryResult]:
        if top_k <= 0:
            return []
        result = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["metadatas", "documents", "distances"],
        )
        ids = result.get("ids", [[]])[0]
        docs = result.get("documents", [[]])[0]
        metas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        output: list[VectorStoreQueryResult] = []
        for cid, doc, meta, dist in zip(ids, docs, metas, distances):
            output.append(
                VectorStoreQueryResult(
                    chunk_id=cid,
                    text=doc or "",
                    metadata=meta or {},
                    distance=float(dist),
                )
            )
        return output

    def delete_manual(self, manual_id: str) -> None:
        self.collection.delete(where={"manual_id": manual_id})
        logger.info("Deleted vectors for manual_id=%s", manual_id)
