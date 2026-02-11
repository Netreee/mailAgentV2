"""Tests for configuration loading."""

import pytest
from mail_butler.config.models import LLMConfig, MailConfig, AppConfig


def test_llm_config_creation():
    """Test LLMConfig dataclass creation."""
    config = LLMConfig(
        api_base="https://api.example.com",
        api_key="test-key",
        model="test-model",
    )
    assert config.api_base == "https://api.example.com"
    assert config.api_key == "test-key"
    assert config.model == "test-model"


def test_mail_config_creation():
    """Test MailConfig dataclass creation."""
    config = MailConfig(
        server="imap.example.com",
        user="user@example.com",
        password="password",
        port=993,
        label="Test Account",
        backend="imaplib",
    )
    assert config.server == "imap.example.com"
    assert config.port == 993
    assert config.backend == "imaplib"


def test_mail_config_optional_fields():
    """Test MailConfig with optional fields."""
    config = MailConfig(
        server="imap.example.com",
        user="user@example.com",
        password="password",
    )
    assert config.port is None
    assert config.label is None
    assert config.backend is None
