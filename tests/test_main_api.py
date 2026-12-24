"""Testy endpointów main.py: zdjęcia z podfolderów, aktywna tablica w pamięci, domyślne godziny motywu."""
import base64
import importlib
import json
import os
import sys
from pathlib import Path

import jinja2
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
AUTH = {"Authorization": "Basic " + base64.b64encode(b"peka:admin").decode()}


@pytest.fixture(scope="session")
def main_mod(tmp_path_factory):
    """Zaimportuj main.py raz, w pustym katalogu (z podlinkowanym static/).

    Import tworzy singletony i montuje StaticFiles("static") względem bieżącego
    katalogu, ale nie dotyka sieci; czytane przy imporcie board_config.json /
    boards.json pochodzą wtedy z pustego katalogu, nie z repozytorium.
    """
    katalog = tmp_path_factory.mktemp("import_main")
    (katalog / "static").symlink_to(ROOT / "static")
    stary = os.getcwd()
    os.chdir(katalog)
    try:
        sys.path.insert(0, str(ROOT))
        return importlib.import_module("main")
    finally:
        os.chdir(stary)


@pytest.fixture
def klient(main_mod):
    """TestClient bez context managera — lifespan (pobieranie rozkładów) się nie uruchamia."""
    main_mod._board_subscribers.clear()
    main_mod._active_board = 0
    main_mod.photos.load_config()  # brak board_config.json w katalogu testu → moduł wyłączony
    main_mod._load_kiosk_ips()     # brak board_config.json → bez ograniczenia adresów kiosku
    return TestClient(main_mod.app)


def _zapisz(nazwa, dane):
    Path(nazwa).write_text(json.dumps(dane), encoding="utf-8")


# ── Zdjęcia z podfolderów ───────────────────────────────────────────────────────

@pytest.fixture
def biblioteka(tmp_path, main_mod, klient):
    root = tmp_path / "foto"
    pliki = {
        "a.jpg": b"A",
        "rok 2020/zażółć.png": b"B",
        "rok 2020/maj/g#1 100%?.webp": b"C",
        ".ukryte.jpg": b"H",
        "@eaDir/a.jpg/thumb.jpg": b"E",
        "#recycle/stare.jpg": b"R",
        "notatka.txt": b"T",
    }
    for rel, dane in pliki.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(dane)
    _zapisz("board_config.json", {"photos": {"source": "local_folder", "local_path": str(root)}})
    main_mod.photos.load_config()
    return root


def test_losowe_zdjecia_z_trzech_poziomow_sa_serwowane_z_wlasciwa_trescia(klient, biblioteka):
    widziane = {}
    for _ in range(100):
        r = klient.get("/api/photo/random")
        assert r.status_code == 200
        url = r.json()["proxy_url"]
        g = klient.get(url)
        assert g.status_code == 200, url
        widziane[url] = g.content
    assert sorted(widziane.values()) == [b"A", b"B", b"C"]


def test_nazwy_ze_spacja_polskimi_literami_i_znakami_specjalnymi_przechodza_runde(klient, biblioteka):
    url = "/api/photo/local/rok%202020/maj/g%231%20100%25%3F.webp"
    r = klient.get(url)
    assert r.status_code == 200 and r.content == b"C"
    r = klient.get("/api/photo/local/rok%202020/za%C5%BC%C3%B3%C5%82%C4%87.png")
    assert r.status_code == 200 and r.content == b"B"


@pytest.mark.parametrize("sciezka", [
    ".ukryte.jpg", "%40eaDir/a.jpg/thumb.jpg", "%23recycle/stare.jpg",
])
def test_ukryte_i_systemowe_nie_sa_serwowane(klient, biblioteka, sciezka):
    assert klient.get("/api/photo/local/" + sciezka).status_code in (400, 404)


