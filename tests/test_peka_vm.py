"""Testy PekaVM: ważność danych per bolard, odstęp po błędzie, stare dane, status."""
import time

import pytest

import peka_vm
from peka_vm import PekaVM


class Zegar:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def zegar(monkeypatch):
    z = Zegar()
    monkeypatch.setattr(time, "time", z)
    return z


class Odp:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


class Siec:
    def __init__(self, monkeypatch):
        self.wywolania = []     # symbole
        self.blad = None
        self.linia = "610"
        monkeypatch.setattr(peka_vm.requests, "post", self)

    def __call__(self, url, data=None, headers=None, timeout=None):
        import json
        self.wywolania.append(json.loads(data["p0"])["symbol"])
        if self.blad:
            raise self.blad
        return Odp({"success": {"times": [
            {"realTime": True, "line": self.linia, "minutes": 3, "vehicle": 6057},
            {"realTime": False, "line": "99", "minutes": 4},
        ]}})


@pytest.fixture
def siec(monkeypatch):
    return Siec(monkeypatch)


def test_swieze_dane_uzywane_w_ramach_ttl(zegar, siec):
    vm = PekaVM()
    t = vm.get_times("A")
    assert [x["vehicle_id"] for x in t] == ["6057"]
    zegar.t += peka_vm.CACHE_TTL - 1
    assert vm.get_times("A") == t
    assert siec.wywolania == ["A"]
    zegar.t += 1
    vm.get_times("A")
    assert siec.wywolania == ["A", "A"]


def test_bolardy_sa_niezalezne(zegar, siec):
    vm = PekaVM()
    vm.get_times("A")
    vm.get_times("B")
    assert siec.wywolania == ["A", "B"]


def test_odstep_po_bledzie_per_bolard(zegar, siec):
    vm = PekaVM()
    siec.blad = RuntimeError("awaria")
    assert vm.get_times("A") == []
    assert vm.error == "awaria"
    zegar.t += peka_vm.RETRY_AFTER_FAIL - 1
    vm.get_times("A")
    assert siec.wywolania == ["A"]           # przerwa
    siec.blad = None
    vm.get_times("B")                        # inny bolard nie jest blokowany
    assert siec.wywolania == ["A", "B"]
    zegar.t += 1
    assert len(vm.get_times("A")) == 1       # ponowna próba i sukces
    assert vm.error is None


def test_stare_dane_po_bledzie_do_stale_max(zegar, siec):
    vm = PekaVM()
    stare = vm.get_times("A")
    zegar.t += peka_vm.CACHE_TTL
    siec.blad = RuntimeError("awaria")
    assert vm.get_times("A") == stare        # wiek < STALE_MAX: stare dane
    zegar.t += peka_vm.STALE_MAX             # wiek > STALE_MAX, minęła przerwa
    assert vm.get_times("A") == []           # zbyt stare — mylące, więc puste


def test_last_update_i_last_success_ts(zegar, siec):
    vm = PekaVM()
    assert vm.last_update == "—"
    assert vm.last_success_ts is None
    vm.get_times("A")
    t0 = zegar.t
    assert vm.last_update != "—"
    zegar.t += 100
    vm.get_times("B")
    assert vm.last_success_ts == t0          # najstarszy ze świeżych bolardów
    zegar.t += peka_vm.CACHE_TTL
    siec.blad = RuntimeError("x")
    vm.get_times("A")
    assert vm.last_success_ts == t0


def test_last_success_ts_pomija_bolardy_o_ktore_nikt_nie_pyta(zegar, siec):
    vm = PekaVM()
    vm.get_times("A")
    t0 = zegar.t
    zegar.t += peka_vm.STALE_MAX + 10
    vm.get_times("B")
    assert vm.last_success_ts == zegar.t     # A nieużywany od dawna — nie liczy się


def test_brak_rownoleglego_pobrania(zegar, monkeypatch):
    import threading
    vm = PekaVM()
    start, puszczaj = threading.Event(), threading.Event()
    wywolania = []

    def wolne(symbol):
        wywolania.append(symbol)
        start.set()
        puszczaj.wait(5)
        return []

    monkeypatch.setattr(vm, "_fetch_times", wolne)
    w = threading.Thread(target=vm.get_times, args=("A",))
    w.start()
    assert start.wait(5)
    assert vm.get_times("A") == []           # drugi wątek nie czeka i nie pobiera
    assert wywolania == ["A"]
    puszczaj.set()
    w.join(5)


def test_dopasowanie_uzywa_bezwzglednego_czasu_odjazdu(zegar, siec):
    """Godzina "00:03" rano wyglądałaby na minioną; departure_ts mówi, że to za 3 minuty."""
    vm = PekaVM()
    blisko = {"line": "610", "scheduled_departure_str": "00:03", "departure_ts": zegar.t + 3 * 60}
    daleko = {"line": "610", "scheduled_departure_str": "00:03", "departure_ts": zegar.t + 600 * 60}
    vm.enrich_missing([daleko, blisko], "A")
    assert blisko.get("vehicle_id") == "6057" and blisko.get("realtime_approx") is True
    assert "vehicle_id" not in daleko
