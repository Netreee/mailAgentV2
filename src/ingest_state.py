"""Backward compatibility shim for ingest_state module.

This module is deprecated. Please use:
    from mail_butler.core.ingest_state import IngestState, IngestKey
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.core.ingest_state' instead of 'ingest_state'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.core.ingest_state import IngestState, IngestKey

__all__ = ["IngestState", "IngestKey"]