@pytest.mark.parametrize("sciezka", [
    "../sekret.jpg", "%2e%2e/sekret.jpg", "%2e%2e%2fsekret.jpg", "rok%202020/../../sekret.jpg",
    "/etc/passwd.jpg", "%2Fetc%2Fpasswd.jpg", "a%5C..%5Csekret.jpg",
])
def test_proby_wyjscia_poza_folder_sa_odrzucane(klient, biblioteka, tmp_path, sciezka):
    (tmp_path / "sekret.jpg").write_bytes(b"SEKRET")
    r = klient.get("/api/photo/local/" + sciezka)
    assert r.status_code in (400, 404)
    assert b"SEKRET" not in r.content


def test_symlink_wskazujacy_poza_folder_jest_odrzucony(klient, biblioteka, tmp_path):
    (tmp_path / "sekret.jpg").write_bytes(b"SEKRET")
    os.symlink(tmp_path / "sekret.jpg", biblioteka / "link.jpg")
    os.symlink(tmp_path, biblioteka / "wyjscie")
    for sciezka in ("link.jpg", "wyjscie/sekret.jpg"):
        r = klient.get("/api/photo/local/" + sciezka)
        assert r.status_code == 404
        assert b"SEKRET" not in r.content


def test_odpowiedz_dla_pliku_poza_folderem_nie_zdradza_czy_istnieje(klient, biblioteka, tmp_path):
    (tmp_path / "istnieje.jpg").write_bytes(b"x")
    os.symlink(tmp_path / "istnieje.jpg", biblioteka / "l1.jpg")
    os.symlink(tmp_path / "nie_ma.jpg", biblioteka / "l2.jpg")
    r1 = klient.get("/api/photo/local/l1.jpg")
    r2 = klient.get("/api/photo/local/l2.jpg")
    assert (r1.status_code, r1.json()) == (r2.status_code, r2.json())


def test_nieobslugiwane_rozszerzenie_jest_odrzucone(klient, biblioteka):
    r = klient.get("/api/photo/local/notatka.txt")
    assert r.status_code == 400
    assert klient.get("/api/photo/local/rok%202020").status_code in (400, 404)


def test_brak_pliku_daje_404(klient, biblioteka):
    assert klient.get("/api/photo/local/nie/ma/tego.jpg").status_code == 404


def test_katalog_o_rozszerzeniu_obrazu_nie_jest_serwowany(klient, biblioteka):
    (biblioteka / "dziwny.jpg").mkdir()
    assert klient.get("/api/photo/local/dziwny.jpg").status_code == 404


def test_bez_skonfigurowanego_folderu_endpoint_zwraca_503(klient):
    assert klient.get("/api/photo/local/a.jpg").status_code == 503


# ── Aktywna tablica tylko w pamięci ─────────────────────────────────────────────

def _tablice(n, active=0):
    return {"active": active, "boards": [{"id": f"b{i}", "name": f"T{i}", "widgets": []} for i in range(n)]}


def _stan_pliku(nazwa="boards.json"):
    p = Path(nazwa)
    return p.read_bytes(), p.stat().st_mtime_ns


def test_poczatkowa_aktywna_tablica_pochodzi_z_pliku(main_mod, klient):
    _zapisz("boards.json", _tablice(3, active=2))
    main_mod._load_active_board()
    assert klient.get("/api/active-board").json() == {"active": 2}
    assert klient.get("/api/boards").json()["active"] == 2


def test_poczatkowa_wartosc_jest_obcinana_do_zakresu(main_mod, klient):
    _zapisz("boards.json", _tablice(2, active=7))
    main_mod._load_active_board()
    assert klient.get("/api/active-board").json() == {"active": 1}
    _zapisz("boards.json", _tablice(2, active=-3))
    main_mod._load_active_board()
    assert klient.get("/api/active-board").json() == {"active": 0}


