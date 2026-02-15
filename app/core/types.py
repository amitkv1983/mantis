"""Shared typed models and provider interfaces for MANTIS."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return the current UTC time as ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


class ManualStatus(str, Enum):
    NEW = "NEW"
    INDEXING = "INDEXING"
    READY = "READY"
    ERROR = "ERROR"


class ManualSettings(BaseModel):
    chunk_size: int = 1100
    overlap: int = 180
    embedding_model: str = "nomic-embed-text"


class ManualRecord(BaseModel):
    manual_id: str
    filename: str
    original_name: str
    file_hash: str
    status: ManualStatus = ManualStatus.NEW
    created_at: str = Field(default_factory=utc_now_iso)
    last_indexed_at: Optional[str] = None
    last_error: Optional[str] = None
    settings: ManualSettings = Field(default_factory=ManualSettings)


class PageRecord(BaseModel):
    page_num: int
    text: str


class HeadingRecord(BaseModel):
    page_num: int
    line_index: int
    text: str
    level: int = 0


class ChunkRecord(BaseModel):
    chunk_id: str
    manual_id: str
    manual_name: str
    page_start: int
    page_end: int
    section_path: list[str]
    heading: str
    text: str


class SearchBadge(str, Enum):
    SEM = "SEM"
    LEX = "LEX"
    BOTH = "BOTH"


class SearchResult(BaseModel):
    chunk_id: str
    manual_id: str
    manual_name: str
    page_start: int
    page_end: int
    section_path: list[str]
    heading: str
    snippet: str
    semantic_score: float = 0.0
    lexical_score: float = 0.0
    combined_score: float = 0.0
    badge: SearchBadge = SearchBadge.SEM


class SelectedChunkRef(BaseModel):
    chunk_id: str
    manual_id: str
    manual_name: str
    page_start: int
    page_end: int
    section_path: list[str]
    heading: str
    reason: str


class EvidenceSelection(BaseModel):
    answerable: bool
    confidence: float = Field(ge=0.0, le=1.0)
    selected_chunks: list[SelectedChunkRef] = Field(default_factory=list)
    notes: str = ""


class EvidenceQuote(BaseModel):
    quote: str
    manual_name: str
    page: int


class Citation(BaseModel):
    manual_name: str
    pages: list[int]


class OpenPageSuggestion(BaseModel):
    manual_id: str
    manual_name: str
    page: int


class ChatResponse(BaseModel):
    kind: Literal["answer", "refusal", "weak_match", "not_ready", "not_found"]
    answer_markdown: str = ""
    evidence_quotes: list[EvidenceQuote] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    closest_matches: list[SearchResult] = Field(default_factory=list)
    open_page_suggestions: list[OpenPageSuggestion] = Field(default_factory=list)


class EmbeddingProvider(Protocol):
    """Interface for text embedding providers."""

    model: str

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a query text."""


class ChatProvider(Protocol):
    """Interface for chat providers."""

    model: str

    def generate(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> str:
        """Generate a response from chat-formatted messages."""


class VectorStoreQueryResult(BaseModel):
    chunk_id: str
    text: str
    metadata: dict[str, Any]
    distance: float


class VectorStore(Protocol):
    """Interface for vector storage backends."""

    def upsert_chunks(
        self,
        chunks: list[ChunkRecord],
        embeddings: list[list[float]],
    ) -> None:
        """Upsert chunk vectors into store."""

    def query(
        self,
        query_embedding: list[float],
        top_k: int,
    ) -> list[VectorStoreQueryResult]:
        """Query nearest chunks."""

    def delete_manual(self, manual_id: str) -> None:
        """Delete all vectors for a manual."""
