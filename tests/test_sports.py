"""Testy modułu sports: mecze piłkarskie (zapytania miesięczne), tabela,
cache i konfiguracja, podpowiedzi drużyn."""
import json
from datetime import datetime, timezone

import pytest

import sports
from sports import Sports

LIGA = "eng.2"
DRUZYNA = "Sheffield United"


# ── Narzędzia ────────────────────────────────────────────────────────────────

def _ts(rok, mies, dzien, godz=12, minuta=0):
    """Epoch dla czasu UTC (data meczów w ESPN jest w UTC)."""
    return datetime(rok, mies, dzien, godz, minuta, tzinfo=timezone.utc).timestamp()


class Zegar:
    def __init__(self, ts):
        self.ts = ts

    def __call__(self):
        return self.ts

    def idz(self, sekundy):
        self.ts += sekundy


@pytest.fixture
def zegar(monkeypatch):
    z = Zegar(_ts(2026, 12, 16))
    monkeypatch.setattr(sports, "_teraz_ts", z)
    monkeypatch.setattr(sports.time, "time", z)
    return z


def _wydarzenie(data_iso, stan, nasz="Sheffield United", rywal="Burnley",
                wynik=("1", "0"), dom=True):
    """Minimalne wydarzenie w kształcie odpowiedzi scoreboard ESPN."""
    def druzyna(nazwa, wyn, ha):
        return {"team": {"displayName": nazwa, "abbreviation": nazwa[:3].upper(), "id": nazwa[:3]},
                "score": wyn, "homeAway": ha}
    return {
        "date": data_iso, "name": f"{nasz} v {rywal}",
        "status": {"type": {"state": stan, "shortDetail": "FT"}},
        "competitions": [{"competitors": [
            druzyna(nasz, wynik[0], "home" if dom else "away"),
            druzyna(rywal, wynik[1], "away" if dom else "home"),
        ], "details": []}],
    }


def _miesiac(*wydarzenia):
    return {"events": list(wydarzenia)}


PRZESZLY = _wydarzenie("2026-12-10T15:00Z", "post")
PRZYSZLY = _wydarzenie("2026-12-26T15:00Z", "pre", wynik=("", ""))


class FalszywyEspn:
    """Podstawia Sports._espn_get: zapisuje adresy, odpowiedzi z mapy końcówka URL → dane."""

    def __init__(self, monkeypatch, odpowiedzi=None):
        self.odpowiedzi = odpowiedzi or {}
        self.adresy = []
        monkeypatch.setattr(Sports, "_espn_get", lambda _self, url: self._get(url))

    def _get(self, url):
        self.adresy.append(url)
        for koncowka, dane in self.odpowiedzi.items():
            if url.endswith(koncowka):
                return dane(url) if callable(dane) else dane
        return {"events": []}


def _sports(monkeypatch, druzyna=DRUZYNA, liga=LIGA):
    s = Sports()
    s._soccer = [{"league": liga, "team": druzyna, "name": "Championship"}]
    s._configured = True
    return s


# ── Zmiana 1: mecze piłkarskie ───────────────────────────────────────────────

def test_adres_uzywa_miesiaca_i_nigdy_zakresu(monkeypatch, zegar, fixtures_dir):
    fixture = json.loads((fixtures_dir / "espn_scoreboard_miesiac.json").read_text(encoding="utf-8"))
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": fixture})
    wynik = _sports(monkeypatch).get_scores()
    assert espn.adresy == [f"{sports.ESPN_SOC_SCO.format(league=LIGA)}?dates=202612"]
    assert not any("-" in u.split("dates=")[1] for u in espn.adresy)
    gry = wynik[LIGA]
    assert gry["last"]["status"] == "post" and gry["last"]["opp"]
    assert gry["next"]["status"] == "pre"


