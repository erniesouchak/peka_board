"""Testy modułu gtfs_static: odjazdy wokół północy i spójna migawka rozkładu.

Paczki GTFS są budowane syntetycznie (kilka wierszy) i ładowane tą samą ścieżką,
co kopia lokalna przy zimnym starcie (_load_from_cache -> _parse_zip), bez sieci.
Dzień testowy: środa 2026-03-11 (wczoraj = wtorek, jutro = czwartek).
"""
import io
import threading
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import requests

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
    """Oczekiwany absolutny czas odjazdu: północ dnia usługi + czas GTFS,
    liczony jako czas zegarowy w strefie rozkładu (Europe/Warsaw)."""
    h, m, s = (int(x) for x in godz.split(":"))
    zegarowy = (datetime(dzien.year, dzien.month, dzien.day)
                + timedelta(hours=h, minutes=m, seconds=s))
    return zegarowy.replace(tzinfo=ZoneInfo("Europe/Warsaw")).timestamp()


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


# ── Pomocnicy: podstawiona sieć i kontrola plików ────────────────────────────

def bajty_zip(nazwa: str, **kw) -> bytes:
    """Poprawna (lub celowo okrojona) paczka jako bajty; plik pomocniczy znika."""
    p = Path(f"_pomoc_{nazwa}.zip")
    zbuduj_zip(p, **kw)
    dane = p.read_bytes()
    p.unlink()
    return dane


def podstaw_siec(gs: GTFSStatic, pliki: dict, prev_url=None, curr_url=None):
    """Podstaw pobieranie (url → bajty; brak url = błąd sieci) i listę paczek."""
    def pobierz(url, path):
        if url not in pliki:
            raise requests.ConnectionError(f"brak sieci: {url}")
        Path(path).write_bytes(pliki[url])
    gs._download_file = pobierz
    gs._find_package_urls = lambda: (prev_url, curr_url)
    gs._load_vehicle_dict = lambda: None


def bez_smieci():
    """W katalogu nie zostają pliki tymczasowe pobierania ani budowy bazy."""
    zle = [p.name for p in Path(".").iterdir()
           if p.name.endswith(("_new.zip", ".part")) or p.name == "gtfs_static.db.new"]
    assert zle == []


def pliki_kopii():
    return (gtfs_static.CACHE_PATH.read_bytes(),
            gtfs_static.CACHE_PREV_PATH.read_bytes()
            if gtfs_static.CACHE_PREV_PATH.exists() else None)


def kopie_na_dysku(kursy=None, poprzednie=None):
    zbuduj_zip(gtfs_static.CACHE_PATH, kursy=kursy or KURSY_BIEZACE)
    zbuduj_zip(gtfs_static.CACHE_PREV_PATH, kursy=poprzednie or KURSY_POPRZEDNIE,
               start="20260101", koniec="20260310")


ODJAZDY_Z_KOPII = [("T_dzien1", "10:30"), ("T_dzien2", "11:15"),
                   ("T_2355", "23:55"), ("T_2410", "00:10")]
ZLA_PACZKA = b"<html>blad</html>"
NOWA_PACZKA = dict(stop_code="S99", stop_id="9", linia="77", kursy=KURSY_NOWE)


# ── Zmiana 3: pobrana paczka zastępuje kopię dopiero po wczytaniu ────────────

@pytest.mark.parametrize("rodzaj", ["smieci", "zip_bez_stop_times"])
def test_zla_paczka_z_sieci_przy_zimnym_starcie_nie_niszczy_kopii_lokalnej(rodzaj):
    # Paczka budowana w teście, nie przy zbieraniu testów (własny katalog roboczy)
    zla = ZLA_PACZKA if rodzaj == "smieci" else bajty_zip(
        "bez_st", kursy=KURSY_NOWE, bez_plikow=("stop_times.txt",))
    kopie_na_dysku()
    przed = pliki_kopii()
    gs = GTFSStatic()
    podstaw_siec(gs, {"http://p": b"nieuzywane", "http://c": zla}, "http://p", "http://c")
    gs.ensure_loaded()                      # nie rzuca: ratunek z kopii lokalnej
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=4)
    assert lista(w) == ODJAZDY_Z_KOPII
    assert pliki_kopii() == przed
    bez_smieci()
    restart = GTFSStatic()
    restart._load_vehicle_dict = lambda: None
    assert restart._load_from_cache()


