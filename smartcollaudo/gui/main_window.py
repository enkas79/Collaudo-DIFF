"""Finestra principale dell'applicazione SmartCollaudo PRO."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSettings, Qt, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from smartcollaudo.config import ACTIVEX_AVAILABLE, DEFAULT_GITHUB_REPOSITORY, logger
from smartcollaudo.core.docx_extractor import DocxExtractionResult
from smartcollaudo.core.report_builder import PreflightSummary, ReportResult
from smartcollaudo.core.updater import DownloadResult, UpdateCheckResult
from smartcollaudo.gui.workers import (
    DocumentScanWorker,
    ReportGenerationWorker,
    UpdateCheckWorker,
    UpdateDownloadWorker,
)
from smartcollaudo.version import APP_AUTHOR, APP_NAME, APP_VERSION, resolve_resource_path

_COL_STATUS = 0
_COL_FILE = 1
_COL_CONTROLS = 2
_COL_WARNINGS = 3
_COL_PATH = 4
_COL_SIZE = 5


def _open_path_in_os(target: Path) -> None:
    """Apre un file o una cartella con l'applicazione predefinita di sistema."""
    if sys.platform.startswith("win"):
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


class ReportDoneDialog(QDialog):
    """Finestra finale essenziale dopo la generazione del report Excel."""

    def __init__(self, result: ReportResult, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.result = result
        self.setWindowTitle("Report Excel generato")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        info_label = QLabel(
            f"<b>Report salvato con successo</b><br><br>"
            f"Controlli confrontati: <b>{result.total_controls}</b><br>"
            f"Avvisi rilevati: <b>{len(result.warnings)}</b><br>"
            f"Percorso: <code>{result.output_path}</code>"
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)

        open_excel_btn = QPushButton("Apri Excel")
        open_excel_btn.setObjectName("PrimaryButton")
        open_excel_btn.clicked.connect(lambda: _open_path_in_os(self.result.output_path))

        open_dir_btn = QPushButton("Apri Cartella")
        open_dir_btn.clicked.connect(lambda: _open_path_in_os(self.result.output_path.parent))

        copy_btn = QPushButton("Copia Percorso")
        copy_btn.clicked.connect(self._copy_path)

        close_btn = QPushButton("Chiudi")
        close_btn.clicked.connect(self.accept)

        actions_row.addWidget(open_excel_btn)
        actions_row.addWidget(open_dir_btn)
        actions_row.addWidget(copy_btn)
        actions_row.addWidget(close_btn)
        layout.addLayout(actions_row)

    def _copy_path(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(str(self.result.output_path))


class SmartCollaudoWindow(QMainWindow):
    """Finestra principale di SmartCollaudo PRO."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1120, 740)

        icon_path = resolve_resource_path("CollaudoPro.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._settings = QSettings(APP_AUTHOR, APP_NAME)
        self._file_paths: list[Path] = []
        self._scan_cache: dict[Path, DocxExtractionResult] = {}
        self._last_report: ReportResult | None = None

        self._update_worker: UpdateCheckWorker | None = None
        self._download_worker: UpdateDownloadWorker | None = None
        self._scan_worker: DocumentScanWorker | None = None
        self._report_worker: ReportGenerationWorker | None = None

        self._build_menu_bar()
        self._build_ui()
        self._restore_state()
        self.statusBar().showMessage(f"Pronto — {APP_NAME} v{APP_VERSION}")
        self._start_update_check(is_manual=False)

    def _build_menu_bar(self) -> None:
        file_menu = self.menuBar().addMenu("&File")

        add_action = QAction("&Aggiungi DOCX...", self)
        add_action.setShortcut("Ctrl+O")
        add_action.triggered.connect(self._add_files_dialog)
        file_menu.addAction(add_action)

        open_proj_action = QAction("Apri &Progetto...", self)
        open_proj_action.triggered.connect(self._load_project_dialog)
        file_menu.addAction(open_proj_action)

        save_proj_action = QAction("&Salva Progetto...", self)
        save_proj_action.setShortcut("Ctrl+S")
        save_proj_action.triggered.connect(self._save_project_dialog)
        file_menu.addAction(save_proj_action)

        file_menu.addSeparator()
        exit_action = QAction("&Esci", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu("&Aiuto")

        about_action = help_menu.addAction("&Informazioni")
        about_action.triggered.connect(self._show_about)

        update_action = help_menu.addAction("&Controlla Aggiornamenti")
        update_action.triggered.connect(lambda: self._start_update_check(is_manual=True))

        guide_action = help_menu.addAction("&Guida")
        guide_action.triggered.connect(self._show_guide)

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 10, 12, 10)
        root_layout.setSpacing(8)

        # Intestazione compatta
        header_row = QHBoxLayout()
        header_col = QVBoxLayout()
        header_col.setSpacing(2)
        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("HeaderTitle")
        subtitle_lbl = QLabel("Confronto schede di collaudo Word (.docx) ed esportazione report Excel")
        subtitle_lbl.setObjectName("HeaderSubtitle")
        header_col.addWidget(title_lbl)
        header_col.addWidget(subtitle_lbl)
        header_row.addLayout(header_col, stretch=1)
        root_layout.addLayout(header_row)

        # Splitter a due colonne
        self.splitter = QSplitter(Qt.Orientation.Horizontal)

        # Colonna sinistra: filtro + comandi + tabella documenti + percorso selezionato
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 4, 0)
        left_layout.setSpacing(8)

        toolbar_row = QHBoxLayout()
        toolbar_row.setSpacing(8)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filtra documenti per nome o stato...")
        self.filter_input.textChanged.connect(self._apply_filter)

        self.add_btn = QPushButton("Aggiungi")
        self.add_btn.setObjectName("PrimaryButton")
        self.add_btn.clicked.connect(self._add_files_dialog)

        self.remove_btn = QPushButton("Rimuovi")
        self.remove_btn.clicked.connect(self._remove_selected_files)

        self.clear_btn = QPushButton("Svuota")
        self.clear_btn.setObjectName("DangerButton")
        self.clear_btn.clicked.connect(self._clear_files)

        toolbar_row.addWidget(self.filter_input, stretch=1)
        toolbar_row.addWidget(self.add_btn)
        toolbar_row.addWidget(self.remove_btn)
        toolbar_row.addWidget(self.clear_btn)
        left_layout.addLayout(toolbar_row)

        self.doc_table = QTableWidget(0, 6)
        self.doc_table.setHorizontalHeaderLabels(["Stato", "File", "Controlli", "Avvisi", "Percorso", "Dimensione"])
        self.doc_table.setAlternatingRowColors(True)
        self.doc_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.doc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.doc_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.doc_table.customContextMenuRequested.connect(self._show_table_context_menu)
        self.doc_table.itemSelectionChanged.connect(self._update_selected_path_label)
        self.doc_table.itemDoubleClicked.connect(self._open_selected_document)

        header = self.doc_table.horizontalHeader()
        header.setSectionResizeMode(_COL_STATUS, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_FILE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_COL_CONTROLS, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_WARNINGS, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_PATH, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_COL_SIZE, QHeaderView.ResizeMode.ResizeToContents)

        # Vista compatta attiva come predefinita
        self.doc_table.setColumnHidden(_COL_PATH, True)
        self.doc_table.setColumnHidden(_COL_SIZE, True)
        left_layout.addWidget(self.doc_table, stretch=1)

        self.selected_path_lbl = QLabel("Nessun documento selezionato.")
        self.selected_path_lbl.setObjectName("PathDisplay")
        self.selected_path_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        left_layout.addWidget(self.selected_path_lbl)

        self.splitter.addWidget(left_widget)

        # Colonna destra: pannello a schede Operazioni / Riepilogo
        self.side_tabs = QTabWidget()
        self.side_tabs.setMinimumWidth(300)

        # Scheda Operazioni
        ops_tab = QWidget()
        ops_layout = QVBoxLayout(ops_tab)
        ops_layout.setSpacing(10)

        options_box = QGroupBox("Opzioni analisi")
        options_layout = QVBoxLayout(options_box)
        self.auto_open_chk = QCheckBox("Apri report Excel al termine")
        self.auto_open_chk.setChecked(False)
        self.compact_view_chk = QCheckBox("Vista tabella compatta")
        self.compact_view_chk.setChecked(True)
        self.compact_view_chk.toggled.connect(self._toggle_compact_view)
        self.activex_chk = QCheckBox("Usa conversione ActiveX (Windows + Word)")
        self.activex_chk.setEnabled(ACTIVEX_AVAILABLE)
        self.activex_chk.setChecked(ACTIVEX_AVAILABLE)
        options_layout.addWidget(self.auto_open_chk)
        options_layout.addWidget(self.compact_view_chk)
        options_layout.addWidget(self.activex_chk)
        ops_layout.addWidget(options_box)

        self.generate_btn = QPushButton("Genera Report Excel")
        self.generate_btn.setObjectName("PrimaryButton")
        self.generate_btn.clicked.connect(self._start_report_generation)
        ops_layout.addWidget(self.generate_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        ops_layout.addWidget(self.progress_bar)

        self.progress_lbl = QLabel("In attesa di documenti.")
        self.progress_lbl.setWordWrap(True)
        ops_layout.addWidget(self.progress_lbl)
        ops_layout.addStretch(1)

        ops_exit_btn = QPushButton("Esci")
        ops_exit_btn.clicked.connect(self.close)
        ops_layout.addWidget(ops_exit_btn)
        self.side_tabs.addTab(ops_tab, "Operazioni")

        # Scheda Riepilogo
        summary_tab = QWidget()
        summary_layout = QVBoxLayout(summary_tab)
        summary_layout.setSpacing(10)

        summary_box = QGroupBox("Riepilogo sessione")
        summary_box_layout = QVBoxLayout(summary_box)
        self.summary_lbl = QLabel("Documenti caricati: 0\nControlli rilevati: 0\nAvvisi: 0")
        self.summary_lbl.setWordWrap(True)
        summary_box_layout.addWidget(self.summary_lbl)
        summary_layout.addWidget(summary_box)
        summary_layout.addStretch(1)

        summary_exit_btn = QPushButton("Esci")
        summary_exit_btn.clicked.connect(self.close)
        summary_layout.addWidget(summary_exit_btn)
        self.side_tabs.addTab(summary_tab, "Riepilogo")

        self.splitter.addWidget(self.side_tabs)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        root_layout.addWidget(self.splitter, stretch=1)

        self.setCentralWidget(central)

    def _restore_state(self) -> None:
        geometry = self._settings.value("window_geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        splitter_state = self._settings.value("splitter_state")
        if splitter_state is not None:
            self.splitter.restoreState(splitter_state)
        compact = self._settings.value("compact_view", True, type=bool)
        self.compact_view_chk.setChecked(compact)
        self._toggle_compact_view(compact)

    def shutdown_workers(self) -> None:
        """Attende il completamento dei worker in esecuzione prima della chiusura."""
        for worker in (
            self._update_worker,
            self._download_worker,
            self._scan_worker,
            self._report_worker,
        ):
            if worker is not None and worker.isRunning():
                worker.wait(3000)

    def closeEvent(self, event) -> None:
        self._settings.setValue("window_geometry", self.saveGeometry())
        self._settings.setValue("splitter_state", self.splitter.saveState())
        self._settings.setValue("compact_view", self.compact_view_chk.isChecked())
        self.shutdown_workers()
        super().closeEvent(event)

    def _toggle_compact_view(self, compact: bool) -> None:
        self.doc_table.setColumnHidden(_COL_PATH, compact)
        self.doc_table.setColumnHidden(_COL_SIZE, compact)

    def _add_files_dialog(self) -> None:
        last_dir = str(self._settings.value("last_dir", str(Path.home())))
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleziona schede di collaudo Word",
            last_dir,
            "Documenti Word (*.docx);;Tutti i file (*.*)",
        )
        if not files:
            return
        self._settings.setValue("last_dir", str(Path(files[0]).parent))
        self.add_document_paths([Path(p) for p in files])

    def add_document_paths(self, paths: list[Path]) -> None:
        added = False
        for path in paths:
            resolved = path.resolve()
            if resolved.suffix.lower() != ".docx":
                continue
            if resolved not in self._file_paths:
                self._file_paths.append(resolved)
                added = True
        if added:
            self._refresh_table()
            self._start_background_scan()

    def _remove_selected_files(self) -> None:
        selected_rows = sorted({idx.row() for idx in self.doc_table.selectedIndexes()}, reverse=True)
        if not selected_rows:
            return
        paths_to_remove = {
            Path(self.doc_table.item(row, _COL_PATH).text())
            for row in selected_rows
            if self.doc_table.item(row, _COL_PATH) is not None
        }
        self._file_paths = [p for p in self._file_paths if p not in paths_to_remove]
        for path in paths_to_remove:
            self._scan_cache.pop(path, None)
        self._refresh_table()

    def _clear_files(self) -> None:
        self._file_paths.clear()
        self._scan_cache.clear()
        self._refresh_table()
        self.selected_path_lbl.setText("Nessun documento selezionato.")

    def _refresh_table(self) -> None:
        self.doc_table.setRowCount(0)
        total_controls = 0
        total_warnings = 0

        for path in self._file_paths:
            row_idx = self.doc_table.rowCount()
            self.doc_table.insertRow(row_idx)
            cached = self._scan_cache.get(path)

            if not path.exists():
                status = "Mancante"
                controls_text = "-"
                warnings_text = "1"
                total_warnings += 1
            elif cached is None:
                status = "In coda"
                controls_text = "..."
                warnings_text = "-"
            elif cached.error:
                status = "Errore"
                controls_text = "0"
                warnings_text = "1"
                total_warnings += 1
            else:
                status = "Pronto" if not cached.warnings else "Avvisi"
                controls_text = str(len(cached.rows))
                warnings_text = str(len(cached.warnings))
                total_controls += len(cached.rows)
                total_warnings += len(cached.warnings)

            size_kb = f"{path.stat().st_size // 1024} KB" if path.exists() else "-"
            self.doc_table.setItem(row_idx, _COL_STATUS, QTableWidgetItem(status))
            self.doc_table.setItem(row_idx, _COL_FILE, QTableWidgetItem(path.name))
            self.doc_table.setItem(row_idx, _COL_CONTROLS, QTableWidgetItem(controls_text))
            self.doc_table.setItem(row_idx, _COL_WARNINGS, QTableWidgetItem(warnings_text))
            self.doc_table.setItem(row_idx, _COL_PATH, QTableWidgetItem(str(path)))
            self.doc_table.setItem(row_idx, _COL_SIZE, QTableWidgetItem(size_kb))

        self.summary_lbl.setText(
            f"Documenti caricati: {len(self._file_paths)}\n"
            f"Controlli rilevati: {total_controls}\n"
            f"Avvisi: {total_warnings}"
        )
        self._apply_filter(self.filter_input.text())

    def _apply_filter(self, query: str) -> None:
        needle = query.strip().lower()
        for row in range(self.doc_table.rowCount()):
            if not needle:
                self.doc_table.setRowHidden(row, False)
                continue
            file_item = self.doc_table.item(row, _COL_FILE)
            status_item = self.doc_table.item(row, _COL_STATUS)
            text = f"{file_item.text() if file_item else ''} {status_item.text() if status_item else ''}".lower()
            self.doc_table.setRowHidden(row, needle not in text)

    def _update_selected_path_label(self) -> None:
        selected = self.doc_table.selectedItems()
        if not selected:
            self.selected_path_lbl.setText("Nessun documento selezionato.")
            return
        row = selected[0].row()
        path_item = self.doc_table.item(row, _COL_PATH)
        self.selected_path_lbl.setText(path_item.text() if path_item else "")

    def _open_selected_document(self) -> None:
        row = self.doc_table.currentRow()
        if row < 0:
            return
        path_item = self.doc_table.item(row, _COL_PATH)
        if path_item:
            path = Path(path_item.text())
            if path.exists():
                _open_path_in_os(path)

    def _show_table_context_menu(self, position) -> None:
        if self.doc_table.itemAt(position) is None:
            return
        menu = QMenu(self)
        open_act = menu.addAction("Apri documento Word")
        remove_act = menu.addAction("Rimuovi dalla lista")
        chosen = menu.exec(self.doc_table.viewport().mapToGlobal(position))
        if chosen == open_act:
            self._open_selected_document()
        elif chosen == remove_act:
            self._remove_selected_files()

    def _start_background_scan(self) -> None:
        if not self._file_paths:
            return
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        self.progress_lbl.setText("Scansione preliminare documenti in corso...")
        self._scan_worker = DocumentScanWorker(
            list(self._file_paths),
            use_activex=self.activex_chk.isChecked(),
            parent=self,
        )
        self._scan_worker.file_scanned.connect(self._on_file_scanned)
        self._scan_worker.finished_scan.connect(self._on_scan_finished)
        self._scan_worker.start()

    def _on_file_scanned(self, result: DocxExtractionResult) -> None:
        self._scan_cache[result.file_path] = result
        self._refresh_table()

    def _on_scan_finished(self, summary: PreflightSummary) -> None:
        self.progress_lbl.setText(
            f"Pronto: {len(summary.valid_files)} documenti validi, {summary.unique_controls} controlli univoci."
        )

    def _start_report_generation(self) -> None:
        if not self._file_paths:
            QMessageBox.warning(self, APP_NAME, "Aggiungi almeno un documento Word (.docx) prima di procedere.")
            return

        default_dir = str(self._file_paths[0].parent)
        default_name = str(Path(default_dir) / "Report_Collaudo.xlsx")
        save_path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Salva Report Excel",
            default_name,
            "Cartella di lavoro Excel (*.xlsx)",
        )
        if not save_path_str:
            return

        output_path = Path(save_path_str)
        if output_path.suffix.lower() != ".xlsx":
            output_path = output_path.with_suffix(".xlsx")

        if output_path.exists():
            reply = QMessageBox.question(
                self,
                "Conferma sovrascrittura",
                f"Il file '{output_path.name}' esiste gia'. Vuoi sovrascriverlo?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self.generate_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_lbl.setText("Generazione report in corso...")

        self._report_worker = ReportGenerationWorker(
            file_paths=list(self._file_paths),
            output_path=output_path,
            use_activex=self.activex_chk.isChecked(),
            parent=self,
        )
        self._report_worker.progress_changed.connect(self._on_report_progress)
        self._report_worker.finished_report.connect(self._on_report_finished)
        self._report_worker.failed_report.connect(self._on_report_failed)
        self._report_worker.start()

    def _on_report_progress(self, percent: int, message: str) -> None:
        self.progress_bar.setValue(percent)
        self.progress_lbl.setText(message)

    def _on_report_finished(self, result: ReportResult) -> None:
        self._last_report = result
        self.generate_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        self.progress_lbl.setText(f"Report completato: {result.output_path.name}")
        self.statusBar().showMessage(f"Report salvato in {result.output_path}")

        if self.auto_open_chk.isChecked():
            _open_path_in_os(result.output_path)

        dialog = ReportDoneDialog(result, parent=self)
        dialog.exec()

    def _on_report_failed(self, error_msg: str) -> None:
        self.generate_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_lbl.setText("Errore durante la generazione del report.")
        QMessageBox.critical(self, "Errore generazione report", error_msg)

    def _load_project_dialog(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Apri progetto SmartCollaudo",
            str(Path.cwd()),
            "Progetti SmartCollaudo (*.smartcollaudo);;Tutti i file (*.*)",
        )
        if not file_str:
            return
        try:
            data = json.loads(Path(file_str).read_text(encoding="utf-8"))
            raw_paths = data.get("file_paths", [])
            base_dir = Path(file_str).parent
            resolved = [
                (Path(p) if Path(p).is_absolute() else (base_dir / p).resolve())
                for p in raw_paths
            ]
            self.auto_open_chk.setChecked(bool(data.get("auto_open_report", False)))
            self._file_paths = resolved
            self._scan_cache.clear()
            self._refresh_table()
            self._start_background_scan()
        except Exception as exc:
            QMessageBox.warning(self, "Errore progetto", f"Impossibile caricare il progetto: {exc}")

    def _save_project_dialog(self) -> None:
        file_str, _ = QFileDialog.getSaveFileName(
            self,
            "Salva progetto SmartCollaudo",
            str(Path.cwd() / "progetto.smartcollaudo"),
            "Progetti SmartCollaudo (*.smartcollaudo)",
        )
        if not file_str:
            return
        payload = {
            "file_paths": [str(p) for p in self._file_paths],
            "auto_open_report": self.auto_open_chk.isChecked(),
            "show_preflight_message": True,
            "created_with_version": APP_VERSION,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "schema": "smartcollaudo.project.v1",
        }
        try:
            Path(file_str).write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.statusBar().showMessage(f"Progetto salvato in {file_str}")
        except OSError as exc:
            QMessageBox.warning(self, "Errore salvataggio", f"Impossibile salvare il progetto: {exc}")

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            f"Informazioni su {APP_NAME}",
            (
                f"<h3>{APP_NAME}</h3>"
                f"<p>Versione: <b>{APP_VERSION}</b></p>"
                f"<p>Autore: {APP_AUTHOR}</p>"
                "<p>Analisi e confronto di schede di collaudo Word (.docx) con report Excel.</p>"
            ),
        )

    def _show_guide(self) -> None:
        QMessageBox.information(
            self,
            f"Guida — {APP_NAME}",
            (
                "1. Clicca 'Aggiungi' per caricare una o piu' schede di collaudo .docx.\n"
                "2. Usa il filtro per cercare rapidamente i documenti o fai doppio clic per aprirli in Word.\n"
                "3. Clicca 'Genera Report Excel' nella scheda Operazioni per creare i fogli "
                "Analisi, Diagnostica e Ambigui.\n"
                "4. Da 'File' puoi salvare o riaprire una configurazione .smartcollaudo."
            ),
        )

    def _start_update_check(self, is_manual: bool) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self._update_worker = UpdateCheckWorker(
            current_version=APP_VERSION,
            is_manual=is_manual,
            github_repository=DEFAULT_GITHUB_REPOSITORY,
            parent=self,
        )
        self._update_worker.finished_check.connect(self._on_update_check_finished)
        self._update_worker.start()

    def _on_update_check_finished(self, result: UpdateCheckResult, is_manual: bool) -> None:
        if not result.configured:
            if is_manual:
                QMessageBox.information(self, "Controlla Aggiornamenti", result.message)
            return

        if result.error:
            logger.warning("Verifica aggiornamenti fallita: %s", result.error)
            if is_manual:
                QMessageBox.warning(self, "Controlla Aggiornamenti", result.message)
            return

        if not result.update_available:
            if is_manual:
                QMessageBox.information(self, "Controlla Aggiornamenti", result.message)
            return

        notes = f"\n\nNovita':\n{result.release_notes[:500]}" if result.release_notes else ""
        answer = QMessageBox.question(
            self,
            "Aggiornamento disponibile",
            f"{result.message}{notes}\n\nVuoi scaricare l'aggiornamento?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        if result.download_url.endswith((".exe", ".msi", ".zip")):
            self.progress_lbl.setText("Download aggiornamento in corso...")
            self._download_worker = UpdateDownloadWorker(result.download_url, parent=self)
            self._download_worker.progress_changed.connect(self.progress_bar.setValue)
            self._download_worker.finished_download.connect(self._on_update_downloaded)
            self._download_worker.start()
        elif result.html_url:
            QDesktopServices.openUrl(QUrl(result.html_url))

    def _on_update_downloaded(self, result: DownloadResult) -> None:
        if not result.success or result.file_path is None:
            QMessageBox.warning(self, "Download aggiornamento", result.message)
            return

        reply = QMessageBox.information(
            self,
            "Aggiornamento scaricato",
            f"File salvato in:\n{result.file_path}\n\nVuoi aprire la cartella di download?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            _open_path_in_os(result.file_path.parent)
