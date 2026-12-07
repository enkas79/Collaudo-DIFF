from pathlib import Path

from smartcollaudo.config import resolve_log_file


def test_resolve_log_file_uses_portable_data_dir_when_marker_exists(tmp_path: Path, monkeypatch):
    (tmp_path / "portable.txt").write_text("portable", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    log_path = resolve_log_file()

    assert log_path == tmp_path / "data" / "SmartCollaudo.log"
    assert (tmp_path / "data").is_dir()
