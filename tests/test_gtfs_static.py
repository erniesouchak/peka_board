"""Testy modułu gtfs_static: odjazdy wokół północy i spójna migawka rozkładu.

Paczki GTFS są budowane syntetycznie (kilka wierszy) i ładowane tą samą ścieżką,
co kopia lokalna przy zimnym starcie (_load_from_cache -> _parse_zip), bez sieci.
Dzień testowy: środa 2026-03-11 (wczoraj = wtorek, jutro = czwartek).
"""
import io
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import gtfs_static
from gtfs_static import GTFSStatic

DZIS = date(2026, 3, 11)

# Linie kalendarza: service_id → (pon..nie, start, koniec)
WSZYSTKIE_DNI = "1,1,1,1,1,1,1"
TYLKO_SOBOTA  = "0,0,0,0,0,1,0"


def _csv(naglowek: str, wiersze: list[str]) -> str:
    return "\n".join([naglowek, *wiersze]) + "\n"


def zbuduj_zip(sciezka: Path, *, stop_code="S01", stop_id="1", linia="10",
               kursy: dict, uslugi: dict | None = None, daty: list[str] | None = None,
               start="20260301", koniec="20260430", feed_info=True,
               bez_plikow: tuple = ()):
    """Zapisz syntetyczną paczkę GTFS.

    kursy: trip_id → (service_id, [godziny odjazdu na przystanku])
    """
    uslugi = uslugi or {"WEEK": WSZYSTKIE_DNI, "SAT": TYLKO_SOBOTA}
    pliki = {
        "stops.txt": _csv("stop_id,stop_code,stop_name",
                          [f"{stop_id},{stop_code},Przystanek {stop_code}"]),
        "routes.txt": _csv("route_id,route_short_name", [f"R1,{linia}"]),
        "trips.txt": _csv("route_id,service_id,trip_id,trip_headsign,direction_id",
                          [f"R1,{svc},{t},Dokąd {t},0" for t, (svc, _) in kursy.items()]),
        "calendar.txt": _csv(
            "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
            "start_date,end_date",
            [f"{sid},{dni},{start},{koniec}" for sid, dni in uslugi.items()]),
        "calendar_dates.txt": _csv("service_id,date,exception_type", daty or []),
        "stop_times.txt": _csv(
            "trip_id,arrival_time,departure_time,stop_id,stop_sequence",
            [f"{t},{h},{h},{stop_id},3" for t, (_, godziny) in kursy.items()
             for h in godziny]),
    }
    if feed_info:
        pliki["feed_info.txt"] = _csv("feed_start_date,feed_end_date", [f"{start},{koniec}"])
    with zipfile.ZipFile(sciezka, "w") as zf:
        for nazwa, tresc in pliki.items():
            if nazwa not in bez_plikow:
                zf.writestr(nazwa, tresc)


KURSY_BIEZACE = {
    "T_noc":     ("WEEK", ["24:35:00"]),   # wtorkowy kurs po północy → 00:35
    "T_noc_sob": ("SAT",  ["24:50:00"]),   # tylko sobota: wczoraj/dziś nieaktywny
    "T_rano":    ("WEEK", ["05:00:00"]),
    "T_dzien1":  ("WEEK", ["10:30:00"]),
    "T_dzien2":  ("WEEK", ["11:15:00"]),
    "T_2355":    ("WEEK", ["23:55:00"]),
    "T_2410":    ("WEEK", ["24:10:00"]),
    "T_0020":    ("WEEK", ["00:20:00"]),
}

KURSY_POPRZEDNIE = {
    "P1": ("WEEK", ["24:45:00"]),
    "P2": ("SAT",  ["24:50:00"]),         # w poprzedniej paczce nieaktywny wczoraj
}


def ts(dzien: date, godz: str) -> float:
    """Oczekiwany absolutny czas odjazdu: północ dnia usługi + czas GTFS."""
    h, m, s = (int(x) for x in godz.split(":"))
    return (datetime(dzien.year, dzien.month, dzien.day)
            + timedelta(hours=h, minutes=m, seconds=s)).timestamp()


def o(h, m=0, s=0, dzien=DZIS) -> datetime:
    return datetime(dzien.year, dzien.month, dzien.day, h, m, s)


def zaladuj(*, kursy=None, poprzednie=None, start="20260301", **kw) -> GTFSStatic:
    zbuduj_zip(gtfs_static.CACHE_PATH, kursy=kursy or KURSY_BIEZACE, start=start, **kw)
    if poprzednie is not None:
        zbuduj_zip(gtfs_static.CACHE_PREV_PATH, kursy=poprzednie,
                   start="20260101", koniec="20260310")
    gs = GTFSStatic()
    gs._load_vehicle_dict = lambda: None          # bez sieci
    assert gs._load_from_cache()
    gs._next_attempt_ts = time.time() + 10**6     # ensure_loaded nie sięga po sieć
    return gs