def test_poprzedni_miesiac_tylko_gdy_brak_last(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, PRZYSZLY)})
    _sports(monkeypatch).get_scores()
    assert len(espn.adresy) == 1

    espn.adresy.clear()
    espn.odpowiedzi = {"?dates=202612": _miesiac(PRZYSZLY),
                       "?dates=202611": _miesiac(_wydarzenie("2026-11-28T15:00Z", "post"))}
    wynik = _sports(monkeypatch).get_scores()
    assert [u[-6:] for u in espn.adresy] == ["202612", "202611"]
    assert wynik[LIGA]["last"]["date"].startswith("2026-11-28")
    assert wynik[LIGA]["next"]["date"].startswith("2026-12-26")


def test_nastepny_miesiac_tylko_gdy_brak_next(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY),
                                      "?dates=202701": _miesiac(_wydarzenie("2027-01-03T15:00Z", "pre"))})
    wynik = _sports(monkeypatch).get_scores()
    assert [u[-6:] for u in espn.adresy] == ["202612", "202701"]
    assert wynik[LIGA]["next"]["date"].startswith("2027-01-03")
    assert wynik[LIGA]["last"]["date"].startswith("2026-12-10")


def test_granica_roku_styczen_cofa_sie_do_grudnia(monkeypatch, zegar):
    zegar.ts = _ts(2027, 1, 5)
    espn = FalszywyEspn(monkeypatch, {"?dates=202701": _miesiac(),
                                      "?dates=202612": _miesiac(PRZESZLY),
                                      "?dates=202702": _miesiac(PRZYSZLY)})
    wynik = _sports(monkeypatch).get_scores()
    assert [u[-6:] for u in espn.adresy] == ["202701", "202612", "202702"]
    assert wynik[LIGA]["last"] and wynik[LIGA]["next"]


def test_maksymalnie_trzy_zapytania_na_lige(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {})
    wynik = _sports(monkeypatch).get_scores()
    assert len(espn.adresy) == 3
    assert wynik[LIGA] == {"last": None, "next": None}


def test_awaria_biezacego_miesiaca_daje_none_i_zachowuje_poprzednia_wartosc(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, PRZYSZLY)})
    s = _sports(monkeypatch)
    pierwszy = s.get_scores()
    assert pierwszy[LIGA]["last"]

    zegar.idz(3600)  # cache wygasł
    espn.odpowiedzi = {"?dates=202612": lambda url: None}
    espn.adresy.clear()
    drugi = s.get_scores()
    assert len(espn.adresy) == 1               # bez prób poprzedniego/następnego miesiąca
    assert drugi[LIGA] == pierwszy[LIGA]       # poprzednia wartość przetrwała


def test_surowy_wynik_ligi_przy_awarii_to_none(monkeypatch, zegar):
    FalszywyEspn(monkeypatch, {"?dates=202612": lambda url: None})
    s = _sports(monkeypatch)
    assert s._soccer_scores(LIGA, DRUZYNA, zegar()) is None


def test_awaria_tylko_poprzedniego_miesiaca_nie_gubi_biezacego(monkeypatch, zegar):
    FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZYSZLY),
                               "?dates=202611": lambda url: None})
    wynik = _sports(monkeypatch).get_scores()
    assert wynik[LIGA]["next"]["date"].startswith("2026-12-26")
    assert wynik[LIGA]["last"] is None


def test_po_nieudanym_pobraniu_ponowienie_nie_czesciej_niz_co_2_minuty(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": lambda url: None})
    s = _sports(monkeypatch)
    assert s._soccer_scores(LIGA, DRUZYNA, zegar()) is None
    assert len(espn.adresy) == 1
    zegar.idz(60)
    assert s._soccer_scores(LIGA, DRUZYNA, zegar()) is None
    assert len(espn.adresy) == 1
    zegar.idz(61)
    s._soccer_scores(LIGA, DRUZYNA, zegar())
    assert len(espn.adresy) == 2


def test_dlugi_cache_poza_oknem_meczu(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, PRZYSZLY)})
    s = _sports(monkeypatch)
    s.get_scores()
    assert len(espn.adresy) == 1
    zegar.idz(10 * 60)       # globalny cache (2 min) wygasł, soccer jeszcze nie
    s.get_scores()
    assert len(espn.adresy) == 1
    zegar.idz(21 * 60)       # razem 31 min > SOCCER_CACHE_TTL_DLUGI
    s.get_scores()
    assert len(espn.adresy) == 2


