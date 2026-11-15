import io
import json
import urllib.request
from pathlib import Path

import pytest

from app.cli import build_timetable
from app.clients import gtfs_source
from app.clients.gtfs_source import GtfsDownloadError, download_gtfs, resolve_gtfs_url
from tests.conftest import STOP_TIMES, write_gtfs_zip


def fake_open(payloads: dict[str, bytes]):
    def opener(url: str) -> io.BytesIO:
        return io.BytesIO(payloads[url])

    return opener


def package_json(*urls: str) -> bytes:
    return json.dumps({"result": {"resources": [{"url": u} for u in urls]}}).encode()


def test_resolve_gtfs_url_picks_the_gtfs_resource(monkeypatch: pytest.MonkeyPatch) -> None:
    payloads = {"https://ckan/pkg": package_json("https://x/stops.json", "https://x/GTFSGoogle.zip")}
    monkeypatch.setattr(gtfs_source, "_open", fake_open(payloads))

    assert resolve_gtfs_url("https://ckan/pkg") == "https://x/GTFSGoogle.zip"


def test_resolve_gtfs_url_fails_without_gtfs_resource(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        gtfs_source, "_open", fake_open({"https://ckan/pkg": package_json("https://x/a.json")})
    )

    with pytest.raises(GtfsDownloadError):
        resolve_gtfs_url("https://ckan/pkg")


def test_download_gtfs_writes_file_and_returns_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(gtfs_source, "_open", fake_open({"https://x/g.zip": b"ZIPDATA"}))
    target = tmp_path / "nested" / "gtfs.zip"

    used = download_gtfs(target, url="https://x/g.zip")

    assert used == "https://x/g.zip"
    assert target.read_bytes() == b"ZIPDATA"


def test_download_gtfs_resolves_url_when_not_given(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    payloads = {
        gtfs_source.CKAN_PACKAGE_URL: package_json("https://x/gtfsgoogle.zip"),
        "https://x/gtfsgoogle.zip": b"DATA",
    }
    monkeypatch.setattr(gtfs_source, "_open", fake_open(payloads))

    assert download_gtfs(tmp_path / "g.zip") == "https://x/gtfsgoogle.zip"


def test_cli_builds_database_from_local_zip(
    gtfs_zip: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "t.sqlite"

    code = build_timetable.main(["--zip", str(gtfs_zip), "--db", str(db)])

    out = capsys.readouterr().out
    assert code == 0
    assert db.exists()
    assert "4 przystanków" in out
    assert "pominięto 1 wpisów" in out


def test_cli_downloads_when_zip_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    zip_path = tmp_path / "gtfs.zip"

    def fake_download(destination: Path) -> str:
        write_gtfs_zip(destination)
        return "https://x/gtfsgoogle.zip"

    monkeypatch.setattr(build_timetable, "download_gtfs", fake_download)

    code = build_timetable.main(["--zip", str(zip_path), "--db", str(tmp_path / "t.sqlite")])

    assert code == 0
    assert "Pobieranie" in capsys.readouterr().out


def test_cli_reports_import_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = write_gtfs_zip(tmp_path / "bad.zip", stops__txt=None)

    code = build_timetable.main(["--zip", str(bad), "--db", str(tmp_path / "t.sqlite")])

    assert code == 1
    assert "stops.txt" in capsys.readouterr().err


def test_open_sends_user_agent_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        seen["agent"] = request.get_header("User-agent")
        seen["timeout"] = timeout
        return io.BytesIO(b"x")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert gtfs_source._open("https://x/y").read() == b"x"
    assert seen == {"agent": gtfs_source.USER_AGENT, "timeout": gtfs_source.TIMEOUT_S}


def test_cli_stays_quiet_when_nothing_was_skipped(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean = write_gtfs_zip(
        tmp_path / "clean.zip",
        stop_times__txt="\n".join(line for line in STOP_TIMES.splitlines() if "nieznany-kurs" not in line),
    )

    code = build_timetable.main(["--zip", str(clean), "--db", str(tmp_path / "t.sqlite")])

    assert code == 0
    assert "pominięto" not in capsys.readouterr().out


def test_resolve_rejects_unexpected_ckan_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gtfs_source, "_open", fake_open({"https://ckan/pkg": b"<html>not json</html>"}))
    with pytest.raises(GtfsDownloadError, match="Nieoczekiwana"):
        resolve_gtfs_url("https://ckan/pkg")

    monkeypatch.setattr(gtfs_source, "_open", fake_open({"https://ckan/pkg": b'{"result": {}}'}))
    with pytest.raises(GtfsDownloadError, match="Nieoczekiwana"):
        resolve_gtfs_url("https://ckan/pkg")


class BrokenResponse(io.BytesIO):
    def read(self, size: int | None = -1) -> bytes:
        raise OSError("połączenie zerwane")


def test_failed_download_leaves_no_partial_or_final_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(gtfs_source, "_open", lambda url: BrokenResponse(b"x"))
    target = tmp_path / "gtfs.zip"

    with pytest.raises(OSError, match="zerwane"):
        download_gtfs(target, url="https://x/g.zip")

    assert not target.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_cli_reports_download_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing_download(destination: Path) -> str:
        raise GtfsDownloadError("brak zasobu")

    monkeypatch.setattr(build_timetable, "download_gtfs", failing_download)

    code = build_timetable.main(["--zip", str(tmp_path / "g.zip"), "--db", str(tmp_path / "t.sqlite")])

    assert code == 1
    assert "brak zasobu" in capsys.readouterr().err


def test_cli_reports_a_file_that_is_not_a_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    broken = tmp_path / "g.zip"
    broken.write_text("nie zip")

    code = build_timetable.main(["--zip", str(broken), "--db", str(tmp_path / "t.sqlite")])

    assert code == 1
    assert "ZIP" in capsys.readouterr().err