def test_przelaczenie_przez_index_zmienia_odczyt_ale_nie_plik(main_mod, klient):
    _zapisz("boards.json", _tablice(3))
    main_mod._load_active_board()
    przed = _stan_pliku()
    r = klient.post("/api/active-board", json={"index": 2})
    assert r.status_code == 200 and r.json() == {"ok": True, "active": 2}
    assert klient.get("/api/active-board").json() == {"active": 2}
    assert klient.get("/api/boards").json()["active"] == 2
    assert _stan_pliku() == przed


def test_przelaczenie_przez_delta_zawija_i_nie_zapisuje_pliku(main_mod, klient):
    _zapisz("boards.json", _tablice(3))
    main_mod._load_active_board()
    przed = _stan_pliku()
    assert klient.post("/api/active-board", json={"delta": -1}).json()["active"] == 2
    assert klient.post("/api/active-board", json={"delta": 1}).json()["active"] == 0
    assert klient.post("/api/active-board", json={"delta": 1}).json()["active"] == 1
    assert klient.get("/api/active-board").json() == {"active": 1}
    assert _stan_pliku() == przed


def test_przelaczenie_trafia_do_strumienia_tablic(main_mod, klient):
    import asyncio
    _zapisz("boards.json", _tablice(2))
    main_mod._load_active_board()
    q = asyncio.Queue()
    main_mod._board_subscribers.append(q)
    klient.post("/api/active-board", json={"index": 1})
    assert q.get_nowait() == {"type": "active", "active": 1}
    klient.post("/api/active-board", json={"index": 1})   # bez zmiany — bez eventu
    assert q.empty()


def test_strumien_tablic_zaczyna_od_biezacego_indeksu_z_pamieci(main_mod, klient):
    import asyncio
    _zapisz("boards.json", _tablice(3, active=0))
    main_mod._load_active_board()
    klient.post("/api/active-board", json={"index": 2})

    async def pierwszy():
        resp = await main_mod.board_stream()
        chunk = await resp.body_iterator.__anext__()
        await resp.body_iterator.aclose()
        return chunk

    assert json.loads(asyncio.run(pierwszy()).removeprefix("data: ")) == {"type": "active", "active": 2}


def test_przelaczenie_bez_tablic_daje_409(klient):
    assert klient.post("/api/active-board", json={"index": 0}).status_code == 409


@pytest.mark.parametrize("cialo", [[], {"foo": 1}, {"index": "x"}, {"delta": None}])
def test_nieprawidlowe_przelaczenie_jest_odrzucone(main_mod, klient, cialo):
    _zapisz("boards.json", _tablice(2))
    main_mod._load_active_board()
    assert klient.post("/api/active-board", json=cialo).status_code == 400


def test_zapis_tablic_zapisuje_plik_ale_zachowuje_biezaca_tablice(main_mod, klient):
    _zapisz("boards.json", _tablice(3, active=1))
    main_mod._load_active_board()
    klient.post("/api/active-board", json={"index": 2})
    nowe = _tablice(3, active=0)      # edytor odsyła `active` z własnej zakładki
    r = klient.post("/api/boards", json=nowe, headers=AUTH)
    assert r.status_code == 200
    assert r.json()["active"] == 2    # nie resetuje tablicy aktualnie wyświetlanej
    assert klient.get("/api/active-board").json() == {"active": 2}
    zapisane = json.loads(Path("boards.json").read_text(encoding="utf-8"))
    assert zapisane["active"] == 1    # domyślna z pliku nie nadpisana indeksem z runtime


def test_zapis_tablic_z_default_active_ustawia_domyslna(main_mod, klient):
    _zapisz("boards.json", _tablice(3, active=0))
    main_mod._load_active_board()
    nowe = _tablice(3)
    nowe["default_active"] = 2
    assert klient.post("/api/boards", json=nowe, headers=AUTH).status_code == 200
    assert json.loads(Path("boards.json").read_text(encoding="utf-8"))["active"] == 2


