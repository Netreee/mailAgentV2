"""Backward compatibility shim for llm_client module.

This module is deprecated. Please use:
    from mail_butler.llm.vision import VisionClient
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.llm.vision' instead of 'llm_client'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.llm.vision import VisionClient

__all__ = ["VisionClient"]
