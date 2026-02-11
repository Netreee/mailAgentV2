"""Backward compatibility shim for runtime module.

This module is deprecated. Please use:
    from mail_butler.config import ...
    from mail_butler.utils.logging import ...
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.config' instead of 'runtime'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.config.models import (
    LLMConfig,
    EmbeddingConfig,
    MailConfig,
    Neo4jConfig,
    GraphitiConfig,
    AppConfig,
)
from mail_butler.config.loader import (
    load_config,
    load_graphiti_config,
    load_agent_llm_config,
    load_mail_accounts,
)
from mail_butler.utils.logging import (
    setup_logging as init_logging,
    get_logger,
    get_log_file,
)


def print_summary(message: str) -> None:
    """Backward compatible print function."""
    print(message)


__all__ = [
    "LLMConfig",
    "EmbeddingConfig",
    "MailConfig",
    "Neo4jConfig",
    "GraphitiConfig",
    "AppConfig",
    "load_config",
    "load_graphiti_config",
    "load_agent_llm_config",
    "load_mail_accounts",
    "init_logging",
    "get_logger",
    "get_log_file",
    "print_summary",
]
