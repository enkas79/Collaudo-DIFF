"""Worker QThread per eseguire I/O, report e verifiche aggiornamento fuori dal main thread."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from smartcollaudo.core.docx_extractor import DocxExtractionResult, extract_docx_controls
from smartcollaudo.core.report_builder import PreflightSummary, ReportResult, generate_report, run_preflight
from smartcollaudo.core.updater import DownloadResult, UpdateCheckResult, check_for_updates, download_update


class UpdateCheckWorker(QThread):
    """Esegue la verifica aggiornamenti in background."""

    finished_check = pyqtSignal(object, bool)  # (UpdateCheckResult, is_manual)

    def __init__(
        self,
        current_version: str,
        is_manual: bool = False,
        update_url: str | None = None,
        github_repository: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.current_version = current_version
        self.is_manual = is_manual
        self.update_url = update_url
        self.github_repository = github_repository

    def run(self) -> None:
        result: UpdateCheckResult = check_for_updates(
            current_version=self.current_version,
            update_url=self.update_url,
            github_repository=self.github_repository,
        )
        self.finished_check.emit(result, self.is_manual)


class UpdateDownloadWorker(QThread):
    """Scarica un pacchetto di aggiornamento in background."""

    progress_changed = pyqtSignal(int)
    finished_download = pyqtSignal(object)  # DownloadResult

    def __init__(self, download_url: str, destination_dir: Path | None = None, parent=None) -> None:
        super().__init__(parent)
        self.download_url = download_url
        self.destination_dir = destination_dir

    def run(self) -> None:
        result: DownloadResult = download_update(
            download_url=self.download_url,
            destination_dir=self.destination_dir,
            progress_callback=self.progress_changed.emit,
        )
        self.finished_download.emit(result)


class DocumentScanWorker(QThread):
    """Analizza i documenti aggiunti per aggiornare stato, controlli e avvisi in tabella."""

    file_scanned = pyqtSignal(object)  # DocxExtractionResult
    finished_scan = pyqtSignal(object)  # PreflightSummary

    def __init__(self, file_paths: list[Path], use_activex: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.file_paths = file_paths
        self.use_activex = use_activex

    def run(self) -> None:
        for path in self.file_paths:
            res: DocxExtractionResult = extract_docx_controls(path, use_activex=self.use_activex)
            self.file_scanned.emit(res)
        summary: PreflightSummary = run_preflight(self.file_paths, use_activex=self.use_activex)
        self.finished_scan.emit(summary)


class ReportGenerationWorker(QThread):
    """Esegue il preflight e genera il report Excel in background."""

    progress_changed = pyqtSignal(int, str)
    finished_report = pyqtSignal(object)  # ReportResult
    failed_report = pyqtSignal(str)

    def __init__(
        self,
        file_paths: list[Path],
        output_path: Path,
        use_activex: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.file_paths = file_paths
        self.output_path = output_path
        self.use_activex = use_activex

    def run(self) -> None:
        try:
            result: ReportResult = generate_report(
                file_paths=self.file_paths,
                output_path=self.output_path,
                use_activex=self.use_activex,
                progress_callback=self.progress_changed.emit,
            )
            self.finished_report.emit(result)
        except Exception as exc:
            self.failed_report.emit(str(exc))
