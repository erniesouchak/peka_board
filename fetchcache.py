"""
fetchcache.py – wspólny wzorzec „dane świeże przez TTL, po błędzie przerwa,
przy awarii stare dane, jedno pobranie naraz”.

Użycie:
    cache = FetchCache(ttl=60, retry_after_fail=60)
    dane = cache.get(lambda: pobierz())     # pobierz() zwraca dane albo rzuca wyjątek

Czas pochodzi z time.time() wywoływanego przy każdym użyciu, więc testy mogą
go podmienić (monkeypatch na time.time) zamiast czekać.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)


class FetchCache:
    def __init__(self, ttl: float, retry_after_fail: float):
        self.ttl = ttl
        self.retry_after_fail = retry_after_fail
        self._value: Any = None
        self._success_ts: Optional[float] = None   # kiedy dane faktycznie pobrano
        self._fail_ts: Optional[float] = None      # ostatnia nieudana próba (do przerwy)
        self._last_error: Optional[str] = None
        self._lock = threading.Lock()

    # ── Stan ──────────────────────────────────────────────────────────────────

    @property
    def value(self) -> Any:
        """Ostatnie dobre dane (None, gdy nigdy nie pobrano ani nie wczytano)."""
        return self._value

    @property
    def last_success_ts(self) -> Optional[float]:
        """Czas (Unix, s) ostatniego udanego pobrania; None gdy nigdy."""
        return self._success_ts

    @property
    def last_error(self) -> Optional[str]:
        """Tekst ostatniego błędu; None po udanym pobraniu."""
        return self._last_error

    def is_fresh(self) -> bool:
        return (self._success_ts is not None
                and time.time() - self._success_ts < self.ttl)

    def _in_backoff(self) -> bool:
        return (self._fail_ts is not None
                and time.time() - self._fail_ts < self.retry_after_fail)

    def seed(self, value: Any, ts: float) -> None:
        """Wstaw dane wczytane z pliku; ts to czas ich pierwotnego pobrania."""
        self._value = value
        self._success_ts = ts

    def reset(self) -> None:
        """Zapomnij dane i przerwę po błędzie (np. po zmianie konfiguracji)."""
        with self._lock:
            self._value = None
            self._success_ts = None
            self._fail_ts = None
            self._last_error = None

    # ── Pobieranie ────────────────────────────────────────────────────────────

    def get(self, fetch: Callable[[], Any],
            on_error: Optional[Callable[[Exception], None]] = None) -> Any:
        """Zwróć dane, w razie potrzeby odświeżając je przez fetch().

        Nie pobiera, gdy dane są świeże albo trwa przerwa po błędzie. Gdy inny
        wątek już pobiera, nie czeka — zwraca aktualne dane. Przy wyjątku z
        fetch() zostają poprzednie dane, a błąd trafia do last_error i on_error
        (domyślnie ostrzeżenie w logu).
        """
        if self.is_fresh() or self._in_backoff():
            return self._value
        if not self._lock.acquire(blocking=False):
            return self._value
        try:
            if self.is_fresh() or self._in_backoff():
                return self._value
            try:
                value = fetch()
            except Exception as e:
                self._fail_ts = time.time()
                self._last_error = str(e)
                (on_error or self._log_error)(e)
            else:
                self._value = value
                self._success_ts = time.time()
                self._fail_ts = None
                self._last_error = None
            return self._value
        finally:
            self._lock.release()

    @staticmethod
    def _log_error(e: Exception) -> None:
        log.warning("Błąd pobierania danych: %s", e)
