"""Configuration loading utilities."""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from mail_butler.config.models import (
    LLMConfig,
    EmbeddingConfig,
    MailConfig,
    Neo4jConfig,
    GraphitiConfig,
    AppConfig,
)

_dotenv_loaded = False


def _ensure_dotenv_loaded() -> None:
    """Ensure .env file is loaded."""
    global _dotenv_loaded
    if _dotenv_loaded:
        return
    project_root = Path(__file__).resolve().parent.parent.parent
    dotenv_path = project_root / ".env"
    load_dotenv(dotenv_path=dotenv_path)
    _dotenv_loaded = True


def _get_required_env(name: str) -> str:
    """Get required environment variable."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"缺少环境变量：{name}")
    return value


def _get_optional_env(name: str) -> Optional[str]:
    """Get optional environment variable."""
    return os.getenv(name)


def _parse_optional_port(value: Optional[str]) -> Optional[int]:
    """Parse optional port number."""
    if not value:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"端口格式错误：{value}") from exc


def _parse_bool(value: Optional[str], default: bool) -> bool:
    """Parse boolean value."""
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"布尔配置格式错误：{value}")


def _parse_required_int(name: str) -> int:
    """Parse required integer environment variable."""
    value = _get_required_env(name)
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"整数配置格式错误：{name}") from exc


def _parse_optional_int(name: str, default: int) -> int:
    """Parse optional integer environment variable."""
    value = _get_optional_env(name)
    if not value:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"整数配置格式错误：{name}") from exc
    if parsed <= 0:
        raise ValueError(f"整数配置必须为正数：{name}")
    return parsed


def _get_required_with_fallback(primary: str, fallback: str) -> str:
    """Get required environment variable with fallback."""
    value = _get_optional_env(primary)
    if value:
        return value
    value = _get_optional_env(fallback)
    if value:
        return value
    raise RuntimeError(f"缺少环境变量：{primary} 或 {fallback}")


def load_mail_accounts() -> list[MailConfig]:
    """Load mail account configurations."""
    _ensure_dotenv_loaded()

    accounts: list[MailConfig] = []

    base_server = _get_optional_env("MAIL_SERVER")
    base_user = _get_optional_env("MAIL_USER")
    base_pass = _get_optional_env("MAIL_PASS")
    base_port = _parse_optional_port(_get_optional_env("MAIL_PORT"))
    base_label = _get_optional_env("MAIL_LABEL")
    base_backend = _get_optional_env("MAIL_BACKEND")
    if base_server or base_user or base_pass:
        if not base_server or not base_user or not base_pass:
            raise RuntimeError("邮箱配置不完整：MAIL_SERVER/MAIL_USER/MAIL_PASS 必须同时提供")
        accounts.append(
            MailConfig(
                server=base_server,
                user=base_user,
                password=base_pass,
                port=base_port,
                label=base_label,
                backend=base_backend,
            )
        )

    index = 1
    while True:
        server = _get_optional_env(f"MAIL_SERVER_{index}")
        user = _get_optional_env(f"MAIL_USER_{index}")
        password = _get_optional_env(f"MAIL_PASS_{index}")
        port = _parse_optional_port(_get_optional_env(f"MAIL_PORT_{index}"))
        label = _get_optional_env(f"MAIL_LABEL_{index}")
        backend = _get_optional_env(f"MAIL_BACKEND_{index}")
        if not server and not user and not password and port is None and not label and not backend:
            break
        if not server or not user or not password:
            raise RuntimeError(
                f"邮箱配置不完整：MAIL_SERVER_{index}/MAIL_USER_{index}/MAIL_PASS_{index} 必须同时提供"
            )
        accounts.append(
            MailConfig(
                server=server,
                user=user,
                password=password,
                port=port,
                label=label,
                backend=backend,
            )
        )
        index += 1

    return accounts


def load_config() -> AppConfig:
    """Load application configuration."""
    _ensure_dotenv_loaded()

    mail_port = _parse_optional_port(_get_optional_env("MAIL_PORT"))
    vision_enabled = _parse_bool(_get_optional_env("VISION_ENABLED"), True)

    mail_server = _get_optional_env("MAIL_SERVER")
    mail_user = _get_optional_env("MAIL_USER")
    mail_pass = _get_optional_env("MAIL_PASS")
    mail_label = _get_optional_env("MAIL_LABEL")
    mail_backend = _get_optional_env("MAIL_BACKEND")
    if mail_server and mail_user and mail_pass:
        mail_config = MailConfig(
            server=mail_server,
            user=mail_user,
            password=mail_pass,
            port=mail_port,
            label=mail_label,
            backend=mail_backend,
        )
    else:
        accounts = load_mail_accounts()
        if not accounts:
            raise RuntimeError(
                "缺少邮箱配置：MAIL_SERVER/MAIL_USER/MAIL_PASS 或 MAIL_SERVER_1/MAIL_USER_1/MAIL_PASS_1"
            )
        mail_config = accounts[0]

    return AppConfig(
        llm=LLMConfig(
            api_base=_get_required_env("LLM_API_BASE"),
            api_key=_get_required_env("LLM_API_KEY"),
            model=_get_required_env("LLM_MODEL_NAME"),
        ),
        embedding=EmbeddingConfig(
            provider=_get_required_env("EMBEDDING_PROVIDER"),
            api_base=_get_required_env("EMBEDDING_BASE_URL"),
            api_key=_get_required_env("EMBEDDING_API_KEY"),
            model=_get_required_env("EMBEDDING_MODEL"),
        ),
        mail=mail_config,
        neo4j=Neo4jConfig(
            uri=_get_required_env("NEO4J_URI"),
            user=_get_required_env("NEO4J_USER"),
            password=_get_required_env("NEO4J_PASS"),
        ),
        vision_enabled=vision_enabled,
    )


def load_graphiti_config() -> GraphitiConfig:
    """Load Graphiti configuration."""
    _ensure_dotenv_loaded()

    model = _get_optional_env("GRAPHITI_LLM_MODEL") or _get_required_env("LLM_MODEL_NAME")
    small_model = _get_optional_env("GRAPHITI_LLM_SMALL_MODEL") or model
    api_base = _get_required_with_fallback("GRAPHITI_LLM_BASE_URL", "LLM_API_BASE")
    api_key = _get_required_with_fallback("GRAPHITI_LLM_API_KEY", "LLM_API_KEY")
    llm_timeout_seconds = _parse_optional_int("GRAPHITI_LLM_TIMEOUT_SECONDS", 60)
    embedding_model = _get_optional_env("GRAPHITI_EMBEDDING_MODEL") or _get_required_env(
        "EMBEDDING_MODEL"
    )
    embedding_api_base = _get_required_with_fallback(
        "GRAPHITI_EMBEDDING_BASE_URL", "EMBEDDING_BASE_URL"
    )
    embedding_api_key = _get_required_with_fallback(
        "GRAPHITI_EMBEDDING_API_KEY", "EMBEDDING_API_KEY"
    )
    embedding_timeout_seconds = _parse_optional_int("GRAPHITI_EMBEDDING_TIMEOUT_SECONDS", 60)
    embedding_batch_size = _parse_optional_int("GRAPHITI_EMBEDDING_BATCH_SIZE", 10)

    return GraphitiConfig(
        api_base=api_base,
        api_key=api_key,
        model=model,
        small_model=small_model,
        llm_timeout_seconds=llm_timeout_seconds,
        embedding_api_base=embedding_api_base,
        embedding_api_key=embedding_api_key,
        embedding_model=embedding_model,
        embedding_dim=_parse_required_int("GRAPHITI_EMBEDDING_DIM"),
        embedding_timeout_seconds=embedding_timeout_seconds,
        embedding_batch_size=embedding_batch_size,
        group_id=_get_optional_env("GRAPHITI_GROUP_ID"),
        init_schema=_parse_bool(_get_optional_env("GRAPHITI_INIT_SCHEMA"), False),
    )


def load_agent_llm_config() -> LLMConfig:
    """Load agent LLM configuration."""
    _ensure_dotenv_loaded()

    api_base = _get_required_with_fallback("AGENT_LLM_API_BASE", "LLM_API_BASE")
    api_key = _get_required_with_fallback("AGENT_LLM_API_KEY", "LLM_API_KEY")
    model = _get_optional_env("AGENT_LLM_MODEL") or _get_required_env("LLM_MODEL_NAME")

    return LLMConfig(
        api_base=api_base,
        api_key=api_key,
        model=model,
    )
