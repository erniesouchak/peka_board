"""Testy harmonogramu wywozów odpadów (waste_schedule.py)."""
import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from bs4 import BeautifulSoup

import waste_schedule
from waste_schedule import WasteSchedule


def _przypnij_date(monkeypatch, d: date):
    monkeypatch.setattr(waste_schedule, "_today", lambda: d)


def _html_tabeli(miesiace: dict[str, str], naglowek: str = "") -> str:
    """Minimalna tabela rejonu R I: {miesiąc rzymski: tekst dni zmieszanych}."""
    wiersze = "".join(f"<tr><td>{m}</td><td>{dni}</td><td></td><td></td><td></td><td></td><td></td></tr>"
                      for m, dni in miesiace.items())
    return (f"<html><body>{naglowek}<table><tr><td>R I</td><td>odpady zmieszane</td>"
            "<td>szkło</td><td>tworzywa sztuczne</td><td>papier</td>"
            "<td>wielko gabarytowe</td><td>zielone (bio)</td></tr>"
            f"{wiersze}</table></body></html>")


def _parsuj(html: str, rejon: str = "I") -> dict:
    return WasteSchedule()._parse(BeautifulSoup(html, "html.parser"), rejon)


# ── W1: rok z nagłówków strony ────────────────────────────────────────────────

def test_prawdziwa_strona_kwartaly_dostaja_rok_z_naglowka(monkeypatch, fixtures_dir):
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    html = (fixtures_dir / "kom_lub_harmonogram.html").read_text(encoding="utf-8")
    s = _parsuj(html)
    assert s["2027-01-11"] == ["zmieszane"]       # I kwartał 2027
    assert s["2027-02-12"] == ["szkło"]
    assert "zmieszane" in s["2026-12-14"]      # IV kwartał 2026
    assert "zmieszane" in s["2026-05-04"]
    assert "2026-01-11" not in s                   # stary błąd: styczeń w bieżącym roku


def test_rok_z_naglowka_wygrywa_z_data_dzisiejsza(monkeypatch):
    _przypnij_date(monkeypatch, date(2026, 6, 1))
    html = _html_tabeli({"I": "11"}, "<div><b>I kwartał 2031</b></div>")
    assert list(_parsuj(html)) == ["2031-01-11"]


# ── W1: brak roku na stronie → najbliższy dzisiejszej daty ────────────────────

def test_bez_roku_grudzien_styczen_to_przyszly_rok(monkeypatch):
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    s = _parsuj(_html_tabeli({"XII": "28", "I": "11"}))
    assert set(s) == {"2026-12-28", "2027-01-11"}


def test_bez_roku_poczatek_stycznia_grudzien_to_zeszly_rok(monkeypatch):
    _przypnij_date(monkeypatch, date(2027, 1, 4))
    s = _parsuj(_html_tabeli({"XII": "28", "I": "11"}))
    assert set(s) == {"2026-12-28", "2027-01-11"}


def test_bez_roku_w_srodku_roku_biezacy_rok(monkeypatch):
    _przypnij_date(monkeypatch, date(2026, 6, 15))
    s = _parsuj(_html_tabeli({"V": "4", "VI": "1", "VII": "13"}))
    assert set(s) == {"2026-05-04", "2026-06-01", "2026-07-13"}


# ── W2: etykieta daty ─────────────────────────────────────────────────────────

def test_etykieta_maj_tak_samo_jak_inne_miesiace():
    w = WasteSchedule()
    assert w._date_label(date(2026, 5, 6), date(2026, 5, 1)) == "śr. 6.05"
    assert "maja" not in w._date_label(date(2026, 5, 6), date(2026, 5, 1))
    assert w._date_label(date(2026, 5, 6), date(2026, 5, 6)) == "Dziś, 6.05"
    assert w._date_label(date(2026, 6, 6), date(2026, 6, 6)) == "Dziś, 6.06"


# ── W3: etykiety względne liczone przy każdym żądaniu ─────────────────────────

