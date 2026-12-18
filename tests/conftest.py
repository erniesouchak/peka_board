"""Wspólna konfiguracja testów PEKA Board.

Moduły aplikacji czytają i zapisują pliki względem bieżącego katalogu
(board_config.json, *_cache.json, gtfs_static.db), więc każdy test dostaje
własny pusty katalog roboczy. Sieć jest domyślnie zablokowana — test, który
potrzebuje odpowiedzi HTTP, podstawia ją sam (monkeypatch / unittest.mock).
"""
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _izolowany_katalog(tmp_path, monkeypatch):
    """Każdy test działa w pustym katalogu tymczasowym."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def _bez_sieci(monkeypatch):
    """Przypadkowe żądanie HTTP w teście kończy się błędem zamiast wyjściem do sieci."""
    def _blokada(self, method, url, *args, **kwargs):
        raise RuntimeError(f"Sieć w testach jest zablokowana: {method} {url}")
    monkeypatch.setattr(requests.sessions.Session, "request", _blokada)


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES
