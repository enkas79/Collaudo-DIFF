"""Metadati di versione e risoluzione risorse (compatibile con PyInstaller)."""

from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "SmartCollaudo PRO"
APP_AUTHOR = "enkas79"
APP_LOG_DIR_NAME = "SmartCollaudo"

CHANGELOG: dict[str, str] = {
    "1.2.0": (
        "- Implementato motore core (chiavi semantiche, estrazione DOCX, report Excel).\n"
        "- Aggiunto sistema di controllo e download aggiornamenti in background.\n"
        "- Rinnovata interfaccia PyQt6 con QSS centralizzato e worker asincroni.\n"
        "- Corretti packaging PyInstaller, logging rotativo UTF-8 e test suite."
    ),
    "1.1.0": "- Aggiunto pacchetto smartcollaudo/ con finestra base e menu Aiuto.",
}


def resolve_resource_path(relative_path: str) -> Path:
    """Risolve un file risorsa sia in sviluppo sia nel bundle PyInstaller (_MEIPASS)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / relative_path
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent.parent / relative_path


def read_app_version() -> str:
    """Legge la versione corrente da version.txt nella root del progetto."""
    version_file = resolve_resource_path("version.txt")
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


APP_VERSION = read_app_version()
