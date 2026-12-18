"""Testy FetchCache: TTL, przerwa po błędzie, stare dane, jedno pobranie naraz."""
import threading
import time

import pytest

from fetchcache import FetchCache


@pytest.fixture
def zegar(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(time, "time", lambda: t[0])
    return t


def _zrodlo(*odpowiedzi):
    """Źródło zwracające kolejne wartości; wyjątek z listy jest rzucany."""
    wywolania = []
    kolejka = list(odpowiedzi)

    def fetch():
        wywolania.append(1)
        w = kolejka.pop(0)
        if isinstance(w, Exception):
            raise w
        return w
    fetch.wywolania = wywolania
    return fetch


def test_swieze_dane_nie_wywoluja_pobrania(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    f = _zrodlo("a", "b")
    assert c.get(f) == "a"
    zegar[0] += 59
    assert c.get(f) == "a"
    assert len(f.wywolania) == 1
    zegar[0] += 1
    assert c.get(f) == "b"


def test_przerwa_po_bledzie_i_stare_dane(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    f = _zrodlo("a", RuntimeError("x"), "b")
    c.get(f)
    zegar[0] += 60
    assert c.get(f) == "a"                      # błąd: stare dane
    assert c.last_error == "x"
    zegar[0] += 9
    assert c.get(f) == "a" and len(f.wywolania) == 2   # przerwa
    zegar[0] += 1
    assert c.get(f) == "b"
    assert c.last_error is None


def test_blad_bez_danych_zwraca_none(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    assert c.get(_zrodlo(RuntimeError("x"))) is None
    assert c.last_success_ts is None


def test_last_success_ts_nie_przesuwa_sie_przy_bledzie(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    assert c.last_success_ts is None
    c.get(_zrodlo("a"))
    assert c.last_success_ts == 1000.0
    zegar[0] += 100
    c.get(_zrodlo(RuntimeError("x")))
    assert c.last_success_ts == 1000.0


def test_seed_zachowuje_pierwotny_czas_i_ttl(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    c.seed("z pliku", 970.0)
    f = _zrodlo("nowe")
    assert c.get(f) == "z pliku" and not f.wywolania
    assert c.last_success_ts == 970.0
    zegar[0] += 30
    assert c.get(f) == "nowe"


def test_reset_czysci_dane_i_przerwe(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    c.get(_zrodlo(RuntimeError("x")))
    c.reset()
    assert c.last_error is None
    assert c.get(_zrodlo("a")) == "a"           # bez czekania na koniec przerwy
    c.reset()
    assert c.value is None and c.last_success_ts is None


def test_on_error_zastepuje_domyslny_log(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    bledy = []
    c.get(_zrodlo(RuntimeError("x")), on_error=bledy.append)
    assert [str(e) for e in bledy] == ["x"]


def test_brak_rownoleglego_pobrania(zegar):
    c = FetchCache(ttl=60, retry_after_fail=10)
    start, puszczaj = threading.Event(), threading.Event()
    wywolania = []

    def wolne():
        wywolania.append(1)
        start.set()
        puszczaj.wait(5)
        return "dane"

    w = threading.Thread(target=c.get, args=(wolne,))
    w.start()
    assert start.wait(5)
    assert c.get(wolne) is None                 # drugi nie czeka i nie pobiera
    assert len(wywolania) == 1
    puszczaj.set()
    w.join(5)
    assert c.value == "dane"