def test_zapis_mniejszej_liczby_tablic_obcina_aktywny_indeks(main_mod, klient):
    _zapisz("boards.json", _tablice(3, active=0))
    main_mod._load_active_board()
    klient.post("/api/active-board", json={"index": 2})
    r = klient.post("/api/boards", json=_tablice(2), headers=AUTH)
    assert r.json() == {"ok": True, "count": 2, "active": 1}
    assert klient.get("/api/active-board").json() == {"active": 1}
    assert klient.get("/api/boards").json()["active"] == 1
    assert json.loads(Path("boards.json").read_text(encoding="utf-8"))["active"] == 0


def test_zapis_zerowej_liczby_tablic_daje_indeks_zero(main_mod, klient):
    _zapisz("boards.json", _tablice(2, active=1))
    main_mod._load_active_board()
    assert klient.post("/api/boards", json=_tablice(0), headers=AUTH).json()["active"] == 0
    assert klient.get("/api/active-board").json() == {"active": 0}


def test_zapis_tablic_wysyla_reload_z_aktywnym_indeksem(main_mod, klient):
    import asyncio
    _zapisz("boards.json", _tablice(3))
    main_mod._load_active_board()
    klient.post("/api/active-board", json={"index": 1})
    q = asyncio.Queue()
    main_mod._board_subscribers.append(q)
    klient.post("/api/boards", json=_tablice(3), headers=AUTH)
    assert q.get_nowait() == {"type": "reload", "active": 1}


@pytest.mark.parametrize("cialo", [[], {"boards": "x"}, {"active": 1}])
def test_zapis_nieprawidlowych_tablic_jest_odrzucony(klient, cialo):
    assert klient.post("/api/boards", json=cialo, headers=AUTH).status_code == 400


def test_zapis_tablic_wymaga_autoryzacji(klient):
    assert klient.post("/api/boards", json=_tablice(1)).status_code == 401


def test_zapis_z_nieliczbowym_default_active_jest_odrzucony(klient):
    nowe = _tablice(2)
    nowe["default_active"] = "abc"
    assert klient.post("/api/boards", json=nowe, headers=AUTH).status_code == 400
    assert not Path("boards.json").exists()


# ── Motyw: domyślne godziny w jednym miejscu ───────────────────────────────────

def test_ustawienia_bez_sekcji_theme_zwracaja_domyslne_godziny(main_mod, klient):
    _zapisz("board_config.json", {"photos": {}})
    assert klient.get("/api/board-settings", headers=AUTH).json()["theme"] == {"dark_from": 21, "dark_until": 7}


def test_ustawienia_bez_pliku_konfiguracji_zwracaja_domyslne_godziny(klient):
    assert klient.get("/api/board-settings", headers=AUTH).json()["theme"] == {"dark_from": 21, "dark_until": 7}


def test_ustawienia_uzupelniaja_brakujacy_klucz_theme(klient):
    _zapisz("board_config.json", {"theme": {"dark_from": 22}})
    assert klient.get("/api/board-settings", headers=AUTH).json()["theme"] == {"dark_from": 22, "dark_until": 7}
    _zapisz("board_config.json", {"theme": {"dark_until": 6}})
    assert klient.get("/api/board-settings", headers=AUTH).json()["theme"] == {"dark_from": 21, "dark_until": 6}


def test_ustawienia_z_uszkodzona_sekcja_theme_zwracaja_domyslne(klient):
    _zapisz("board_config.json", {"theme": "ciemny"})
    assert klient.get("/api/board-settings", headers=AUTH).json()["theme"] == {"dark_from": 21, "dark_until": 7}


def test_initial_theme_uzywa_domyslnych_godzin_przy_braku_klucza(main_mod, monkeypatch):
    class Zegar:
        @staticmethod
        def now():
            import datetime
            return datetime.datetime(2026, 1, 1, 22, 0)
    monkeypatch.setattr(main_mod, "datetime", Zegar)
    _zapisz("board_config.json", {"theme": {}})
    assert main_mod._initial_theme() == "dark"
    _zapisz("board_config.json", {"theme": {"dark_from": 23}})   # dark_until domyślne = 7
    assert main_mod._initial_theme() == "light"


