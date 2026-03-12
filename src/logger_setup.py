"""
logger_setup.py — Rotating logger for the desktop application.
Writes to %LOCALAPPDATA%/SteamNFCLauncher/logs/  (Windows Store compatible).
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_log_dir() -> str:
    """
    Use %LOCALAPPDATA% so the app can write without elevation —
    required for Windows Store / MSIX sandbox.
    """
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "SteamNFCLauncher", "logs")


def setup_logger() -> logging.Logger:
    log_dir  = get_log_dir()
    log_path = os.path.join(log_dir, "app.log")
    Path(log_dir).mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("SteamNFCDesktop")
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s  %(levelname)-8s  %(module)-20s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    fh = RotatingFileHandler(log_path, maxBytes=5*1024*1024, backupCount=5, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)
    logger.info("Desktop logger → %s", log_path)
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger("SteamNFCDesktop")
