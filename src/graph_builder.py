"""Backward compatibility shim for graph_builder module.

This module is deprecated. Please use:
    from mail_butler.commands.ingest import run
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Use 'mail-butler ingest' or 'from mail_butler.commands.ingest import run' instead",
    DeprecationWarning,
    stacklevel=2,
)


def main() -> None:
    """Backward compatible main function."""
    from mail_butler.commands.ingest import run
    run()


if __name__ == "__main__":
    main()
