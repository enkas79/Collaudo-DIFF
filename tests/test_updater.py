import io
import json

from smartcollaudo.core.updater import check_for_updates, is_newer_version


def test_update_check_reports_unconfigured_endpoint():
    result = check_for_updates(current_version="1.0.1", update_url="")

    assert result.configured is False
    assert result.update_available is False
    assert "non configurato" in result.message


def test_is_newer_version_semantic_comparison():
    assert is_newer_version("v1.2.0", "1.1.0") is True
    assert is_newer_version("1.1.0", "1.1.0") is False
    assert is_newer_version("1.0.9", "1.1.0") is False


def test_check_for_updates_detects_new_github_release(monkeypatch):
    payload = {
        "tag_name": "v1.3.0",
        "body": "Miglioramenti vari",
        "html_url": "https://github.com/enkas79/Collaudo-DIFF/releases/tag/v1.3.0",
        "assets": [
            {
                "name": "SmartCollaudo_PRO_Setup.exe",
                "browser_download_url": "https://example.com/SmartCollaudo_PRO_Setup.exe",
            }
        ],
    }

    class _FakeResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda req, timeout=8.0: _FakeResponse(json.dumps(payload).encode("utf-8")),
    )

    result = check_for_updates(current_version="1.2.0", github_repository="enkas79/Collaudo-DIFF")

    assert result.configured is True
    assert result.update_available is True
    assert result.latest_version == "1.3.0"
    assert result.download_url.endswith("SmartCollaudo_PRO_Setup.exe")
