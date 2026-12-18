"""Testy GTFSRealtime: ważność danych, odstęp po błędzie, stare dane, brak równoległego pobrania."""
import threading
import time

import pytest
from google.transit import gtfs_realtime_pb2

import gtfs_rt
from gtfs_rt import GTFSRealtime


class Zegar:
    """Zegar do podmiany time.time (bez sleep)."""
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def zegar(monkeypatch):
    z = Zegar()
    monkeypatch.setattr(time, "time", z)
    return z


def _feed_pojazdow(*trip_ids) -> bytes:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    for i, trip in enumerate(trip_ids):
        e = feed.entity.add()
        e.id = str(i)
        e.vehicle.trip.trip_id = trip
        e.vehicle.vehicle.label = "610/2"
        e.vehicle.vehicle.id = "6057"
        e.vehicle.current_stop_sequence = 3
    return feed.SerializeToString()


class Odp:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


class Siec:
    """Podmiana requests.get: liczy wywołania, może rzucać błąd."""
    def __init__(self, monkeypatch):
        self.wywolania = []
        self.blad = None
        self.trips = ("T1",)
        monkeypatch.setattr(gtfs_rt.requests, "get", self)

    def __call__(self, url, timeout=None):
        self.wywolania.append(url)
        if self.blad:
            raise self.blad
        return Odp(_feed_pojazdow(*self.trips))

    @property
    def cykle(self):
        """Liczba pełnych odświeżeń (każde = pojazdy + opóźnienia)."""
        return self.wywolania.count(gtfs_rt.VEHICLE_POSITIONS_URL)


@pytest.fixture
def siec(monkeypatch):
    return Siec(monkeypatch)


def test_swieze_dane_uzywane_w_ramach_ttl(zegar, siec):
    rt = GTFSRealtime()
    rt.refresh_if_stale()
    assert siec.cykle == 1
    assert rt._trip_vehicles["T1"] == ("610/2", "6057", 3)
    zegar.t += gtfs_rt.CACHE_TTL - 1
    rt.refresh_if_stale()
    assert siec.cykle == 1
    zegar.t += 1
    rt.refresh_if_stale()
    assert siec.cykle == 2


def test_odstep_po_bledzie(zegar, siec):
    rt = GTFSRealtime()
    siec.blad = RuntimeError("awaria")
    rt.refresh_if_stale()
    assert len(siec.wywolania) == 1
    assert rt.error == "awaria"
    zegar.t += gtfs_rt.RETRY_AFTER_FAIL - 1
    rt.refresh_if_stale()
    assert len(siec.wywolania) == 1          # jeszcze przerwa
    zegar.t += 1
    rt.refresh_if_stale()
    assert len(siec.wywolania) == 2          # ponowna próba


def test_stare_dane_po_bledzie_i_czyszczenie_bledu(zegar, siec):
    rt = GTFSRealtime()
    rt.refresh_if_stale()
    zegar.t += gtfs_rt.CACHE_TTL
    siec.blad = RuntimeError("awaria")
    siec.trips = ("T2",)
    rt.refresh_if_stale()
    assert rt.error == "awaria"
    assert "T1" in rt._trip_vehicles and "T2" not in rt._trip_vehicles
    # sukces czyści błąd i podmienia dane
    zegar.t += gtfs_rt.RETRY_AFTER_FAIL
    siec.blad = None
    rt.refresh_if_stale()
    assert rt.error is None
    assert "T2" in rt._trip_vehicles


def test_last_update_pokazuje_czas_ostatniego_sukcesu(zegar, siec):
    rt = GTFSRealtime()
    assert rt.last_update == "—"
    assert rt.last_success_ts is None
    rt.refresh_if_stale()
    assert rt.last_success_ts == zegar.t
    assert rt.last_update != "—"
    t0 = zegar.t
    zegar.t += 500
    siec.blad = RuntimeError("x")
    rt.refresh_if_stale()
    assert rt.last_success_ts == t0          # błąd nie przesuwa czasu sukcesu


def test_brak_rownoleglego_pobrania(zegar, monkeypatch):
    rt = GTFSRealtime()
    start, puszczaj = threading.Event(), threading.Event()
    wywolania = []

    def wolne_pb(url):
        wywolania.append(url)
        start.set()
        puszczaj.wait(5)
        return gtfs_realtime_pb2.FeedMessage()

    monkeypatch.setattr(rt, "_fetch_pb", wolne_pb)
    w = threading.Thread(target=rt.refresh_if_stale)
    w.start()
    assert start.wait(5)
    rt.refresh_if_stale()                    # drugi wątek nie czeka i nie pobiera
    assert len(wywolania) == 1
    puszczaj.set()
    w.join(5)
    assert len(wywolania) == 2               # pojazdy + opóźnienia, jeden cykl
