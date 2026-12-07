"""Confronto multi-documento e generazione del report Excel comparativo."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from smartcollaudo.config import logger
from smartcollaudo.core.control_key import normalize_text
from smartcollaudo.core.docx_extractor import ControlRow, DocxExtractionResult, extract_docx_controls

_RATIO_RE = re.compile(r"^\s*([-+]?\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*$")
_FLOAT_RE = re.compile(r"^\s*[-+]?\d+(?:[.,]\d+)?\s*$")


@dataclass(slots=True)
class PreflightSummary:
    """Riepilogo del controllo preliminare sui documenti selezionati."""

    valid_files: list[Path] = field(default_factory=list)
    missing_files: list[Path] = field(default_factory=list)
    total_rows: int = 0
    unique_controls: int = 0
    warnings: list[str] = field(default_factory=list)
    extractions: list[DocxExtractionResult] = field(default_factory=list)


@dataclass(slots=True)
class ReportResult:
    """Risultato finale della generazione del report Excel."""

    output_path: Path
    analisi_df: pd.DataFrame
    diagnostica_df: pd.DataFrame
    ambigui_df: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    total_controls: int = 0


def _compute_mean_value(values: list[str]) -> str | float | None:
    """Calcola la media dei valori numerici o in formato frazionario (es. 0.2/1000)."""
    ratios: list[tuple[float, str]] = []
    scalars: list[float] = []

    for raw in values:
        text = raw.strip()
        if not text:
            continue
        ratio_match = _RATIO_RE.match(text)
        if ratio_match:
            num = float(ratio_match.group(1).replace(",", "."))
            den = ratio_match.group(2).replace(",", ".")
            ratios.append((num, den))
            continue
        if _FLOAT_RE.match(text):
            scalars.append(float(text.replace(",", ".")))

    if ratios and not scalars:
        denominators = {den for _, den in ratios}
        if len(denominators) == 1:
            den = next(iter(denominators))
            avg = sum(num for num, _ in ratios) / len(ratios)
            return f"{round(avg, 6):g}/{den}"
    if scalars and not ratios:
        return round(sum(scalars) / len(scalars), 6)
    return None


def run_preflight(file_paths: Sequence[str | Path], use_activex: bool = False) -> PreflightSummary:
    """Esegue il controllo preliminare sui file DOCX prima di generare il report."""
    summary = PreflightSummary()
    unique_keys: set[str] = set()

    for raw_path in file_paths:
        path = Path(raw_path)
        if not path.exists():
            summary.missing_files.append(path)
            summary.warnings.append(f"File mancante: {path}")
            continue

        extraction = extract_docx_controls(path, use_activex=use_activex)
        summary.extractions.append(extraction)
        if extraction.error:
            summary.warnings.append(extraction.error)
        else:
            summary.valid_files.append(path)
            summary.total_rows += len(extraction.rows)
            unique_keys.update(row.control_key for row in extraction.rows)
        summary.warnings.extend(extraction.warnings)

    summary.unique_controls = len(unique_keys)
    return summary


def build_comparison_dataframes(
    extractions: Sequence[DocxExtractionResult],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Costruisce i tre DataFrame del report Excel: Analisi, Diagnostica e Ambigui."""
    file_names = [res.file_path.name for res in extractions]
    grouped: dict[str, dict[str, ControlRow]] = defaultdict(dict)
    ordered_keys: list[str] = []

    for res in extractions:
        fname = res.file_path.name
        for row in res.rows:
            if row.control_key not in grouped:
                ordered_keys.append(row.control_key)
            if fname not in grouped[row.control_key]:
                grouped[row.control_key][fname] = row

    analisi_rows: list[dict[str, object]] = []
    diagnostica_rows: list[dict[str, object]] = []
    desc_to_keys: dict[str, set[str]] = defaultdict(set)
    key_meta: dict[str, tuple[ControlRow, list[str], list[str], str]] = {}

    for key in ordered_keys:
        by_file = grouped[key]
        sample_row = next(iter(by_file.values()))
        present_files = [fn for fn in file_names if fn in by_file]
        missing_files = [fn for fn in file_names if fn not in by_file]

        unique_nrs: list[str] = []
        for fn in present_files:
            nr = by_file[fn].nr
            if nr and nr not in unique_nrs:
                unique_nrs.append(nr)

        nr_label = " | ".join(unique_nrs)
        nr_mismatch = len(unique_nrs) > 1

        row_dict: dict[str, object] = {
            "Nr": nr_label,
            "Descrizione": sample_row.description,
            "Richiesta": sample_row.requirement,
        }
        measured_values: list[str] = []
        for fn in file_names:
            if fn in by_file:
                val = by_file[fn].measured or "N.P."
                measured_values.append(by_file[fn].measured)
                if nr_mismatch and by_file[fn].nr:
                    row_dict[fn] = f"{val} {{{by_file[fn].nr}}}"
                else:
                    row_dict[fn] = val
            else:
                row_dict[fn] = None

        row_dict["MEDIA"] = _compute_mean_value(measured_values)
        analisi_rows.append(row_dict)

        desc_to_keys[normalize_text(sample_row.description)].add(key)
        key_meta[key] = (sample_row, present_files, missing_files, nr_label)

        if nr_mismatch or missing_files:
            if nr_mismatch and missing_files:
                stato = "NR DIVERSO + FILE MANCANTI"
                dettaglio = "Numerazione disallineata tra documenti e controllo assente in alcuni file."
            elif nr_mismatch:
                stato = "NR DIVERSO TRA FILE"
                dettaglio = (
                    "Il numero progressivo cambia, ma il controllo e' stato mantenuto "
                    "allineato per chiave semantica."
                )
            else:
                stato = "ASSENTE IN ALCUNI FILE"
                dettaglio = "Controllo non rilevato in tutti i documenti confrontati."

            diagnostica_rows.append(
                {
                    "Stato": stato,
                    "Sezione": sample_row.section,
                    "Nr": nr_label,
                    "Descrizione": sample_row.description,
                    "Strumento": sample_row.instrument,
                    "Richiesta": sample_row.requirement,
                    "File presenti": " | ".join(present_files),
                    "File mancanti": " | ".join(missing_files) if missing_files else None,
                    "Dettaglio": dettaglio,
                    "ControlKey": key,
                }
            )

    ambigui_rows: list[dict[str, object]] = []
    for norm_desc, keys in desc_to_keys.items():
        if not norm_desc or len(keys) <= 1:
            continue
        for key in sorted(keys):
            sample_row, present_files, _, nr_label = key_meta[key]
            ambigui_rows.append(
                {
                    "Stato": "DESCRIZIONE DUPLICATA CON CHIAVE DIVERSA",
                    "Sezione": sample_row.section,
                    "Nr": nr_label,
                    "Descrizione": sample_row.description,
                    "Strumento": sample_row.instrument,
                    "Richiesta": sample_row.requirement,
                    "File": " | ".join(present_files),
                    "Dettaglio": "Verificare se sono controlli realmente distinti o descrizioni da uniformare.",
                    "ControlKey": key,
                }
            )

    analisi_cols = ["Nr", "Descrizione", "Richiesta", *file_names, "MEDIA"]
    diag_cols = [
        "Stato",
        "Sezione",
        "Nr",
        "Descrizione",
        "Strumento",
        "Richiesta",
        "File presenti",
        "File mancanti",
        "Dettaglio",
        "ControlKey",
    ]
    amb_cols = [
        "Stato",
        "Sezione",
        "Nr",
        "Descrizione",
        "Strumento",
        "Richiesta",
        "File",
        "Dettaglio",
        "ControlKey",
    ]

    analisi_df = pd.DataFrame(analisi_rows, columns=analisi_cols)
    diagnostica_df = pd.DataFrame(diagnostica_rows, columns=diag_cols)
    ambigui_df = pd.DataFrame(ambigui_rows, columns=amb_cols)
    return analisi_df, diagnostica_df, ambigui_df


