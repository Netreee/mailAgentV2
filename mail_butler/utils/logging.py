"""Non-intrusive logging configuration."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

_LOG_FILE: Optional[Path] = None
_INITIALIZED = False


def setup_logging(
    name: str = "mail_butler",
    level: int = logging.INFO,
    log_dir: Optional[Path] = None,
) -> Path:
    """Configure logging without redirecting stdout/stderr.

    Returns the path to the log file.
    """
    global _LOG_FILE, _INITIALIZED

    if _INITIALIZED and _LOG_FILE:
        return _LOG_FILE

    if log_dir is None:
        project_root = Path(__file__).resolve().parent.parent.parent
        log_dir = project_root / "data" / "logs"

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{datetime.now():%Y%m%d-%H%M%S}.log"

    # Configure Chinese level names
    logging.addLevelName(logging.DEBUG, "调试")
    logging.addLevelName(logging.INFO, "信息")
    logging.addLevelName(logging.WARNING, "警告")
    logging.addLevelName(logging.ERROR, "错误")
    logging.addLevelName(logging.CRITICAL, "严重")

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    # Clear existing handlers
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    # File handler - all levels
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # Console handler - only errors (non-intrusive)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.ERROR)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    logger.info("日志已初始化，路径：%s", log_file)

    _LOG_FILE = log_file
    _INITIALIZED = True
    return log_file


def get_logger(name: str = "mail_butler") -> logging.Logger:
    """Get the configured logger."""
    return logging.getLogger(name)


def get_log_file() -> Optional[Path]:
    """Get the current log file path."""
    return _LOG_FILE