def test_lista_tablic_podaje_osobno_biezaca_i_domyslna(main_mod, klient):
    _zapisz("boards.json", _tablice(3, active=2))
    main_mod._load_active_board()
    klient.post("/api/active-board", json={"index": 0})
    dane = klient.get("/api/boards").json()
    assert dane["active"] == 0            # bieżąca — z pamięci
    assert dane["default_active"] == 2    # domyślna — z pliku


# ── Minuty do odjazdu ──────────────────────────────────────────────────────────

def test_minuty_liczone_z_bezwzglednego_czasu_odjazdu(main_mod, monkeypatch):
    monkeypatch.setattr(main_mod.time, "time", lambda: 1_000_000.0)
    licz = main_mod._calc_minutes
    # 10:00 rano, kurs o 00:35 najbliższej nocy: sama godzina "00:35" wyglądałaby na miniony
    assert licz("24:35:00", None, "00:35", 1_000_000.0 + 875 * 60) == 875
    assert licz("12:00:00", None, "12:00", 1_000_000.0 + 5 * 60 + 30) == 5
    assert licz("12:00:00", 120,  "12:00", 1_000_000.0 + 5 * 60) == 7      # opóźnienie +2 min
    assert licz("12:00:00", None, "12:00", 1_000_000.0 - 30) == 0          # właśnie odjeżdża
    assert licz("12:00:00", None, "12:00", 1_000_000.0 - 61) == -1         # odjechał


# ── Wiek danych (znacznik nieaktualnych danych na tablicy) ─────────────────────

class _Zrodlo:
    def __init__(self, ts):
        self.last_success_ts = ts


def test_wiek_danych_oznacza_stare_zrodla_a_pomija_nigdy_niepobrane(main_mod, monkeypatch):
    teraz = 2_000_000.0
    monkeypatch.setattr(main_mod.time, "time", lambda: teraz)
    monkeypatch.setattr(main_mod, "weather",        _Zrodlo(teraz - 3 * 3600))   # > 2 h
    monkeypatch.setattr(main_mod, "calendar",       _Zrodlo(teraz - 3600))       # świeże
    monkeypatch.setattr(main_mod, "sports_data",    _Zrodlo(None))               # nigdy
    monkeypatch.setattr(main_mod, "waste_schedule", _Zrodlo(teraz - 15 * 86400)) # > 14 dni
    monkeypatch.setattr(main_mod, "gtfs_rt",        _Zrodlo(teraz - 60))
    wiek = main_mod._data_age()
    assert wiek["weather"]  == {"ts": teraz - 3 * 3600, "stale": True}
    assert wiek["calendar"]["stale"] is False
    assert wiek["sports"]   == {"ts": None, "stale": False}
    assert wiek["waste"]["stale"] is True
    assert wiek["transit"]["stale"] is False


# ── kiosk_ips: ograniczenie przełączania motywu i tablicy ──────────────────────

KIOSK = "192.168.1.50"
OBCY = "192.168.1.99"
BLEDNE_AUTH = {"Authorization": "Basic " + base64.b64encode(b"peka:zle").decode()}
GET_ENDPOINTY = ["/light", "/dark", "/set-theme?theme=light"]


def _kiosk(main_mod, adres, kiosk_ips="brak"):
    """Zapisz konfigurację (opcjonalnie z kiosk_ips), przeładuj cache i zwróć klienta z danym adresem."""
    cfg = {"config_password": "admin"}
    if kiosk_ips != "brak":
        cfg["kiosk_ips"] = kiosk_ips
    _zapisz("board_config.json", cfg)
    _zapisz("boards.json", _tablice(3))
    main_mod._load_active_board()
    main_mod._load_kiosk_ips()
    main_mod._current_theme = "dark"
    return TestClient(main_mod.app, client=(adres, 5000), follow_redirects=False)