def test_pusta_paczka_jest_odrzucana_a_kopie_zostaja():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    przed, stan = pliki_kopii(), _stan(gs)
    pusta = bajty_zip("pusta", kursy={})
    podstaw_siec(gs, {"http://c": pusta})
    with pytest.raises(ValueError, match="pusta"):
        gs._download_and_load(None, "http://c")
    assert pliki_kopii() == przed
    assert _stan(gs) == stan
    bez_smieci()


def test_udane_pobranie_z_poprzednia_paczka_zastepuje_kopie_i_dane():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    nowa = bajty_zip("nowa", **NOWA_PACZKA)
    nowa_prev = bajty_zip("nowa_prev", kursy={"Q1": ("WEEK", ["24:30:00"])},
                          start="20260101", koniec="20260310")
    podstaw_siec(gs, {"http://c": nowa, "http://p": nowa_prev})
    gs._download_and_load("http://p", "http://c")
    assert pliki_kopii() == (nowa, nowa_prev)
    w = gs.get_departures_for_stop("S99", from_time=o(10, 0), limit=2)
    assert [(r["trip_id"], r["line"]) for r in w] == [("N1", "77"), ("N2", "77")]
    assert gs.stop_code_to_id == {"S99": "9"}
    bez_smieci()


def _liczba_nocnych(gs) -> int:
    snap, conn = gs._open_snapshot_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM stop_times WHERE overnight = 1").fetchone()[0]
    finally:
        conn.close()


def test_udane_pobranie_bez_poprzedniej_paczki_usuwa_stara_poprzednia_i_jej_nocne_kursy():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE, start="20260311")
    assert _liczba_nocnych(gs) > 0
    nowa = bajty_zip("nowa", start="20260311", **NOWA_PACZKA)
    podstaw_siec(gs, {"http://c": nowa})
    gs._download_and_load(None, "http://c")
    assert gtfs_static.CACHE_PATH.read_bytes() == nowa
    assert not gtfs_static.CACHE_PREV_PATH.exists()
    assert _liczba_nocnych(gs) == 0
    bez_smieci()


def test_nieudane_pobranie_bez_poprzedniej_paczki_nie_rusza_starej_poprzedniej():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    przed, stan = pliki_kopii(), _stan(gs)
    podstaw_siec(gs, {"http://c": ZLA_PACZKA})
    with pytest.raises(Exception):
        gs._download_and_load(None, "http://c")
    assert gtfs_static.CACHE_PREV_PATH.exists()
    assert pliki_kopii() == przed
    assert _stan(gs) == stan
    bez_smieci()


def test_blad_sieci_przy_poprzedniej_paczce_zostawia_kopie_i_dane_bez_zmian():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    przed, stan = pliki_kopii(), _stan(gs)
    podstaw_siec(gs, {"http://c": bajty_zip("nowa", **NOWA_PACZKA)})  # brak http://p
    with pytest.raises(requests.ConnectionError):
        gs._download_and_load("http://p", "http://c")
    assert pliki_kopii() == przed
    assert _stan(gs) == stan
    bez_smieci()


def test_brak_url_biezacej_paczki_to_wyjatek_a_kopie_zostaja():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    przed = pliki_kopii()
    with pytest.raises(RuntimeError):
        gs._download_and_load(None, None)
    assert pliki_kopii() == przed
    bez_smieci()


def test_blad_zastepowania_plikow_nie_cofa_nowych_danych_w_pamieci(monkeypatch):
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    przed = pliki_kopii()
    podstaw_siec(gs, {"http://c": bajty_zip("nowa", **NOWA_PACZKA)})

    prawdziwe_replace = gtfs_static.os.replace

    def zepsute_replace(src, dst):
        if Path(src).name.endswith("_new.zip"):
            raise OSError("dysk tylko do odczytu")
        prawdziwe_replace(src, dst)
    with monkeypatch.context() as m:
        m.setattr(gtfs_static.os, "replace", zepsute_replace)
        gs._download_and_load(None, "http://c")    # nie rzuca
    assert gs.stop_code_to_id == {"S99": "9"}      # dane w pamięci są nowe
    assert pliki_kopii()[0] == przed[0]            # na dysku poprzednia kopia
    bez_smieci()


