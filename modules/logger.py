"""
llamdrop - logger.py
Centralized structured logging with safe fallback when log directory is unavailable.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

_DEFAULT_LOG_DIR = os.path.join(os.path.expanduser("~"), ".llamdrop", "logs")
_DEFAULT_LOG_FILE = os.path.join(_DEFAULT_LOG_DIR, "llamdrop.log")
_LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
_CONFIGURED = False


def _resolve_level() -> int:
    """Return configured log level from LLAMDROP_LOG_LEVEL (default WARNING)."""
    raw = os.environ.get("LLAMDROP_LOG_LEVEL", "WARNING").strip().upper()
    return getattr(logging, raw, logging.WARNING)


def configure_logging(log_file: str | None = None, level: int | None = None) -> logging.Logger:
    """Configure the root 'llamdrop' logger once and return it."""
    global _CONFIGURED
    root_logger = logging.getLogger("llamdrop")
    resolved_level = _resolve_level() if level is None else level
    root_logger.setLevel(resolved_level)

    if _CONFIGURED and log_file is None:
        return root_logger

    if not root_logger.handlers:
        root_logger.addHandler(logging.NullHandler())

    target_file = log_file or os.environ.get("LLAMDROP_LOG_FILE") or _DEFAULT_LOG_FILE
    if not os.environ.get("LLAMDROP_DISABLE_FILE_LOG"):
        try:
            os.makedirs(os.path.dirname(target_file), exist_ok=True)
            handler = RotatingFileHandler(
                target_file,
                maxBytes=512 * 1024,
                backupCount=2,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            handler.setLevel(resolved_level)
            root_logger.addHandler(handler)
        except OSError:
            # Stay non-fatal in read-only or sandboxed environments.
            pass

    _CONFIGURED = True
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the 'llamdrop' namespace."""
    configure_logging()
    short = name.removeprefix("modules.").removeprefix("llamdrop.")
    if short == "llamdrop":
        return logging.getLogger("llamdrop")
    return logging.getLogger(f"llamdrop.{short}")
