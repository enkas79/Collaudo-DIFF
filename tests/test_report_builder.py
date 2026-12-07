from pathlib import Path

import openpyxl
from docx import Document

from smartcollaudo.core.report_builder import generate_report


def _build_doc(path: Path, nr: str, measured: str, instrument: str = "Comparatore") -> None:
    doc = Document()
    table = doc.add_table(rows=4, cols=5)
    for cell in table.rows[0].cells:
        cell.text = "SEZIONE TEST"
    headers = ["Nr", "CONTROLLO", "STRUMENTO", "RICHIESTA", "MISURATA"]
    for i, h in enumerate(headers):
        table.rows[1].cells[i].text = h

    vals1 = [nr, "Controllo gioco meccanico", instrument, "0.05 mm", measured]
    for i, v in enumerate(vals1):
        table.rows[2].cells[i].text = v

    # Seconda riga con stessa descrizione ma strumento diverso per verificare foglio Ambigui
    vals2 = ["4.2", "Controllo gioco meccanico", "Visivo", "X = eseguito", "x"]
    for i, v in enumerate(vals2):
        table.rows[3].cells[i].text = v

    doc.save(str(path))


def test_generate_report_creates_all_sheets_and_nr_annotations(tmp_path: Path):
    doc1 = tmp_path / "Macchina_A.docx"
    doc2 = tmp_path / "Macchina_B.docx"
    _build_doc(doc1, nr="3.1", measured="0.02")
    _build_doc(doc2, nr="4.1", measured="0.04")

    output = tmp_path / "Report_Test.xlsx"
    result = generate_report([doc1, doc2], output)

    assert output.exists()
    assert result.total_controls == 2

    wb = openpyxl.load_workbook(output)
    assert wb.sheetnames == ["Analisi", "Diagnostica", "Ambigui"]

    analisi_headers = [cell.value for cell in wb["Analisi"][1]]
    assert analisi_headers == ["Nr", "Descrizione", "Richiesta", "Macchina_A.docx", "Macchina_B.docx", "MEDIA"]
    assert wb["Analisi"]["A2"].value == "3.1 | 4.1"
    assert wb["Analisi"]["D2"].value == "0.02 {3.1}"
    assert wb["Analisi"]["E2"].value == "0.04 {4.1}"
    assert abs(float(wb["Analisi"]["F2"].value) - 0.03) < 1e-6

    assert wb["Diagnostica"].max_row >= 2
    assert wb["Ambigui"].max_row >= 3
