"""Pobieranie paczki GTFS z otwartych danych ZTM Gdańsk."""

import json
import shutil
import urllib.request
from pathlib import Path
from typing import IO

CKAN_PACKAGE_URL = "https://ckan.multimediagdansk.pl/api/3/action/package_show?id=tristar"
GTFS_FILE_NAME = "gtfsgoogle.zip"
USER_AGENT = "trasa-gdansk/0.1 (build_timetable)"
TIMEOUT_S = 120


class GtfsDownloadError(Exception):
    """Nie udało się ustalić adresu lub pobrać paczki GTFS."""


def _open(url: str) -> IO[bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    response: IO[bytes] = urllib.request.urlopen(request, timeout=TIMEOUT_S)
    return response


def resolve_gtfs_url(package_url: str = CKAN_PACKAGE_URL) -> str:
    """Adres aktualnej paczki GTFS z opisu zbioru danych (CKAN)."""
    try:
        with _open(package_url) as response:
            resources = json.load(response)["result"]["resources"]
    except (ValueError, KeyError, TypeError) as error:
        raise GtfsDownloadError("Nieoczekiwana odpowiedź portu danych ZTM") from error
    for resource in resources:
        url = str(resource.get("url", ""))
        if url.lower().endswith(GTFS_FILE_NAME):
            return url
    raise GtfsDownloadError(f"W zbiorze danych nie ma zasobu {GTFS_FILE_NAME}")


def download_gtfs(destination: Path, url: str | None = None) -> str:
    """Zapisuje paczkę GTFS w `destination` (atomowo) i zwraca użyty adres."""
    url = url or resolve_gtfs_url()
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".tmp")
    try:
        with _open(url) as response, partial.open("wb") as target:
            shutil.copyfileobj(response, target)
        partial.replace(destination)
    finally:
        partial.unlink(missing_ok=True)
    return url