def lista(wyniki):
    return [(r["trip_id"], r["scheduled_departure_str"]) for r in wyniki]


# ── Zmiana 1: odjazdy wokół północy ──────────────────────────────────────────

def test_po_polnocy_kurs_wczorajszej_doby_pokazany_jako_0035_przed_5_rano():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(0, 30), limit=3)
    assert lista(w) == [("T_noc", "00:35"), ("T_rano", "05:00"), ("T_dzien1", "10:30")]
    assert w[0]["scheduled_departure"] == "24:35:00"
    assert w[0]["departure_ts"] == ts(date(2026, 3, 10), "24:35:00")
    assert w[0]["overnight"] is False
    assert w[1]["departure_ts"] == ts(DZIS, "05:00:00")


def test_ten_sam_kurs_nie_jest_pokazany_o_0040():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(0, 40), limit=3)
    assert "T_noc" not in [r["trip_id"] for r in w]
    assert lista(w)[0] == ("T_rano", "05:00")


def test_kurs_po_polnocy_nieaktywny_wczoraj_nie_jest_pokazany():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(0, 30), limit=20)
    assert "T_noc_sob" not in [r["trip_id"] for r in w]


def test_o_2350_kolejnosc_dzis_2355_dzis_2410_potem_jutrzejsze_0020():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(23, 50), limit=3)
    assert lista(w) == [("T_2355", "23:55"), ("T_2410", "00:10"), ("T_0020", "00:20")]
    jutro = DZIS + timedelta(days=1)
    assert [r["departure_ts"] for r in w] == [
        ts(DZIS, "23:55:00"), ts(DZIS, "24:10:00"), ts(jutro, "00:20:00")]
    assert w[1]["scheduled_departure"] == "24:10:00"


def test_o_2350_z_wiekszym_limitem_dochodzi_dzisiejsze_2435_jako_0035():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(23, 50), limit=6)
    assert lista(w)[:4] == [("T_2355", "23:55"), ("T_2410", "00:10"),
                            ("T_0020", "00:20"), ("T_noc", "00:35")]
    ts_lista = [r["departure_ts"] for r in w]
    assert ts_lista == sorted(ts_lista)
    # Jutrzejsze kursy dzienne dopiero po nocnych
    assert [r["trip_id"] for r in w][4:] == ["T_rano", "T_dzien1"]


def test_zwykle_zapytanie_dzienne_bez_zmian_tresci_i_kolejnosci():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=4)
    assert lista(w) == [("T_dzien1", "10:30"), ("T_dzien2", "11:15"),
                        ("T_2355", "23:55"), ("T_2410", "00:10")]
    assert [r["departure_ts"] for r in w] == [
        ts(DZIS, "10:30:00"), ts(DZIS, "11:15:00"), ts(DZIS, "23:55:00"),
        ts(DZIS, "24:10:00")]
    assert set(w[0]) >= {"trip_id", "line", "direction", "scheduled_departure",
                         "scheduled_departure_str", "seq", "vehicle_id",
                         "vehicle_info", "delay_seconds", "realtime", "overnight",
                         "departure_ts"}
    assert w[0]["line"] == "10" and w[0]["direction"] == "Dokąd T_dzien1"
    assert w[0]["seq"] == 3 and w[0]["realtime"] is False


def test_o_1000_wieczorne_0035_jest_na_koncu_nie_na_poczatku():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=7)
    assert lista(w) == [("T_dzien1", "10:30"), ("T_dzien2", "11:15"), ("T_2355", "23:55"),
                        ("T_2410", "00:10"), ("T_0020", "00:20"), ("T_noc", "00:35"),
                        ("T_rano", "05:00")]
    assert w[5]["departure_ts"] == ts(DZIS, "24:35:00")


def test_poprzednia_paczka_uzywana_po_polnocy_gdy_wczoraj_przed_poczatkiem_waznosci():
    # Ważność bieżącej paczki zaczyna się dziś → wczoraj tylko w poprzedniej
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE, start="20260311")
    w = gs.get_departures_for_stop("S01", from_time=o(0, 30), limit=3)
    assert lista(w) == [("prev_P1", "00:45"), ("T_rano", "05:00"), ("T_dzien1", "10:30")]
    assert w[0]["overnight"] is True
    assert w[0]["departure_ts"] == ts(date(2026, 3, 10), "24:45:00")
    # Kurs T_noc z bieżącej paczki NIE jest doliczany za wczoraj (byłby duplikatem)
    assert "T_noc" not in [r["trip_id"] for r in w]


def test_poprzednia_paczka_nie_dubluje_gdy_wczoraj_objete_biezaca():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE, start="20260301")
    w = gs.get_departures_for_stop("S01", from_time=o(0, 30), limit=20)
    ids = [r["trip_id"] for r in w]
    assert not any(i.startswith("prev_") for i in ids)
    assert lista(w)[0] == ("T_noc", "00:35")
    # Drugie T_noc to dzisiejsza doba usługi (24:35 → 00:35 jutro), nie duplikat
    assert [r["departure_ts"] for r in w if r["trip_id"] == "T_noc"] == [
        ts(date(2026, 3, 10), "24:35:00"), ts(DZIS, "24:35:00")]


