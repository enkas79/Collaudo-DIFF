"""Configurazione applicativa, logging rotativo e disponibilita' ActiveX/COM."""

from __future__ import annotations

import logging
import os
import platform
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .version import APP_LOG_DIR_NAME, APP_NAME

DEFAULT_GITHUB_REPOSITORY = "enkas79/Collaudo-DIFF"


def _detect_portable_root() -> Path | None:
    """Rileva la directory portatile se e' presente il file marcatore portable.txt."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent)
    candidates.append(Path.cwd())
    candidates.append(Path(__file__).resolve().parent.parent)

    for base_dir in candidates:
        if (base_dir / "portable.txt").is_file():
            return base_dir
    return None


def resolve_log_file() -> Path:
    """Restituisce un percorso log stabile, supportando la modalita' portatile (portable.txt)."""
    portable_root = _detect_portable_root()
    if portable_root is not None:
        log_dir = portable_root / "data"
    else:
        appdata_dir = os.getenv("APPDATA")
        log_dir = Path(appdata_dir) / APP_LOG_DIR_NAME if appdata_dir else Path.home() / f".{APP_LOG_DIR_NAME.lower()}"

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = Path.cwd()

    return log_dir / "SmartCollaudo.log"


LOG_FILE = resolve_log_file()
logger = logging.getLogger(APP_NAME)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configura il logger applicativo con rotazione su file UTF-8 (idempotente)."""
    logger.setLevel(level)
    if not logger.handlers:
        formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")
        try:
            handler: logging.Handler = RotatingFileHandler(
                LOG_FILE,
                maxBytes=2 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
        except OSError:
            handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


try:
    import win32com.client as win32  # type: ignore

    try:
        import pythoncom  # type: ignore
    except ImportError:
        pythoncom = None

    PYWIN32_AVAILABLE = True
except ImportError:
    win32 = None
    pythoncom = None
    PYWIN32_AVAILABLE = False

WINDOWS_AVAILABLE = platform.system().lower() == "windows"
ACTIVEX_AVAILABLE = WINDOWS_AVAILABLE and PYWIN32_AVAILABLE
