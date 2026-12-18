"""Testy pogody (weather.py): dzień/noc oraz strefa czasowa lokalizacji."""
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import weather
from weather import Weather


def _godziny(dzien: str, n: int = 24):
    start = datetime.fromisoformat(dzien + "T00:00")
    return [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n)]


def _odpowiedz(dzien: str, wschod: str, zachod: str, offset: int = 3600,
               is_day=True, tz: str | None = "Europe/Warsaw") -> dict:
    """Odpowiedź Open-Meteo na 2 dni. is_day=True liczy z wschodu/zachodu."""
    czasy = _godziny(dzien, 48)
    dzien2 = czasy[24][:10]
    h = {
        "time": czasy,
        "temperature_2m": [float(i) for i in range(48)],
        "weather_code": [0] * 48,
        "precipitation_probability": [0] * 48,
    }
    if is_day is True:
        h["is_day"] = [1 if f"{t[:10]}T{wschod}" <= t < f"{t[:10]}T{zachod}" else 0 for t in czasy]
    elif is_day is not None:
        h["is_day"] = is_day
    odp = {
        "utc_offset_seconds": offset,
        "current": {"time": czasy[0], "temperature_2m": 1, "weather_code": 0},
        "hourly": h,
        "daily": {
            "time": [dzien, dzien2],
            "weather_code": [0, 0], "temperature_2m_max": [1, 1], "temperature_2m_min": [0, 0],
            "precipitation_sum": [0, 0], "precipitation_probability_max": [0, 0],
            "sunrise": [f"{dzien}T{wschod}", f"{dzien2}T{wschod}"],
            "sunset":  [f"{dzien}T{zachod}", f"{dzien2}T{zachod}"],
        },
    }
    if tz:
        odp["timezone"] = tz
    return odp


def _pogoda(dane: dict, utc_teraz: datetime, monkeypatch) -> Weather:
    """Weather z gotowymi danymi i przypiętym zegarem serwera (UTC)."""
    monkeypatch.setattr(weather, "_utcnow", lambda: utc_teraz)
    w = Weather()
    dane = dict(dane, ts=time.time(), lat=w._lat, lon=w._lon)
    w._data = dane
    w._last_fetch = dane["ts"]
    return w


UTC = timezone.utc


# ── P1: dzień/noc ─────────────────────────────────────────────────────────────

def test_godzinowa_ikona_nocna_o_16_30_w_grudniu(monkeypatch):
    # Grudzień w Lubniu: zachód ok. 15:50 → o 16:00 jest noc
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    w = _pogoda(dane, datetime(2026, 12, 18, 15, 30, tzinfo=UTC), monkeypatch)  # 16:30 lokalnie
    h = w.get_hourly(count=2)
    assert h[0]["time"] == "16:00"
    assert h[0]["icon"] == "night"


def test_godzinowa_ikona_dzienna_o_20_30_w_czerwcu(monkeypatch):
    dane = _odpowiedz("2026-06-18", "04:20", "21:00", offset=7200)
    w = _pogoda(dane, datetime(2026, 6, 18, 18, 30, tzinfo=UTC), monkeypatch)  # 20:30 lokalnie
    assert w.get_hourly(count=1)[0]["icon"] == "day"