def test_wiersze_overnight_nie_naleza_do_dzisiejszej_ani_jutrzejszej_doby():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE, start="20260311")
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=20)
    assert not any(r["trip_id"].startswith("prev_") for r in w)
    w = gs.get_departures_for_stop("S01", from_time=o(23, 50), limit=20)
    assert not any(r["trip_id"].startswith("prev_") for r in w)


def test_nieznana_data_poczatku_waznosci_uzywa_tylko_biezacej_paczki():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE, feed_info=False)
    w = gs.get_departures_for_stop("S01", from_time=o(0, 30), limit=20)
    assert not any(r["trip_id"].startswith("prev_") for r in w)


def test_nieznany_przystanek_zwraca_pusta_liste():
    assert zaladuj().get_departures_for_stop("NIE", from_time=o(10), limit=3) == []


# ── Zmiana 2: jedna niezmienna migawka rozkładu ──────────────────────────────

KURSY_NOWE = {"N1": ("WEEK", ["12:00:00"]), "N2": ("WEEK", ["13:00:00"])}


def _stan(gs):
    return (
        gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=20),
        gs._feed_start_date, gs._feed_end_date,
        dict(gs.stop_code_to_id), dict(gs.routes), len(gs.trips),
    )


def test_uszkodzony_zip_przy_przeladowaniu_zostawia_poprzednia_paczke():
    gs = zaladuj()
    przed = _stan(gs)
    gtfs_static.CACHE_PATH.write_bytes(b"to nie jest zip")
    with pytest.raises(Exception):
        gs._parse_zip()
    assert _stan(gs) == przed


def test_brak_wymaganego_pliku_przy_przeladowaniu_zostawia_poprzednia_paczke():
    gs = zaladuj()
    przed = _stan(gs)
    # Nowa paczka: inne przystanki, linie i ważność, ale bez stop_times.txt
    zbuduj_zip(gtfs_static.CACHE_PATH, stop_code="S99", stop_id="9", linia="77",
               kursy=KURSY_NOWE, start="20260501", koniec="20260630",
               bez_plikow=("stop_times.txt",))
    with pytest.raises(Exception):
        gs._parse_zip()
    assert _stan(gs) == przed
    assert gs.stop_code_to_id.get("S99") is None


def test_udane_przeladowanie_podmienia_slowniki_i_odjazdy_razem():
    gs = zaladuj()
    zbuduj_zip(gtfs_static.CACHE_PATH, stop_code="S99", stop_id="9", linia="77",
               kursy=KURSY_NOWE, start="20260301", koniec="20260630")
    gs._parse_zip()
    assert gs.stop_code_to_id == {"S99": "9"}
    assert gs.routes == {"R1": "77"}
    assert gs._feed_end_date == date(2026, 6, 30)
    w = gs.get_departures_for_stop("S99", from_time=o(10, 0), limit=2)
    assert [(r["trip_id"], r["line"]) for r in w] == [("N1", "77"), ("N2", "77")]
    assert gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=5) == []


def test_brak_plikow_tymczasowych_bazy_po_sukcesie_i_po_bledzie():
    gs = zaladuj()
    oczekiwane = sorted(p.name for p in Path(".").iterdir())
    gs._parse_zip()
    assert sorted(p.name for p in Path(".").iterdir()) == oczekiwane
    gtfs_static.CACHE_PATH.write_bytes(b"zepsute")
    with pytest.raises(Exception):
        gs._parse_zip()
    assert sorted(p.name for p in Path(".").iterdir()) == oczekiwane
    assert not [p for p in Path(".").iterdir() if p.name.endswith(("-wal", "-shm", ".new"))]


def test_osierocone_pliki_boczne_starej_bazy_nie_trafiaja_do_nowej():
    gs = zaladuj()
    for suff in ("-wal", "-shm", "-journal"):
        Path(f"gtfs_static.db{suff}").write_bytes(b"smieci")
    gs._parse_zip()
    assert not [p.name for p in Path(".").iterdir()
                if p.name.startswith("gtfs_static.db-")]
    assert gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=2)


def test_przeladowanie_przy_otwartym_polaczeniu_czytelnika_nie_psuje_odczytu():
    gs = zaladuj()
    snap, conn = gs._open_snapshot_conn()
    try:
        zbuduj_zip(gtfs_static.CACHE_PATH, stop_code="S99", stop_id="9",
                   kursy=KURSY_NOWE)
        gs._parse_zip()
        # Otwarte połączenie czyta nadal starą bazę
        n = conn.execute("SELECT COUNT(*) FROM stop_times WHERE stop_id='1'").fetchone()[0]
        assert n > 0
    finally:
        conn.close()