def test_check_for_new_package_przy_zlej_paczce_nic_nie_zmienia():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    gs._current_package_url = "http://stary"
    przed, stan = pliki_kopii(), _stan(gs)
    podstaw_siec(gs, {"http://c": ZLA_PACZKA}, None, "http://c")
    with pytest.raises(Exception):
        gs.check_for_new_package()
    assert gs._current_package_url == "http://stary"
    assert pliki_kopii() == przed
    assert _stan(gs) == stan
    bez_smieci()


def test_check_for_new_package_przy_dobrej_paczce_ladowanie_i_zwrot_true():
    gs = zaladuj(poprzednie=KURSY_POPRZEDNIE)
    gs._current_package_url = "http://stary"
    nowa = bajty_zip("nowa", **NOWA_PACZKA)
    podstaw_siec(gs, {"http://c": nowa}, None, "http://c")
    assert gs.check_for_new_package() is True
    assert gs._current_package_url == "http://c"
    assert gtfs_static.CACHE_PATH.read_bytes() == nowa
    assert not gtfs_static.CACHE_PREV_PATH.exists()
    assert gs.stop_code_to_id == {"S99": "9"}
    bez_smieci()


class _Odpowiedz:
    def __init__(self, kawalki, rzuc_po=None):
        self.kawalki, self.rzuc_po = kawalki, rzuc_po

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        for i, k in enumerate(self.kawalki):
            if self.rzuc_po is not None and i == self.rzuc_po:
                raise requests.ConnectionError("zerwane w połowie")
            yield k


def test_download_file_zapisuje_dokladnie_pobrane_bajty_bez_pliku_part(monkeypatch):
    monkeypatch.setattr(gtfs_static.requests, "get",
                        lambda url, timeout=None, stream=False:
                        _Odpowiedz([b"abc", b"def", b"gh"]))
    cel = Path("cel.zip")
    GTFSStatic()._download_file("http://x", cel)
    assert cel.read_bytes() == b"abcdefgh"
    bez_smieci()


def test_download_file_przerwane_w_polowie_nie_rusza_pliku_docelowego(monkeypatch):
    monkeypatch.setattr(gtfs_static.requests, "get",
                        lambda url, timeout=None, stream=False:
                        _Odpowiedz([b"abc", b"def", b"gh"], rzuc_po=2))
    cel = Path("cel.zip")
    cel.write_bytes(b"poprzednia")
    with pytest.raises(requests.ConnectionError):
        GTFSStatic()._download_file("http://x", cel)
    assert cel.read_bytes() == b"poprzednia"
    bez_smieci()


# ── Zmiana 4: noc zmiany czasu ───────────────────────────────────────────────

def utc(*a) -> float:
    return datetime(*a, tzinfo=timezone.utc).timestamp()


WIOSNA = date(2026, 3, 29)
JESIEN = date(2026, 10, 25)
KURSY_WIOSNA = {"V0230": ("WEEK", ["02:30:00"]), "V0315": ("WEEK", ["03:15:00"]),
                "V0345": ("WEEK", ["03:45:00"])}
KURSY_JESIEN = {"V0230": ("WEEK", ["02:30:00"]), "V0315": ("WEEK", ["03:15:00"])}


def test_wiosna_nieistniejaca_godzina_0230_to_0330_czasu_letniego():
    gs = zaladuj(kursy=KURSY_WIOSNA)
    w = gs.get_departures_for_stop("S01", from_time=o(1, 50, dzien=WIOSNA), limit=3)
    assert lista(w) == [("V0315", "03:15"), ("V0230", "03:30"), ("V0345", "03:45")]
    assert w[1]["departure_ts"] == utc(2026, 3, 29, 1, 30)
    teraz = o(1, 50, dzien=WIOSNA).replace(tzinfo=ZoneInfo("Europe/Warsaw")).timestamp()
    assert w[1]["departure_ts"] - teraz == 40 * 60


