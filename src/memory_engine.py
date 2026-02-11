"""Backward compatibility shim for memory_engine module.

This module is deprecated. Please use:
    from mail_butler.graph.engine import GraphitiEngine, build_episode_payload, EpisodePayload
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.graph.engine' instead of 'memory_engine'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.graph.engine import GraphitiEngine, build_episode_payload, EpisodePayload

__all__ = ["GraphitiEngine", "build_episode_payload", "EpisodePayload"]