def test_etykiety_wzgledne_po_polnocy_bez_ponownego_pobrania(monkeypatch):
    w = WasteSchedule()
    w._schedule = {"2026-12-18": ["zmieszane"], "2026-12-19": ["papier"]}
    get = MagicMock(side_effect=AssertionError("nie wolno pobierać"))
    monkeypatch.setattr(waste_schedule.requests, "get", get)

    _przypnij_date(monkeypatch, date(2026, 12, 18))
    wynik = w.get_upcoming(days_ahead=3)
    assert [(x["date"], x["days_until"]) for x in wynik] == [("2026-12-18", 0), ("2026-12-19", 1)]
    assert wynik[0]["date_label"].startswith("Dziś")
    assert wynik[1]["date_label"].startswith("Jutro")

    _przypnij_date(monkeypatch, date(2026, 12, 19))   # po północy
    wynik = w.get_upcoming(days_ahead=3)
    assert [(x["date"], x["days_until"]) for x in wynik] == [("2026-12-19", 0)]
    assert wynik[0]["date_label"].startswith("Dziś")
    get.assert_not_called()


# ── Cache ─────────────────────────────────────────────────────────────────────

def test_stary_cache_bez_formatu_wymusza_ponowne_pobranie(monkeypatch, fixtures_dir):
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    Path("waste_cache.json").write_text(json.dumps({
        "loaded_at": "2026-12-17", "checked_at": "2026-12-17", "rejon": "V",
        "schedule": {"2026-01-11": ["zmieszane"]}}), encoding="utf-8")
    html = (fixtures_dir / "kom_lub_harmonogram.html").read_text(encoding="utf-8")
    odp = MagicMock(text=html)
    monkeypatch.setattr(waste_schedule.requests, "get", MagicMock(return_value=odp))
    w = WasteSchedule()
    w.ensure_loaded("I")
    assert "2026-01-11" not in w._schedule
    assert "2027-01-11" in w._schedule


# ── last_success_ts ───────────────────────────────────────────────────────────

def test_last_success_ts_po_pobraniu_i_po_bledzie(monkeypatch, fixtures_dir):
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    html = (fixtures_dir / "kom_lub_harmonogram.html").read_text(encoding="utf-8")
    monkeypatch.setattr(waste_schedule.requests, "get", MagicMock(return_value=MagicMock(text=html)))
    w = WasteSchedule()
    assert w.last_success_ts is None
    assert w._fetch_and_parse("I") is True
    ts = w.last_success_ts
    assert ts is not None
    monkeypatch.setattr(waste_schedule.requests, "get", MagicMock(side_effect=RuntimeError("x")))
    assert w._fetch_and_parse("I") is False
    assert w.last_success_ts == ts


def test_last_success_ts_z_cache_to_data_ostatniej_weryfikacji(monkeypatch):
    from datetime import datetime
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    Path("waste_cache.json").write_text(json.dumps({
        "loaded_at": "2026-11-01", "checked_at": "2026-12-15", "rejon": "V",
        "format": waste_schedule.CACHE_FORMAT,
        "schedule": {"2026-12-20": ["zmieszane"]}}), encoding="utf-8")
    w = WasteSchedule()
    w._load_cache("V")
    assert w.last_success_ts == datetime(2026, 12, 15).timestamp()


# ── Pozycje wywozu w API ──────────────────────────────────────────────────────

def test_pozycje_maja_rodzaj_z_dozwolonego_zbioru_i_nie_maja_koloru(monkeypatch):
    _przypnij_date(monkeypatch, date(2026, 12, 18))
    w = WasteSchedule()
    w._schedule = {"2026-12-18": ["zmieszane", "szkło", "tworzywa", "papier",
                                  "wielkogabarytowe", "bio", "nieznana"]}
    pozycje = w.get_upcoming(0)[0]["items"]
    assert len(pozycje) == 7
    dozwolone = {"zmieszane", "szklo", "tworzywa", "papier", "gabaryty", "bio", "inne"}
    for p in pozycje:
        assert p["kind"] in dozwolone
        assert "color" not in p
        assert set(p) == {"type", "icon", "kind", "label"}
    assert {p["type"]: p["kind"] for p in pozycje}["nieznana"] == "inne"
    assert {p["type"]: p["kind"] for p in pozycje}["wielkogabarytowe"] == "gabaryty"
    assert {p["type"]: p["kind"] for p in pozycje}["szkło"] == "szklo"