def _style_worksheet(worksheet) -> None:
    """Applica formattazione leggibile al foglio Excel generato con openpyxl."""
    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    worksheet.freeze_panes = "A2"
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col_idx, column_cells in enumerate(worksheet.columns, start=1):
        max_len = max((len(str(c.value or "")) for c in column_cells[:200]), default=10)
        width = min(max(max_len + 3, 12), 52)
        worksheet.column_dimensions[get_column_letter(col_idx)].width = width


def export_report_excel(
    output_path: str | Path,
    analisi_df: pd.DataFrame,
    diagnostica_df: pd.DataFrame,
    ambigui_df: pd.DataFrame,
) -> Path:
    """Esporta i tre fogli nel file Excel di destinazione usando openpyxl."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        with pd.ExcelWriter(str(target), engine="openpyxl") as writer:
            analisi_df.to_excel(writer, sheet_name="Analisi", index=False)
            diagnostica_df.to_excel(writer, sheet_name="Diagnostica", index=False)
            ambigui_df.to_excel(writer, sheet_name="Ambigui", index=False)

            for sheet_name in ("Analisi", "Diagnostica", "Ambigui"):
                _style_worksheet(writer.sheets[sheet_name])
    except PermissionError as exc:
        raise PermissionError(
            f"Impossibile scrivere il file '{target.name}'. Chiudi Microsoft Excel se il file e' aperto e riprova."
        ) from exc

    logger.info("Report Excel salvato in %s", target)
    return target


def generate_report(
    file_paths: Sequence[str | Path],
    output_path: str | Path,
    use_activex: bool = False,
    progress_callback: Callable[[int, str], None] | None = None,
) -> ReportResult:
    """Esegue estrazione, confronto e salvataggio del report Excel completo."""
    if not file_paths:
        raise ValueError("Seleziona almeno un file DOCX prima di generare il report.")

    extractions: list[DocxExtractionResult] = []
    warnings: list[str] = []
    total_files = len(file_paths)

    for idx, raw_path in enumerate(file_paths, start=1):
        path = Path(raw_path)
        if progress_callback:
            pct = int(((idx - 1) / total_files) * 70)
            progress_callback(pct, f"Analisi {path.name}...")
        extraction = extract_docx_controls(path, use_activex=use_activex)
        warnings.extend(extraction.warnings)
        if extraction.error:
            warnings.append(extraction.error)
        else:
            extractions.append(extraction)

    if not extractions:
        raise RuntimeError("Nessun documento DOCX valido da analizzare.")

    if progress_callback:
        progress_callback(80, "Confronto controlli e generazione tabelle...")

    analisi_df, diagnostica_df, ambigui_df = build_comparison_dataframes(extractions)

    if progress_callback:
        progress_callback(92, "Salvataggio report Excel...")

    target = export_report_excel(output_path, analisi_df, diagnostica_df, ambigui_df)

    if progress_callback:
        progress_callback(100, "Report completato.")

    return ReportResult(
        output_path=target,
        analisi_df=analisi_df,
        diagnostica_df=diagnostica_df,
        ambigui_df=ambigui_df,
        warnings=warnings,
        total_controls=len(analisi_df),
    )
