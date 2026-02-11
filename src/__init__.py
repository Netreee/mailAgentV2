"""Backward compatibility - import from mail_butler instead.

This module is deprecated. Please use:
    from mail_butler import ...
instead of:
    from src import ...
"""

import warnings

warnings.warn(
    "Importing from 'src' is deprecated. Use 'mail_butler' instead.",
    DeprecationWarning,
    stacklevel=2,
)
