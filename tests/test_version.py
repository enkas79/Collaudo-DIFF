from pathlib import Path

from smartcollaudo.version import APP_VERSION, read_app_version


def test_app_version_comes_from_root_version_file():
    expected = Path("version.txt").read_text(encoding="utf-8").strip()

    assert read_app_version() == expected
    assert expected == APP_VERSION
