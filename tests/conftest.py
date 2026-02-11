"""Pytest fixtures for mail_butler tests."""

import pytest
from pathlib import Path


@pytest.fixture
def project_root() -> Path:
    """Get project root directory."""
    return Path(__file__).parent.parent


@pytest.fixture
def sample_env(tmp_path: Path, monkeypatch) -> Path:
    """Create a minimal .env for testing."""
    env_content = """
LLM_API_BASE=https://test.example.com
LLM_API_KEY=test-key
LLM_MODEL_NAME=test-model
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASS=test
EMBEDDING_PROVIDER=test
EMBEDDING_BASE_URL=https://test.example.com
EMBEDDING_MODEL=test-model
EMBEDDING_API_KEY=test-key
GRAPHITI_EMBEDDING_DIM=768
MAIL_SERVER=imap.test.com
MAIL_USER=test@test.com
MAIL_PASS=test-pass
"""
    env_file = tmp_path / ".env"
    env_file.write_text(env_content.strip())
    monkeypatch.chdir(tmp_path)
    return env_file
