"""
photos.py – menedżer źródeł zdjęć dla PEKA Board

Obsługuje dwa źródła:
  "local_folder" – losowe zdjęcie z lokalnego folderu (domyślne)
  "url_list"     – losowy URL z podanej listy

Konfiguracja w board_config.json:
{
  "photos": {
    "source": "local_folder",      // lub "url_list"
    "local_path": "/home/ernie/photos",
    "urls": ["https://..."]
  }
}

Stara wartość "synology" (źródło usunięte) jest traktowana jak "local_folder".

Lokalny folder jest przeszukiwany rekurencyjnie (podfoldery na dowolnej głębokości).
Pomijane są wpisy zaczynające się od "." / "@" / "#" (ukryte, @eaDir, #recycle z NAS-ów).
"""

from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote

log = logging.getLogger(__name__)

BOARD_CONFIG_PATH = Path("board_config.json")

# Rozszerzenia traktowane jako obrazy przy skanowaniu lokalnego folderu
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

# Lista plików jest trzymana w pamięci — przeglądanie dużej biblioteki na karcie SD
# przy każdej zmianie zdjęcia byłoby zbyt wolne.
PHOTO_LIST_TTL        = 600   # s — najwyżej co tyle przebudowujemy listę
PHOTO_LIST_RETRY_FAIL = 60    # s — ponowna próba po nieudanym / pustym skanie

# Wpisy zaczynające się od tych znaków są ukryte / systemowe (np. @eaDir, #recycle)
_HIDDEN_PREFIXES = (".", "@", "#")


def _teraz() -> float:
    return time.monotonic()


def is_hidden_name(name: str) -> bool:
    """Czy nazwa pliku/katalogu jest ukryta lub systemowa (. @ #)."""
    return name.startswith(_HIDDEN_PREFIXES)


