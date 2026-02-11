"""Backward compatibility shim for semantic_extractor module.

This module is deprecated. Please use:
    from mail_butler.llm.extractor import PromoExtractor, PromoMetadata, is_promo_extraction_enabled, get_promo_extract_timeout
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.llm.extractor' instead of 'semantic_extractor'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.llm.extractor import (
    PromoExtractor,
    PromoMetadata,
    is_promo_extraction_enabled,
    get_promo_extract_timeout,
)

__all__ = [
    "PromoExtractor",
    "PromoMetadata",
    "is_promo_extraction_enabled",
    "get_promo_extract_timeout",
]