def test_wiosna_po_0300_kurs_0230_jest_nadal_na_liscie_w_kolejnosci_chwil():
    gs = zaladuj(kursy=KURSY_WIOSNA)
    w = gs.get_departures_for_stop("S01", from_time=o(3, 10, dzien=WIOSNA), limit=3)
    assert lista(w) == [("V0315", "03:15"), ("V0230", "03:30"), ("V0345", "03:45")]


def test_wiosna_po_0330_kursu_0230_juz_nie_ma():
    gs = zaladuj(kursy=KURSY_WIOSNA)
    w = gs.get_departures_for_stop("S01", from_time=o(3, 31, dzien=WIOSNA), limit=3)
    assert lista(w)[0] == ("V0345", "03:45")
    # V0230 może wrócić dalej na liście, ale tylko jako kurs jutrzejszej doby
    assert utc(2026, 3, 29, 1, 30) not in [r["departure_ts"] for r in w]


def test_wiosna_kurs_wczorajszej_doby_2630_ma_te_sama_chwile_co_0230_dzisiaj():
    gs = zaladuj(kursy={"V2630": ("SAT", ["26:30:00"])})
    w = gs.get_departures_for_stop("S01", from_time=o(1, 50, dzien=WIOSNA), limit=3)
    assert lista(w) == [("V2630", "03:30")]
    assert w[0]["departure_ts"] == utc(2026, 3, 29, 1, 30)
    w = gs.get_departures_for_stop("S01", from_time=o(3, 10, dzien=WIOSNA), limit=3)
    assert lista(w) == [("V2630", "03:30")]


def test_jesien_pierwsze_przejscie_przez_godzine_0230_ma_etykiete_0230():
    gs = zaladuj(kursy=KURSY_JESIEN, start="20261001", koniec="20261130")
    w = gs.get_departures_for_stop("S01", from_time=o(2, 10, dzien=JESIEN), limit=2)
    assert lista(w)[0] == ("V0230", "02:30")
    assert w[0]["departure_ts"] == utc(2026, 10, 25, 0, 30)


@pytest.mark.parametrize("teraz", [
    pytest.param(datetime(2026, 10, 25, 2, 10, fold=1), id="naiwny_fold1"),
    pytest.param(datetime(2026, 10, 25, 1, 10, tzinfo=timezone.utc), id="swiadomy_utc"),
])
def test_jesien_w_powtorzonej_godzinie_odjechany_kurs_0230_nie_wraca(teraz):
    gs = zaladuj(kursy=KURSY_JESIEN, start="20261001", koniec="20261130")
    w = gs.get_departures_for_stop("S01", from_time=teraz, limit=5)
    assert w[0]["trip_id"] == "V0315"
    assert w[0]["departure_ts"] == utc(2026, 10, 25, 2, 15)
    assert utc(2026, 10, 25, 0, 30) not in [r["departure_ts"] for r in w]
    assert all(r["departure_ts"] >= utc(2026, 10, 25, 1, 10) for r in w)


def test_jesien_kurs_wczorajszej_doby_2630_nie_wraca_w_drugiej_godzinie():
    gs = zaladuj(kursy={"V2630": ("SAT", ["26:30:00"])},
                 start="20261001", koniec="20261130")
    w = gs.get_departures_for_stop("S01", from_time=o(2, 10, dzien=JESIEN), limit=5)
    assert lista(w) == [("V2630", "02:30")]            # w pierwszej godzinie 02:xx
    w = gs.get_departures_for_stop(
        "S01", from_time=datetime(2026, 10, 25, 2, 10, fold=1), limit=5)
    assert w == []


@pytest.fixture
def strefa_systemu_utc(monkeypatch):
    with monkeypatch.context() as m:
        m.setenv("TZ", "UTC")
        time.tzset()
        yield
    time.tzset()


def test_wynik_nie_zalezy_od_strefy_systemu(strefa_systemu_utc):
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=2)
    assert lista(w) == [("T_dzien1", "10:30"), ("T_dzien2", "11:15")]
    assert w[0]["departure_ts"] == utc(2026, 3, 11, 9, 30)
    assert w[1]["departure_ts"] == utc(2026, 3, 11, 10, 15)