class PhotoPathError(Exception):
    """Ścieżka zdjęcia odrzucona; status i komunikat gotowe do odpowiedzi HTTP."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class PhotoManager:
    """Fasada łącząca różne źródła zdjęć."""

    def __init__(self):
        self._source: str = "local_folder"
        self._local_path: Path | None = None
        self._url_list: list[str] = []
        self._configured = False
        # Lista zdjęć lokalnych (ścieżki względne, POSIX) i moment jej budowy
        self._files: list[str] = []
        self._built_at: float | None = None
        self._retry_after = PHOTO_LIST_TTL
        self._last_rel: str | None = None
        self._scan_lock = threading.Lock()

    # ── Konfiguracja ──────────────────────────────────────────────────────────

    def load_config(self):
        """Wczytaj konfigurację z board_config.json."""
        # Wyzeruj stan — load_config() jest wołane ponownie po każdym zapisie ustawień
        self._configured = False
        self._local_path = None
        self._url_list = []
        # Nowa konfiguracja → lista zostanie zbudowana od nowa przy najbliższym żądaniu
        with self._scan_lock:
            self._files = []
            self._built_at = None
            self._last_rel = None
        if not BOARD_CONFIG_PATH.exists():
            log.info("Brak board_config.json — moduł zdjęć wyłączony")
            return
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            photos_cfg = cfg.get("photos", {})
            stored = photos_cfg.get("source", "local_folder")
            if stored == "synology":
                log.warning("Zdjęcia: Synology Photos nie jest już obsługiwane — używam lokalnego folderu")
            # Każda wartość inna niż "url_list" (też stara "synology") → lokalny folder
            self._source = "url_list" if stored == "url_list" else "local_folder"

            if self._source == "local_folder":
                path_str = photos_cfg.get("local_path", "")
                if path_str:
                    self._local_path = Path(path_str)
                    self._configured = self._local_path.is_dir()
                    if not self._configured:
                        log.warning("Zdjęcia: folder lokalny nie istnieje: %s", path_str)
                    else:
                        log.info("Zdjęcia: lokalny folder %s", self._local_path)
                else:
                    log.warning("Zdjęcia: brak local_path w konfiguracji")

            else:  # "url_list"
                self._url_list = photos_cfg.get("urls", [])
                self._configured = bool(self._url_list)
                if self._configured:
                    log.info("Zdjęcia: lista URL (%d pozycji)", len(self._url_list))
                else:
                    log.warning("Zdjęcia: pusta lista URL")

        except Exception as e:
            log.warning("Błąd odczytu konfiguracji zdjęć: %s", e)

    # ── Publiczne API ─────────────────────────────────────────────────────────

    def get_random_photo(self) -> Optional[dict]:
        """
        Zwróć słownik opisujący losowe zdjęcie.
        Zawsze zawiera klucz 'proxy_url' — URL do pobrania obrazu przez klienta.
        """
        if not self._configured:
            return None

        if self._source == "local_folder":
            return self._get_local_photo()
        elif self._source == "url_list":
            return self._get_url_photo()
        return None

    # ── Źródła ───────────────────────────────────────────────────────────────

    def _get_local_photo(self) -> Optional[dict]:
        """Zwróć losowe zdjęcie z lokalnego folderu (łącznie z podfolderami)."""
        if not self._local_path:
            return None
        files = self._local_files()
        if not files:
            return None
        # Bez natychmiastowego powtórzenia tego samego zdjęcia
        candidates = [f for f in files if f != self._last_rel] if len(files) > 1 else files
        chosen = random.choice(candidates)
        self._last_rel = chosen
        return {
            "proxy_url": "/api/photo/local/" + "/".join(quote(seg, safe="") for seg in chosen.split("/")),
            "source":    "local",
        }

    def _local_files(self) -> list[str]:
        """Lista zdjęć z cache; przebudowa najwyżej raz na PHOTO_LIST_TTL, bez równoległych skanów."""
        if self._list_fresh():
            return self._files
        with self._scan_lock:
            # Inny wątek mógł już przebudować listę, gdy czekaliśmy na blokadę
            if self._list_fresh():
                return self._files
            root = self._local_path
            try:
                found = self._scan_local(root)
                error = None
            except OSError as e:
                found, error = [], e
            if found:
                self._files = found
                self._retry_after = PHOTO_LIST_TTL
            elif self._files:
                log.warning("Zdjęcia: nie udało się odczytać %s (%s) — używam poprzedniej listy (%d plików)",
                            root, error or "brak obrazów", len(self._files))
                self._retry_after = PHOTO_LIST_RETRY_FAIL
            else:
                log.warning("Zdjęcia: brak plików obrazów w %s%s", root, f" ({error})" if error else "")
                self._retry_after = PHOTO_LIST_RETRY_FAIL
            self._built_at = _teraz()
            return self._files

    def _list_fresh(self) -> bool:
        return (self._built_at is not None
                and _teraz() - self._built_at < self._retry_after)

    def _scan_local(self, root: Path) -> list[str]:
        """Przejdź folder rekurencyjnie; zwróć ścieżki względne (POSIX).

        Pomija wpisy ukryte/systemowe i symlinki wychodzące poza folder; każdy
        katalog (po rozwiązaniu symlinków) odwiedza najwyżej raz — brak pętli.
        Błąd odczytu samego folderu głównego jest propagowany jako OSError.
        """
        root_real = Path(os.path.realpath(root))
        found: list[str] = []
        visited = {root_real}
        stack: list[tuple[Path, str]] = [(root, "")]
        while stack:
            directory, prefix = stack.pop()
            try:
                with os.scandir(directory) as it:
                    entries = list(it)
            except OSError as e:
                if not prefix:
                    raise
                log.debug("Zdjęcia: pomijam nieczytelny katalog %s: %s", directory, e)
                continue
            for entry in entries:
                name = entry.name
                if is_hidden_name(name):
                    continue
                try:
                    real = Path(os.path.realpath(entry.path))
                    if real != root_real and root_real not in real.parents:
                        continue  # symlink prowadzący poza folder
                    if entry.is_dir():
                        if real in visited:
                            continue
                        visited.add(real)
                        stack.append((Path(entry.path), prefix + name + "/"))
                    elif entry.is_file() and Path(name).suffix.lower() in IMAGE_EXTS:
                        found.append(prefix + name)
                except OSError:
                    continue
        return found

    def resolve_local(self, rel: str) -> Path:
        """Zamień ścieżkę względną z URL-a na plik wewnątrz folderu zdjęć.

        Rzuca PhotoPathError (400 dla nieprawidłowej ścieżki, 404 dla pliku
        poza folderem / nieistniejącego — bez ujawniania, co jest poza folderem).
        """
        if self._local_path is None:
            raise PhotoPathError(503, "Lokalny folder nie skonfigurowany")
        bad = PhotoPathError(400, "Nieprawidłowa nazwa pliku")
        if not rel or "\\" in rel or "\x00" in rel:
            raise bad
        segments = rel.split("/")
        for seg in segments:
            if seg in ("", ".", "..") or is_hidden_name(seg):
                raise bad
        if Path(segments[-1]).suffix.lower() not in IMAGE_EXTS:
            raise PhotoPathError(400, "Nieobsługiwany typ pliku")
        notfound = PhotoPathError(404, "Nie znaleziono pliku")
        try:
            root = Path(os.path.realpath(self._local_path))
            target = Path(os.path.realpath(self._local_path.joinpath(*segments)))
            if root not in target.parents or not target.is_file():
                raise notfound
        except (OSError, ValueError):
            raise notfound
        # Segmenty pośrednie rozwiązanego pliku też nie mogą być ukryte (symlink do @eaDir)
        if any(is_hidden_name(p) for p in target.relative_to(root).parts):
            raise notfound
        return target

    def _get_url_photo(self) -> Optional[dict]:
        """Zwróć losowy URL z listy."""
        if not self._url_list:
            return None
        url = random.choice(self._url_list)
        return {
            "proxy_url": url,
            "source":    "url",
        }

    # ── Właściwości ───────────────────────────────────────────────────────────

    @property
    def is_configured(self) -> bool:
        return self._configured

    @property
    def source(self) -> str:
        return self._source

    @property
    def local_path(self) -> Optional[Path]:
        return self._local_path
