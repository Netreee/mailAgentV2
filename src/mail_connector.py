"""Backward compatibility shim for mail_connector module.

This module is deprecated. Please use:
    from mail_butler.core import MailItem, MailAttachment
    from mail_butler.core.mail_client import MailClient
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.core' instead of 'mail_connector'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.core.mail_types import MailAttachment, MailItem
from mail_butler.core.mail_client import MailClient


def main() -> None:
    """Backward compatible main function."""
    from mail_butler.commands.fetch import run
    run()


__all__ = ["MailAttachment", "MailItem", "MailClient", "main"]

if __name__ == "__main__":
    main()