def test_krotki_cache_w_oknie_meczu(monkeypatch, zegar):
    zegar.ts = _ts(2026, 12, 18, 19, 50)  # 10 min przed pierwszym gwizdkiem 20:00
    mecz = _wydarzenie("2026-12-18T20:00Z", "pre", wynik=("", ""))
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, mecz)})
    s = _sports(monkeypatch)
    s.get_scores()
    zegar.idz(60)
    s.get_scores()
    assert len(espn.adresy) == 1
    zegar.idz(3 * 60)        # > 2 min — w oknie meczu odświeżamy
    s.get_scores()
    assert len(espn.adresy) == 2


def test_mecz_w_trakcie_to_okno_meczu(monkeypatch, zegar):
    zegar.ts = _ts(2026, 12, 18, 21, 0)
    live = _wydarzenie("2026-12-18T20:00Z", "in", wynik=("1", "1"))
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, live)})
    s = _sports(monkeypatch)
    s.get_scores()
    zegar.idz(130)
    s.get_scores()
    assert len(espn.adresy) == 2


def test_cache_wygasa_gdy_zaczyna_sie_okno_meczu(monkeypatch, zegar):
    # Gwizdek o 20:00, okno otwiera się o 19:45. Pobranie o 19:40 nie może
    # trzymać wyniku 30 minut — ma wygasnąć o 19:45.
    zegar.ts = _ts(2026, 12, 18, 19, 40)
    mecz = _wydarzenie("2026-12-18T20:00Z", "pre", wynik=("", ""))
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, mecz)})
    s = _sports(monkeypatch)
    s.get_scores()
    zegar.idz(6 * 60)        # 19:46 — okno już otwarte
    s.get_scores()
    assert len(espn.adresy) == 2


def test_zakonczony_mecz_poza_oknem_wraca_do_dlugiego_cache(monkeypatch, zegar):
    zegar.ts = _ts(2026, 12, 18, 21, 0)
    # spotkanie sprzed 1 h, ale już "post" — nie jest oknem meczu
    zakonczony = _wydarzenie("2026-12-18T20:00Z", "post")
    espn = FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(zakonczony, PRZYSZLY)})
    s = _sports(monkeypatch)
    s.get_scores()
    zegar.idz(10 * 60)
    s.get_scores()
    assert len(espn.adresy) == 1


def test_gra_ma_pole_z_czasem_rozpoczecia(monkeypatch, zegar):
    FalszywyEspn(monkeypatch, {"?dates=202612": _miesiac(PRZESZLY, PRZYSZLY)})
    gra = _sports(monkeypatch).get_scores()[LIGA]["next"]
    assert gra["ts"] == _ts(2026, 12, 26, 15, 0)


# ── Zmiana 2: tabela — "nie znaleziono" a awaria ────────────────────────────

def _tabela(*druzyny):
    return {"children": [{"standings": {"entries": [
        {"team": {"displayName": n}, "stats": [{"name": "rank", "value": 3},
                                               {"name": "points", "value": 40}]}
        for n in druzyny]}}]}


def test_tabela_znaleziona_drużyna(monkeypatch):
    FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton")})
    wynik = _sports(monkeypatch)._fetch_soccer(LIGA, "Southampton", "Championship")
    assert wynik["rank"] == 3 and not wynik.get("not_found")


def test_tabela_brak_druzyny_to_wpis_not_found_i_ostrzezenie(monkeypatch, caplog):
    FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton")})
    with caplog.at_level("WARNING"):
        wynik = _sports(monkeypatch)._fetch_soccer(LIGA, "Southamptn", "Championship")
    assert wynik["not_found"] is True
    assert wynik["team"] == "Southamptn" and wynik["league"] == "Championship"
    ostrzezenia = [r for r in caplog.records if "Southamptn" in r.getMessage() and LIGA in r.getMessage()]
    assert len(ostrzezenia) == 1


