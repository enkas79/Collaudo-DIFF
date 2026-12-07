"""Estrazione strutturata dei controlli dalle schede di collaudo Word (.docx)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from docx import Document

from smartcollaudo.config import ACTIVEX_AVAILABLE, logger
from smartcollaudo.core.control_key import (
    build_control_key,
    clean_cell_text,
    is_numeric_only_description,
    normalize_text,
)

_HEADER_SYNONYMS = {
    "nr": {"nr", "n", "num", "numero"},
    "description": {"controllo", "descrizione", "verifica"},
    "instrument": {"strumento", "strumenti", "mezzo"},
    "requirement": {"richiesta", "tolleranza", "valore richiesto"},
    "measured": {"misurata", "risultato", "valore", "esito", "rilevata"},
    "operator": {"operatore", "firma", "eseguito da"},
    "date": {"data"},
}


@dataclass(slots=True)
class ControlRow:
    """Singola riga di controllo estratta da un documento Word."""

    section: str
    nr: str
    description: str
    instrument: str
    requirement: str
    measured: str
    operator: str
    date: str
    control_key: str
    source_file: str


@dataclass(slots=True)
class DocxExtractionResult:
    """Esito completo dell'estrazione di un singolo file .docx."""

    file_path: Path
    rows: list[ControlRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    activex_used: bool = False
    error: str | None = None


def _row_unique_cells(row) -> list[str]:
    """Estrae i testi delle celle di una riga evitando duplicati dovuti a celle unite orizzontalmente."""
    values: list[str] = []
    seen_tc_ids: set[int] = set()
    for cell in row.cells:
        tc_id = id(cell._tc)
        if tc_id in seen_tc_ids:
            continue
        seen_tc_ids.add(tc_id)
        values.append(clean_cell_text(cell.text))
    return values


def _detect_header_mapping(cells: list[str]) -> dict[str, int] | None:
    """Riconosce una riga di intestazione tabella e mappa gli indici di colonna."""
    mapping: dict[str, int] = {}
    for idx, raw_cell in enumerate(cells):
        norm = normalize_text(raw_cell)
        if not norm:
            continue
        for field_name, synonyms in _HEADER_SYNONYMS.items():
            if norm in synonyms and field_name not in mapping:
                mapping[field_name] = idx
    if "description" in mapping and ("requirement" in mapping or "measured" in mapping or "instrument" in mapping):
        return mapping
    return None


def _extract_section_title(cells: list[str]) -> str | None:
    """Estrae un titolo sezione da righe a cella unita / testo unico non numerico."""
    non_empty = [c for c in cells if c]
    if not non_empty:
        return None
    unique_texts = list(dict.fromkeys(non_empty))
    if len(unique_texts) == 1:
        candidate = unique_texts[0]
        if candidate.lower() in {"prima pagina", "gruppi"}:
            return None
        if len(candidate) >= 3 and not is_numeric_only_description(candidate):
            return candidate
    return None


def _has_activex_controls(document: Document) -> bool:
    """Verifica se nel documento XML sono presenti controlli ActiveX/legacy form."""
    body_xml = document._element.xml
    return "w:control" in body_xml or "ocx" in body_xml.lower()


def extract_docx_controls(file_path: str | Path, use_activex: bool = False) -> DocxExtractionResult:
    """Estrae le righe di controllo da un file .docx, preservando sezione e numerazione logica."""
    path = Path(file_path)
    result = DocxExtractionResult(file_path=path)

    if not path.exists():
        result.error = f"File non trovato: {path}"
        return result

    try:
        document = Document(str(path))
    except Exception as exc:
        logger.exception("Errore apertura DOCX %s", path)
        result.error = f"Impossibile aprire '{path.name}': {exc}"
        return result

    if _has_activex_controls(document):
        if use_activex and not ACTIVEX_AVAILABLE:
            result.warnings.append(
                f"{path.name}: rilevati controlli ActiveX, ma Word/pywin32 non e' disponibile su questo sistema."
            )
        elif use_activex and ACTIVEX_AVAILABLE:
            result.activex_used = True

    current_section = "Senza sezione"
    table_major_index = 2  # I primi controlli tecnici partono convenzionalmente da 3.1.

    for table in document.tables:
        header_map: dict[str, int] | None = None
        section_for_table: str | None = None
        row_counter = 0

        for row in table.rows:
            cells = _row_unique_cells(row)
            if not any(cells):
                continue

            detected_header = _detect_header_mapping(cells)
            if detected_header is not None:
                header_map = detected_header
                if row_counter == 0:
                    table_major_index += 1
                    row_counter = 0
                continue

            section_candidate = _extract_section_title(cells)
            if section_candidate is not None and (header_map is None or len(set(cells)) <= 2):
                section_for_table = section_candidate
                current_section = section_candidate
                continue

            if header_map is None:
                continue

            def _get(field_name: str, _cells: list[str] = cells, _map: dict[str, int] = header_map) -> str:
                col_idx = _map.get(field_name)
                if col_idx is None or col_idx >= len(_cells):
                    return ""
                return _cells[col_idx]

            description = _get("description")
            if not description or is_numeric_only_description(description):
                continue

            row_counter += 1
            raw_nr = _get("nr")
            nr = raw_nr or f"{table_major_index}.{row_counter}"
            instrument = _get("instrument")
            requirement = _get("requirement")
            measured = _get("measured")
            operator = _get("operator")
            date = _get("date")
            section_name = section_for_table or current_section

            control_key = build_control_key(
                section=section_name,
                description=description,
                instrument=instrument,
                requirement=requirement,
            )

            result.rows.append(
                ControlRow(
                    section=section_name,
                    nr=nr,
                    description=description,
                    instrument=instrument,
                    requirement=requirement,
                    measured=measured,
                    operator=operator,
                    date=date,
                    control_key=control_key,
                    source_file=path.name,
                )
            )

    if not result.rows:
        result.warnings.append(f"{path.name}: nessuna riga di controllo valida estratta.")

    logger.info("Estratte %d righe da %s", len(result.rows), path)
    return result
