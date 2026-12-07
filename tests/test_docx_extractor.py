from pathlib import Path

from docx import Document

from smartcollaudo.core.docx_extractor import extract_docx_controls


def _create_sample_docx(path: Path, measured_value: str = "0.04") -> None:
    doc = Document()
    table = doc.add_table(rows=4, cols=6)

    # Riga sezione unita
    for cell in table.rows[0].cells:
        cell.text = "CONTROLLI TRAVE"

    headers = ["Nr", "CONTROLLO", "STRUMENTO", "RICHIESTA", "MISURATA", "OPERATORE"]
    for idx, text in enumerate(headers):
        table.rows[1].cells[idx].text = text

    # Riga valida senza Nr esplicito (numerazione logica automatica da 3.1)
    row_ok = ["", "Messa in bolla della trave", "Bolla centesimale", "0.05 mm", measured_value, "MR"]
    for idx, text in enumerate(row_ok):
        table.rows[2].cells[idx].text = text

    # Riga con descrizione solo numerica da escludere
    row_numeric = ["", "5.1", "Visivo", "X", "x", "MR"]
    for idx, text in enumerate(row_numeric):
        table.rows[3].cells[idx].text = text

    doc.save(str(path))


def test_extract_docx_controls_parses_rows_and_excludes_numeric_descriptions(tmp_path: Path):
    sample = tmp_path / "scheda.docx"
    _create_sample_docx(sample, measured_value="0.03")

    result = extract_docx_controls(sample)

    assert result.error is None
    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.section == "CONTROLLI TRAVE"
    assert row.nr == "3.1"
    assert row.description == "Messa in bolla della trave"
    assert row.measured == "0.03"
    assert row.control_key.startswith("SEM::controlli trave||")


def test_extract_docx_controls_handles_missing_file(tmp_path: Path):
    result = extract_docx_controls(tmp_path / "inesistente.docx")

    assert result.error is not None
    assert "non trovato" in result.error.lower()
