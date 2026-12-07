"""Controllo aggiornamenti remoto (GitHub Releases / endpoint JSON) e download installer."""

from __future__ import annotations

import json
import os
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from packaging.version import InvalidVersion, Version

from smartcollaudo.config import logger
from smartcollaudo.version import APP_NAME


@dataclass(slots=True)
class UpdateCheckResult:
    """Risultato della verifica aggiornamenti."""

    configured: bool
    update_available: bool
    current_version: str
    latest_version: str | None = None
    release_notes: str = ""
    download_url: str = ""
    html_url: str = ""
    message: str = ""
    error: str | None = None


@dataclass(slots=True)
class DownloadResult:
    """Risultato del download di un aggiornamento."""

    success: bool
    file_path: Path | None = None
    message: str = ""
    error: str | None = None


def parse_version(raw_version: str) -> Version:
    """Converte una stringa versione (es. 'v1.2.0' o '1.2.0') in oggetto Version."""
    cleaned = raw_version.strip().lstrip("vV")
    return Version(cleaned)


def is_newer_version(remote_version: str, current_version: str) -> bool:
    """Restituisce True se remote_version e' strettamente maggiore di current_version."""
    try:
        return parse_version(remote_version) > parse_version(current_version)
    except InvalidVersion:
        return remote_version.strip() != current_version.strip()


def resolve_update_endpoint(
    update_url: str | None = None,
    github_repository: str | None = None,
) -> str:
    """Risolve l'URL JSON/API per il controllo aggiornamenti."""
    if update_url is not None:
        return update_url.strip()

    env_url = os.getenv("SMARTCOLLAUDO_UPDATE_URL", "").strip()
    if env_url:
        return env_url

    repo = (
        github_repository.strip()
        if github_repository is not None
        else os.getenv("SMARTCOLLAUDO_GITHUB_REPOSITORY", "").strip()
    )
    if repo:
        return f"https://api.github.com/repos/{repo}/releases/latest"

    return ""


def _pick_download_url(payload: dict) -> str:
    """Estrae il link di download piu' adatto dal payload JSON (GitHub o custom)."""
    direct_url = str(payload.get("download_url") or "").strip()
    if direct_url:
        return direct_url

    assets = payload.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "").lower()
            url = str(asset.get("browser_download_url") or "").strip()
            if url and name.endswith((".exe", ".msi", ".zip")):
                return url
        for asset in assets:
            if isinstance(asset, dict) and asset.get("browser_download_url"):
                return str(asset["browser_download_url"]).strip()

    return str(payload.get("html_url") or "").strip()


def check_for_updates(
    current_version: str,
    update_url: str | None = None,
    github_repository: str | None = None,
    timeout: float = 8.0,
) -> UpdateCheckResult:
    """Verifica la disponibilita' di nuove versioni interrogando l'endpoint configurato."""
    endpoint = resolve_update_endpoint(update_url=update_url, github_repository=github_repository)
    if not endpoint:
        return UpdateCheckResult(
            configured=False,
            update_available=False,
            current_version=current_version,
            message="Endpoint aggiornamenti non configurato.",
        )

    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"}:
        return UpdateCheckResult(
            configured=False,
            update_available=False,
            current_version=current_version,
            message="URL aggiornamenti non valido (richiesto http/https).",
            error=f"Schema non supportato: {parsed.scheme}",
        )

    request = urllib.request.Request(
        endpoint,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{current_version}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw_data = response.read().decode("utf-8")
        payload = json.loads(raw_data)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return UpdateCheckResult(
                configured=True,
                update_available=False,
                current_version=current_version,
                message="Nessuna release pubblicata sul repository.",
            )
        logger.warning("Errore HTTP durante verifica aggiornamenti: %s", exc)
        return UpdateCheckResult(
            configured=True,
            update_available=False,
            current_version=current_version,
            message=f"Errore server durante verifica aggiornamenti (HTTP {exc.code}).",
            error=str(exc),
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        logger.warning("Errore di rete/parsing durante verifica aggiornamenti: %s", exc)
        return UpdateCheckResult(
            configured=True,
            update_available=False,
            current_version=current_version,
            message="Impossibile contattare il server aggiornamenti.",
            error=str(exc),
        )

    latest_raw = str(payload.get("tag_name") or payload.get("version") or "").strip()
    if not latest_raw:
        return UpdateCheckResult(
            configured=True,
            update_available=False,
            current_version=current_version,
            message="Risposta server priva di numero di versione.",
            error="Campo tag_name/version assente",
        )

    latest_clean = latest_raw.lstrip("vV")
    available = is_newer_version(latest_clean, current_version)
    release_notes = str(payload.get("body") or payload.get("notes") or "").strip()
    html_url = str(payload.get("html_url") or "").strip()
    download_url = _pick_download_url(payload)

    message = (
        f"Nuova versione disponibile: {latest_clean} (attuale: {current_version})."
        if available
        else f"SmartCollaudo PRO e' gia' aggiornato alla versione {current_version}."
    )

    return UpdateCheckResult(
        configured=True,
        update_available=available,
        current_version=current_version,
        latest_version=latest_clean,
        release_notes=release_notes,
        download_url=download_url,
        html_url=html_url,
        message=message,
    )


def download_update(
    download_url: str,
    destination_dir: Path | None = None,
    timeout: float = 30.0,
    progress_callback: Callable[[int], None] | None = None,
) -> DownloadResult:
    """Scarica l'installer o pacchetto aggiornato in locale senza bloccare la GUI."""
    parsed = urlparse(download_url)
    if parsed.scheme not in {"http", "https"}:
        return DownloadResult(
            success=False,
            message="URL di download non valido.",
            error=f"Schema non supportato: {parsed.scheme}",
        )

    target_dir = destination_dir or (Path(tempfile.gettempdir()) / "SmartCollaudoUpdates")
    target_dir.mkdir(parents=True, exist_ok=True)
    file_name = Path(parsed.path).name or "SmartCollaudo_Update.bin"
    target_file = target_dir / file_name

    request = urllib.request.Request(download_url, headers={"User-Agent": APP_NAME})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, target_file.open("wb") as out:
            total_header = response.headers.get("Content-Length")
            total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
            downloaded = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if progress_callback and total_bytes > 0:
                    progress_callback(min(100, int((downloaded / total_bytes) * 100)))
        if progress_callback:
            progress_callback(100)
        return DownloadResult(
            success=True,
            file_path=target_file,
            message=f"Aggiornamento scaricato in {target_file}",
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Errore download aggiornamento %s: %s", download_url, exc)
        return DownloadResult(
            success=False,
            message="Errore durante il download dell'aggiornamento.",
            error=str(exc),
        )