def test_tabela_awaria_transportu_to_none(monkeypatch):
    FalszywyEspn(monkeypatch, {"/standings": lambda url: None})
    assert _sports(monkeypatch)._fetch_soccer(LIGA, "Southampton", "Championship") is None


def test_literowka_nie_zachowuje_starego_wiersza(monkeypatch):
    """not_found jest świeżą odpowiedzią — nie uruchamia przenoszenia starego wpisu."""
    FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton")})
    s = _sports(monkeypatch, druzyna="Southamptn")
    s._cache = {"soccer": [{"league_key": LIGA, "team": "Southampton", "rank": 1}]}
    s._fetch_all()
    assert s._cache["soccer"][0]["not_found"] is True
    assert s._cache["soccer"][0]["league_key"] == LIGA


# ── Zmiana 3: load_config nie czyści cache bez zmiany ustawień ──────────────

def _zapisz_config(sekcja_sports, **inne):
    cfg = {"sports": sekcja_sports, **inne}
    sports.BOARD_CONFIG_PATH.write_text(json.dumps(cfg), encoding="utf-8")


SPORT_A = {"soccer": [{"league": LIGA, "team": "Southampton", "name": "Championship"}]}
SPORT_B = {"soccer": [{"league": LIGA, "team": "Leeds", "name": "Championship"}]}


def _s_z_cache(monkeypatch):
    FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton", "Leeds")})
    s = Sports()
    s.load_config()
    s.ensure_fresh()
    assert s._cache["soccer"] and sports.CACHE_PATH.exists()
    return s


def test_zapis_ustawien_bez_zmian_sportu_zachowuje_cache(monkeypatch):
    _zapisz_config(SPORT_A, photos={"interval": 10})
    s = _s_z_cache(monkeypatch)
    s._scores_cache = {"x": 1}
    s._soccer_cache[("a", "b")] = {"result": None, "ts": 1.0, "ttl": 1.0}
    _zapisz_config(SPORT_A, photos={"interval": 20})
    s.load_config()
    assert s._cache["soccer"]
    assert sports.CACHE_PATH.exists()
    assert s._scores_cache == {"x": 1}
    assert s._soccer_cache


def test_zmiana_konfiguracji_sportu_czysci_wszystkie_cache(monkeypatch):
    _zapisz_config(SPORT_A)
    s = _s_z_cache(monkeypatch)
    s._scores_cache = {"x": 1}
    s._soccer_cache[("a", "b")] = {"result": None, "ts": 1.0, "ttl": 1.0}
    _zapisz_config(SPORT_B)
    s.load_config()
    assert s._cache == {}
    assert s._scores_cache == {}
    assert s._soccer_cache == {}
    assert not sports.CACHE_PATH.exists()


def test_restart_z_ta_sama_konfiguracja_uzywa_pliku_cache(monkeypatch):
    _zapisz_config(SPORT_A)
    _s_z_cache(monkeypatch)
    espn = FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton")})
    nowy = Sports()
    nowy.load_config()
    assert sports.CACHE_PATH.exists()          # load_config go nie usunął
    nowy.ensure_fresh()
    assert espn.adresy == []                   # obsłużone z pliku
    assert nowy._cache["soccer"][0]["team"] == "Southampton"


def test_restart_z_inna_konfiguracja_ignoruje_plik_cache(monkeypatch):
    _zapisz_config(SPORT_A)
    _s_z_cache(monkeypatch)
    _zapisz_config(SPORT_B)                    # zmiana, gdy aplikacja nie działała
    espn = FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton", "Leeds")})
    nowy = Sports()
    nowy.load_config()
    nowy.ensure_fresh()
    assert len(espn.adresy) == 1
    assert nowy._cache["soccer"][0]["team"] == "Leeds"


def test_zmiana_pola_enabled_nie_czysci_cache(monkeypatch):
    _zapisz_config(SPORT_A)
    s = _s_z_cache(monkeypatch)
    _zapisz_config({**SPORT_A, "enabled": False})
    s.load_config()
    assert s._cache["soccer"] and s.is_disabled


# ── Zmiana 4: cache podpowiedzi ──────────────────────────────────────────────