def _zmiana_dozwolona(c, headers=None):
    """Wywołaj wszystkie cztery endpointy; zwróć listę kodów (3x GET, POST)."""
    kody = [c.get(u, headers=headers).status_code for u in GET_ENDPOINTY]
    kody.append(c.post("/api/active-board", json={"index": 1}, headers=headers).status_code)
    return kody


@pytest.mark.parametrize("ustawienie", ["brak", [], None])
def test_bez_kiosk_ips_endpointy_sa_otwarte_z_kazdego_adresu(main_mod, klient, ustawienie):
    c = _kiosk(main_mod, OBCY, ustawienie)
    assert _zmiana_dozwolona(c) == [302, 302, 200, 200]
    assert main_mod._active_board == 1


@pytest.mark.parametrize("adres", [KIOSK, "10.1.2.3", "127.0.0.1", "::1", "fd00::5", "::ffff:10.1.2.3"])
def test_adres_z_listy_cidr_i_loopback_sa_dozwolone(main_mod, klient, adres):
    c = _kiosk(main_mod, adres, [KIOSK, "10.1.0.0/16", "fd00::/8"])
    assert _zmiana_dozwolona(c) == [302, 302, 200, 200]


def test_poprawne_haslo_z_obcego_adresu_przechodzi(main_mod, klient):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    assert _zmiana_dozwolona(c, AUTH) == [302, 302, 200, 200]


@pytest.mark.parametrize("naglowki", [None, BLEDNE_AUTH])
def test_obcy_adres_bez_poprawnego_hasla_get_daje_401_z_wyzwaniem(main_mod, klient, naglowki):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    for u in GET_ENDPOINTY:
        r = c.get(u, headers=naglowki)
        assert r.status_code == 401, u
        assert r.headers["www-authenticate"].startswith("Basic")
    assert main_mod._current_theme == "dark"


@pytest.mark.parametrize("naglowki", [None, BLEDNE_AUTH])
def test_obcy_adres_bez_poprawnego_hasla_post_daje_403_bez_wyzwania(main_mod, klient, naglowki):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    r = c.post("/api/active-board", json={"index": 2}, headers=naglowki)
    assert r.status_code == 403
    assert "www-authenticate" not in r.headers
    assert "error" in r.json()
    assert main_mod._active_board == 0


def test_naglowek_x_forwarded_for_jest_ignorowany(main_mod, klient):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    r = c.post("/api/active-board", json={"index": 2}, headers={"X-Forwarded-For": KIOSK})
    assert r.status_code == 403


def test_bledne_wpisy_sa_pomijane_z_ostrzezeniem(main_mod, klient, caplog):
    with caplog.at_level("WARNING"):
        c = _kiosk(main_mod, KIOSK, ["to-nie-ip", 123, KIOSK])
    assert sum("to-nie-ip" in m for m in caplog.messages) == 1
    assert _zmiana_dozwolona(c) == [302, 302, 200, 200]
    assert _zmiana_dozwolona(TestClient(main_mod.app, client=(OBCY, 1), follow_redirects=False))[3] == 403


@pytest.mark.parametrize("zle", ["192.168.1.50", {"a": 1}, ["xyz"], [None], 5])
def test_kiosk_ips_bez_zadnego_poprawnego_wpisu_znaczy_brak_ograniczenia(main_mod, klient, caplog, zle):
    with caplog.at_level("WARNING"):
        c = _kiosk(main_mod, OBCY, zle)
    assert any("kiosk_ips" in m for m in caplog.messages)
    assert _zmiana_dozwolona(c) == [302, 302, 200, 200]


