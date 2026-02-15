"""Configuration loading for MANTIS."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel


class AppPathsConfig(BaseModel):
    name: str = "MANTIS"
    data_dir: str = "./data"
    manuals_dir: str = "./data/manuals"
    extracted_dir: str = "./data/extracted"
    chroma_dir: str = "./data/chroma"
    meta_dir: str = "./data/meta"


class ProviderModelConfig(BaseModel):
    provider: str
    model: str
    base_url: str = "http://localhost:11434"
    batch_size: int = 32


class ProvidersConfig(BaseModel):
    embeddings: ProviderModelConfig
    chat: ProviderModelConfig


class VectorStoreConfig(BaseModel):
    provider: str = "chroma"
    collection_name: str = "mantis_chunks"


class RetrievalConfig(BaseModel):
    semantic_weight: float = 0.55
    lexical_weight: float = 0.45
    semantic_top_n: int = 8
    lexical_top_n: int = 8
    default_top_k: int = 5
    strong_match_threshold: float = 0.45


class MantisConfig(BaseModel):
    app: AppPathsConfig
    providers: ProvidersConfig
    vector_store: VectorStoreConfig
    retrieval: RetrievalConfig


def load_config(config_path: str = "config.yaml") -> MantisConfig:
    """Load application config from YAML file."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {config_path}")
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return MantisConfig.model_validate(data)
