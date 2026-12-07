"""Normalizzazione dei campi di controllo e generazione chiavi semantiche."""

from __future__ import annotations

import re
import unicodedata

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_NUMERIC_ONLY_RE = re.compile(r"^\s*\d+(?:[.,]\d+)*\s*$")


def clean_cell_text(value: str | None) -> str:
    """Pulisce spazi multipli, tabulazioni e caratteri invisibili da una cella."""
    if not value:
        return ""
    text = value.replace("\u2002", " ").replace("\xa0", " ").strip()
    return _MULTI_SPACE_RE.sub(" ", text)


def normalize_text(value: str | None) -> str:
    """Normalizza un testo per il confronto semantico (minuscolo, ASCII, alfanumerico)."""
    cleaned = clean_cell_text(value)
    if not cleaned:
        return ""
    # Converte eventuali caratteri accentati nella forma base ASCII.
    decomposed = unicodedata.normalize("NFKD", cleaned)
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
    tokens = _NON_ALNUM_RE.sub(" ", ascii_text).strip()
    return _MULTI_SPACE_RE.sub(" ", tokens)


def is_numeric_only_description(description: str | None) -> bool:
    """Restituisce True se la descrizione contiene soltanto numeri/punteggiatura di sezione (es. '5.1')."""
    cleaned = clean_cell_text(description)
    if not cleaned:
        return False
    return bool(_NUMERIC_ONLY_RE.match(cleaned))


def build_control_key(
    section: str | None,
    description: str | None,
    instrument: str | None,
    requirement: str | None,
) -> str:
    """Costruisce la chiave semantica univoca SEM::<sezione>||<descrizione>||<strumento>||<richiesta>."""
    norm_section = normalize_text(section) or "senza sezione"
    norm_description = normalize_text(description)
    norm_instrument = normalize_text(instrument)
    norm_requirement = normalize_text(requirement)
    return f"SEM::{norm_section}||{norm_description}||{norm_instrument}||{norm_requirement}"
