"""Configuration data classes."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class LLMConfig:
    """LLM API configuration."""

    api_base: str
    api_key: str
    model: str


@dataclass(frozen=True)
class EmbeddingConfig:
    """Embedding API configuration."""

    provider: str
    api_base: str
    api_key: str
    model: str


@dataclass(frozen=True)
class MailConfig:
    """Mail server configuration."""

    server: str
    user: str
    password: str
    port: Optional[int] = None
    label: Optional[str] = None
    backend: Optional[str] = None


@dataclass(frozen=True)
class Neo4jConfig:
    """Neo4j database configuration."""

    uri: str
    user: str
    password: str


@dataclass(frozen=True)
class GraphitiConfig:
    """Graphiti configuration."""

    api_base: str
    api_key: str
    model: str
    small_model: str
    llm_timeout_seconds: int
    embedding_api_base: str
    embedding_api_key: str
    embedding_model: str
    embedding_dim: int
    embedding_timeout_seconds: int
    embedding_batch_size: int
    group_id: Optional[str]
    init_schema: bool


@dataclass(frozen=True)
class AppConfig:
    """Application configuration."""

    llm: LLMConfig
    embedding: EmbeddingConfig
    mail: MailConfig
    neo4j: Neo4jConfig
    vision_enabled: bool