def test_zapis_ustawien_odrzuca_zly_wpis_i_nie_zmienia_pliku(main_mod, klient):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    przed = _stan_pliku("board_config.json")
    r = c.post("/api/board-settings", json={"kiosk_ips": [KIOSK, "xx.yy"]}, headers=AUTH)
    assert r.status_code == 400
    assert "xx.yy" in r.json()["error"]
    assert _stan_pliku("board_config.json") == przed
    r = c.post("/api/board-settings", json={"kiosk_ips": "192.168.1.1"}, headers=AUTH)
    assert r.status_code == 400
    assert _stan_pliku("board_config.json") == przed


def test_zapis_ustawien_przyjmuje_liste_i_dziala_od_razu(main_mod, klient):
    c = _kiosk(main_mod, OBCY, "brak")
    assert c.post("/api/active-board", json={"index": 1}).status_code == 200
    r = c.post("/api/board-settings", json={"kiosk_ips": [KIOSK, "10.0.0.0/8"]}, headers=AUTH)
    assert r.status_code == 200
    assert json.loads(Path("board_config.json").read_text(encoding="utf-8"))["kiosk_ips"] == [KIOSK, "10.0.0.0/8"]
    assert c.post("/api/active-board", json={"index": 2}).status_code == 403
    assert TestClient(main_mod.app, client=("10.9.9.9", 1)).post(
        "/api/active-board", json={"index": 2}).status_code == 200
    # pusta lista zdejmuje ograniczenie
    assert c.post("/api/board-settings", json={"kiosk_ips": []}, headers=AUTH).status_code == 200
    assert c.post("/api/active-board", json={"index": 0}).status_code == 200


def test_ustawienia_zawieraja_adres_klienta_i_liste_kiosku(main_mod, klient):
    c = _kiosk(main_mod, OBCY, [KIOSK])
    j = c.get("/api/board-settings", headers=AUTH).json()
    assert j["client_ip"] == OBCY
    assert j["kiosk_ips"] == [KIOSK]
    c = _kiosk(main_mod, OBCY, "brak")
    assert c.get("/api/board-settings", headers=AUTH).json()["kiosk_ips"] == []


# ── Przeładowanie kiosku po wdrożeniu: nagłówki cache i wersja ──────────────────

@pytest.fixture
def statyczne(tmp_path):
    """StaticFiles("static") jest względem katalogu roboczego, a test działa w pustym."""
    (tmp_path / "static").symlink_to(ROOT / "static")


@pytest.mark.parametrize("url", [
    "/static/app.js",
    "/static/style.css",
    "/static/vendor/fontawesome/fontawesome.css",
])
def test_js_i_css_dostaja_no_cache(klient, statyczne, url):
    r = klient.get(url)
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-cache"


def test_odpowiedz_304_tez_dostaje_no_cache(klient, statyczne):
    etag = klient.get("/static/app.js").headers["etag"]
    r = klient.get("/static/app.js", headers={"If-None-Match": etag})
    assert r.status_code == 304
    assert r.headers.get("cache-control") == "no-cache"


@pytest.mark.parametrize("url", ["/", "/config-page"])
def test_strony_html_dostaja_no_cache(main_mod, klient, monkeypatch, url):
    # szablony są względem katalogu roboczego, a test działa w pustym
    monkeypatch.setattr(main_mod.templates.env, "loader", jinja2.FileSystemLoader(str(ROOT / "templates")))
    r = klient.get(url, headers=AUTH)
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-cache"


def test_zdjecia_ikony_i_api_zostaja_bez_cache_control(klient, statyczne, biblioteka):
    for url in ("/api/photo/local/a.jpg", "/static/weather-icons/cloudy.svg", "/api/active-board"):
        r = klient.get(url)
        assert r.status_code == 200, url
        assert "cache-control" not in r.headers, url


def test_wersja_jest_stala_w_obrebie_procesu_i_nie_jest_zapamietywana(klient):
    r1 = klient.get("/api/version")
    r2 = klient.get("/api/version")
    assert r1.status_code == 200
    assert r1.headers["cache-control"] == "no-store"
    assert r1.json()["version"]
    assert r1.json() == r2.json()
