"""Moduli core di business logic per SmartCollaudo PRO."""

from smartcollaudo.core.control_key import build_control_key, is_numeric_only_description, normalize_text
from smartcollaudo.core.docx_extractor import ControlRow, DocxExtractionResult, extract_docx_controls
from smartcollaudo.core.report_builder import (
    PreflightSummary,
    ReportResult,
    build_comparison_dataframes,
    export_report_excel,
    generate_report,
    run_preflight,
)
from smartcollaudo.core.updater import (
    DownloadResult,
    UpdateCheckResult,
    check_for_updates,
    download_update,
    is_newer_version,
    parse_version,
)

__all__ = [
    "ControlRow",
    "DocxExtractionResult",
    "DownloadResult",
    "PreflightSummary",
    "ReportResult",
    "UpdateCheckResult",
    "build_comparison_dataframes",
    "build_control_key",
    "check_for_updates",
    "download_update",
    "export_report_excel",
    "extract_docx_controls",
    "generate_report",
    "is_newer_version",
    "is_numeric_only_description",
    "normalize_text",
    "parse_version",
    "run_preflight",
]