def test_swiadomy_from_time_w_utc_daje_to_samo_co_naiwny_czas_zegarowy():
    gs = zaladuj()
    naiwny = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=6)
    swiadomy = gs.get_departures_for_stop(
        "S01", from_time=datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc), limit=6)
    assert swiadomy == naiwny


def test_o_0040_prog_z_zapasem_nie_wpuszcza_odjechanych_kursow():
    gs = zaladuj()
    w = gs.get_departures_for_stop("S01", from_time=o(0, 40), limit=20)
    tss = [r["departure_ts"] for r in w]
    assert ts(date(2026, 3, 10), "24:35:00") not in tss
    assert ts(DZIS, "00:20:00") not in tss
    assert all(t >= o(0, 40).replace(tzinfo=ZoneInfo("Europe/Warsaw")).timestamp()
               for t in tss)


# ── Zmiana 5: równoległe odczyty podczas przeładowania ───────────────────────

KURSY_A = {"A1": ("WEEK", ["12:00:00"]), "A2": ("WEEK", ["13:00:00"])}
KURSY_B = {"B1": ("WEEK", ["12:30:00"]), "B2": ("WEEK", ["13:30:00"]),
           "B3": ("WEEK", ["14:30:00"])}


def _wzorzec(gs):
    w = gs.get_departures_for_stop("S01", from_time=o(10, 0), limit=5)
    return tuple((r["trip_id"], r["line"], r["scheduled_departure_str"]) for r in w)


def _przygotuj_rownolegle():
    pa = bajty_zip("A", stop_code="S01", stop_id="1", linia="10", kursy=KURSY_A)
    pb = bajty_zip("B", stop_code="S01", stop_id="2", linia="20", kursy=KURSY_B)
    gs = GTFSStatic()
    podstaw_siec(gs, {"http://A": pa, "http://B": pb, "http://zla": ZLA_PACZKA})
    gs._download_and_load(None, "http://B")
    wz_b = _wzorzec(gs)
    gs._download_and_load(None, "http://A")
    wz_a = _wzorzec(gs)
    assert wz_a != wz_b and wz_a and wz_b
    gs._next_attempt_ts = time.time() + 10**6     # ensure_loaded nie sięga po sieć
    return gs, wz_a, wz_b


def _uruchom_czytelnikow(gs, dozwolone, praca, n=6):
    stop = threading.Event()
    bledy: list = []
    licznik = [0] * n

    def czytaj(i):
        while not stop.is_set():
            try:
                wz = _wzorzec(gs)
                if wz not in dozwolone:
                    bledy.append(f"mieszanka paczek: {wz}")
                licznik[i] += 1
            except Exception as e:
                bledy.append(f"{type(e).__name__}: {e}")

    watki = [threading.Thread(target=czytaj, args=(i,), daemon=True) for i in range(n)]
    try:
        for t in watki:
            t.start()
        praca()
    finally:
        stop.set()
        for t in watki:
            t.join(timeout=10)
    assert not [t for t in watki if t.is_alive()]
    return bledy, sum(licznik)


def test_rownolegle_odczyty_podczas_przeladowan_nie_mieszaja_paczek():
    gs, wz_a, wz_b = _przygotuj_rownolegle()

    def przeladuj():
        for i in range(150):
            gs._download_and_load(None, "http://B" if i % 2 == 0 else "http://A")
            if i % 10 == 0:
                time.sleep(0.001)

    bledy, odczyty = _uruchom_czytelnikow(gs, {wz_a, wz_b}, przeladuj)
    assert bledy == [], bledy[:5]
    assert odczyty > 50
    bez_smieci()


def test_rownolegle_odczyty_podczas_nieudanych_przeladowan_widza_stara_paczke():
    gs, wz_a, _ = _przygotuj_rownolegle()

    def przeladuj():
        for _ in range(40):
            with pytest.raises(Exception):
                gs._download_and_load(None, "http://zla")
            time.sleep(0.005)       # nieudane wczytanie trwa chwilę — daj czytać

    bledy, odczyty = _uruchom_czytelnikow(gs, {wz_a}, przeladuj)
    assert bledy == [], bledy[:5]
    assert odczyty > 50
    bez_smieci()