def test_brak_is_day_godziny_z_wschodu_i_zachodu(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50", is_day=None)
    w = _pogoda(dane, datetime(2026, 12, 18, 15, 30, tzinfo=UTC), monkeypatch)
    assert w.get_hourly(count=1)[0]["icon"] == "night"       # 16:00 po zachodzie
    w2 = _pogoda(dane, datetime(2026, 12, 18, 9, 0, tzinfo=UTC), monkeypatch)
    assert w2.get_hourly(count=1)[0]["icon"] == "day"        # 10:00


def test_brak_is_day_i_wschodu_stala_pora_dnia(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50", is_day=None)
    del dane["daily"]["sunrise"], dane["daily"]["sunset"]
    w = _pogoda(dane, datetime(2026, 12, 18, 9, 0, tzinfo=UTC), monkeypatch)   # 10:00
    assert w.get_hourly(count=1)[0]["icon"] == "day"
    w = _pogoda(dane, datetime(2026, 12, 18, 21, 30, tzinfo=UTC), monkeypatch)  # 22:00
    assert w.get_hourly(count=1)[0]["icon"] == "night"


def test_aktualna_ikona_z_is_day_api(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    dane["current"]["is_day"] = 0
    w = _pogoda(dane, datetime(2026, 12, 18, 11, 0, tzinfo=UTC), monkeypatch)
    cur = w.get_current()
    assert cur["is_day"] is False and cur["icon"] == "night"


def test_aktualna_bez_is_day_liczona_z_wschodu_i_zachodu(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    dane["current"]["time"] = "2026-12-18T17:00"
    w = _pogoda(dane, datetime(2026, 12, 18, 16, 0, tzinfo=UTC), monkeypatch)
    assert w.get_current()["is_day"] is False


# ── P2: strefa lokalizacji ────────────────────────────────────────────────────

def test_zegar_serwera_utc_a_lokalizacja_ma_przesuniecie(monkeypatch):
    # Lokalizacja UTC+9 (bez pola timezone — tylko utc_offset_seconds);
    # serwer w UTC: 2026-12-18 20:10 UTC = 2026-12-19 05:10 lokalnie
    dane = _odpowiedz("2026-12-18", "06:50", "16:30", offset=9 * 3600, tz=None)
    w = _pogoda(dane, datetime(2026, 12, 18, 20, 10, tzinfo=UTC), monkeypatch)
    h = w.get_hourly(count=3)
    assert [x["time"] for x in h] == ["05:00", "06:00", "07:00"]
    assert [x["label"] for x in h] == ["Teraz", "Za godz.", "Za 2h"]


def test_strefa_z_pola_timezone_uwzglednia_czas_letni(monkeypatch):
    dane = _odpowiedz("2026-06-18", "04:20", "21:00", offset=7200)
    w = _pogoda(dane, datetime(2026, 6, 18, 12, 5, tzinfo=UTC), monkeypatch)   # 14:05 CEST
    assert w.get_hourly(count=1)[0]["time"] == "14:00"


def test_zapytanie_prosi_o_strefe_auto_i_pola_dnia(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    odp = MagicMock(); odp.json.return_value = dane
    get = MagicMock(return_value=odp)
    monkeypatch.setattr(weather.requests, "get", get)
    w = Weather()
    assert w._fetch() is True
    p = get.call_args.kwargs["params"]
    assert p["timezone"] == "auto"
    assert "is_day" in p["hourly"]
    assert "sunrise" in p["daily"] and "sunset" in p["daily"]


def test_stary_cache_bez_przesuniecia_jest_odrzucany(monkeypatch):
    w = Weather()
    Path("weather_cache.json").write_text(json.dumps({
        "ts": time.time() - 10, "lat": w._lat, "lon": w._lon,
        "current": {"weather_code": 0},
        "hourly": {"time": _godziny("2026-12-18"), "temperature_2m": [0] * 24,
                   "weather_code": [0] * 24, "precipitation_probability": [0] * 24},
        "daily": {"time": []}}), encoding="utf-8")
    monkeypatch.setattr(weather, "_utcnow", lambda: datetime(2026, 12, 18, 12, 0, tzinfo=UTC))
    get = MagicMock(side_effect=RuntimeError("brak sieci"))
    monkeypatch.setattr(weather.requests, "get", get)
    assert w._read_file_cache() is None
    w.ensure_fresh()                       # nie wolno się wywrócić
    assert w.get_hourly() == []            # i nie pokazuje błędnych godzin
    get.assert_called()                    # a próbuje pobrać świeże dane


def test_blad_pobierania_uzywa_przeterminowanego_cache_nowego_formatu(monkeypatch):
    w = Weather()
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    dane.update(ts=time.time() - 99999, lat=w._lat, lon=w._lon)
    Path("weather_cache.json").write_text(json.dumps(dane), encoding="utf-8")
    monkeypatch.setattr(weather, "_utcnow", lambda: datetime(2026, 12, 18, 11, 0, tzinfo=UTC))
    monkeypatch.setattr(weather.requests, "get", MagicMock(side_effect=RuntimeError("x")))
    w.ensure_fresh()
    assert w.get_hourly(count=1)[0]["time"] == "12:00"


# ── last_success_ts ───────────────────────────────────────────────────────────

def test_last_success_ts_z_pliku_cache_to_pierwotny_czas_pobrania():
    w = Weather()
    assert w.last_success_ts is None
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    dane.update(ts=time.time() - 600, lat=w._lat, lon=w._lon)
    Path("weather_cache.json").write_text(json.dumps(dane), encoding="utf-8")
    w.ensure_fresh()
    assert w.last_success_ts == dane["ts"]


def test_last_success_ts_po_pobraniu_i_bledzie(monkeypatch):
    dane = _odpowiedz("2026-12-18", "07:40", "15:50")
    odp = MagicMock(); odp.json.return_value = dane
    monkeypatch.setattr(weather.requests, "get", MagicMock(return_value=odp))
    w = Weather()
    przed = time.time()
    assert w._fetch() is True
    ts = w.last_success_ts
    assert przed <= ts <= time.time()
    monkeypatch.setattr(weather.requests, "get", MagicMock(side_effect=RuntimeError("x")))
    assert w._fetch() is False
    assert w.last_success_ts == ts