def test_podpowiedzi_druzyn_sa_cache_owane_24h(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"/standings": _tabela("Leeds", "Burnley")})
    s = Sports()
    a = s.get_team_suggestions("soccer", LIGA)
    b = s.get_team_suggestions("soccer", LIGA)
    assert a == b == [{"name": "Burnley"}, {"name": "Leeds"}]
    assert len(espn.adresy) == 1
    s.get_team_suggestions("soccer", "ned.2")      # inny klucz — nowe zapytanie
    assert len(espn.adresy) == 2
    zegar.idz(sports.LEAGUES_CACHE_TTL + 1)
    s.get_team_suggestions("soccer", LIGA)
    assert len(espn.adresy) == 3


def test_podpowiedzi_nie_cache_uja_bledow(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"/standings": lambda url: None})
    s = Sports()
    assert s.get_team_suggestions("soccer", LIGA) == []
    assert s.get_team_suggestions("soccer", LIGA) == []
    assert len(espn.adresy) == 2
    espn.odpowiedzi = {"/standings": _tabela("Leeds")}
    assert s.get_team_suggestions("soccer", LIGA) == [{"name": "Leeds"}]


def test_podpowiedzi_nfl_cache(monkeypatch, zegar):
    nfl = {"children": [{"children": [{"name": "NFC West", "standings": {"entries": [
        {"team": {"displayName": "Seattle Seahawks"}}]}}]}]}
    espn = FalszywyEspn(monkeypatch, {"level=3": nfl})
    s = Sports()
    s.get_team_suggestions("nfl")
    assert s.get_team_suggestions("nfl") == [{"name": "Seattle Seahawks", "division": "NFC West"}]
    assert len(espn.adresy) == 1


def test_nazwa_ligi_soccer_cache(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"/standings": {"name": "Championship"}})
    s = Sports()
    assert s.get_soccer_league_name(LIGA) == "Championship"
    assert s.get_soccer_league_name(LIGA) == "Championship"
    assert len(espn.adresy) == 1


def test_nazwa_ligi_soccer_blad_to_none_i_bez_cache(monkeypatch, zegar):
    espn = FalszywyEspn(monkeypatch, {"/standings": lambda url: None})
    s = Sports()
    assert s.get_soccer_league_name(LIGA) is None
    assert s.get_soccer_league_name(LIGA) is None
    assert len(espn.adresy) == 2


# ── last_success_ts ───────────────────────────────────────────────────────────

def test_last_success_ts_najstarsza_liga_i_awaria_nie_odswieza(monkeypatch, zegar):
    FalszywyEspn(monkeypatch, {"/standings": _tabela("Southampton")})
    s = Sports()
    s._soccer = [{"league": "eng.2", "team": "Southampton", "name": "A"},
                 {"league": "eng.1", "team": "Southampton", "name": "B"}]
    s._configured = True
    assert s.last_success_ts is None
    s._fetch_all()
    t1 = zegar.ts
    assert s.last_success_ts == t1

    # liga eng.1 pada — jej wpis zostaje, a czas to czas sprzed awarii
    FalszywyEspn(monkeypatch, {"eng.1/standings": lambda url: None,
                               "/standings": _tabela("Southampton")})
    zegar.idz(4000)
    s._fetch_all()
    assert s._src_ok_ts["soccer:eng.2"] == zegar.ts
    assert s.last_success_ts == t1


def test_last_success_ts_po_restarcie_to_czas_z_pliku(monkeypatch, zegar):
    _zapisz_config(SPORT_A)
    _s_z_cache(monkeypatch)
    t0 = zegar.ts
    zegar.idz(600)
    nowy = Sports()
    nowy.load_config()
    assert nowy.last_success_ts is None      # zanim cokolwiek wczytano
    nowy.ensure_fresh()
    assert nowy.last_success_ts == t0


def test_last_success_ts_none_gdy_zimny_start_i_awaria(monkeypatch, zegar):
    FalszywyEspn(monkeypatch, {"/standings": lambda url: None})
    s = _sports(monkeypatch)
    s._fetch_all()
    assert s.last_success_ts is None
