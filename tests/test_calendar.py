import json
from datetime import date
from pathlib import Path

import pytest
import requests

import calendar_ical
from calendar_ical import CalendarICal

DZIS = date(2026, 10, 20)  # wtorek, tydzień przed zmianą czasu na zimowy (25.10)


def feed(*vevents: str) -> bytes:
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//test//PL\r\n"
            + "".join(v.strip() + "\r\n" for v in vevents)
            + "END:VCALENDAR\r\n").encode("utf-8")


def vev(uid: str, *linie: str) -> str:
    return "BEGIN:VEVENT\r\nUID:%s\r\n%s\r\nEND:VEVENT" % (uid, "\r\n".join(linie))


class Odp:
    def __init__(self, content=b"", status=200):
        self.content = content
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


@pytest.fixture(autouse=True)
def _dzis(monkeypatch):
    monkeypatch.setattr(calendar_ical, "_today", lambda: DZIS)


def kalendarz(monkeypatch, odpowiedzi: dict, urls=None) -> CalendarICal:
    """Kalendarz z podstawionym HTTP; odpowiedzi: url -> bajty / wyjątek / Odp."""
    urls = urls or list(odpowiedzi)

    def _get(url, timeout=None):
        o = odpowiedzi[url]
        if isinstance(o, Exception):
            raise o
        return o if isinstance(o, Odp) else Odp(o)

    monkeypatch.setattr(calendar_ical.requests, "get", _get)
    cal = CalendarICal()
    cal._ical_urls = list(urls)
    cal._configured = True
    return cal


def pobierz(monkeypatch, tresc: bytes, days_ahead=30):
    cal = kalendarz(monkeypatch, {"http://a": tresc})
    return cal.get_upcoming(days_ahead)


def test_tygodniowe_z_exdate_pomija_wykluczony_termin(monkeypatch):
    f = feed(vev("w", "DTSTART;TZID=Europe/Warsaw:20260106T180000",
                 "DTEND;TZID=Europe/Warsaw:20260106T190000",
                 "RRULE:FREQ=WEEKLY", "EXDATE;TZID=Europe/Warsaw:20261027T180000",
                 "SUMMARY:Basen"))
    daty = [e["start_date"] for e in pobierz(monkeypatch, f)]
    assert daty[:3] == ["2026-10-20", "2026-11-03", "2026-11-10"]
    assert "2026-10-27" not in daty


def test_recurrence_id_przesuwa_pojedyncze_wystapienie(monkeypatch):
    f = feed(
        vev("w", "DTSTART;TZID=Europe/Warsaw:20260106T180000",
            "DTEND;TZID=Europe/Warsaw:20260106T190000", "RRULE:FREQ=WEEKLY", "SUMMARY:Basen"),
        vev("w", "RECURRENCE-ID;TZID=Europe/Warsaw:20261027T180000",
            "DTSTART;TZID=Europe/Warsaw:20261028T200000",
            "DTEND;TZID=Europe/Warsaw:20261028T210000", "SUMMARY:Basen (przeniesiony)"),
    )
    ev = pobierz(monkeypatch, f)
    assert [(e["start_date"], e["start_time"], e["summary"]) for e in ev[:3]] == [
        ("2026-10-20", "18:00", "Basen"),
        ("2026-10-28", "20:00", "Basen (przeniesiony)"),
        ("2026-11-03", "18:00", "Basen"),
    ]


def test_odwolane_wystapienie_nie_jest_pokazane(monkeypatch):
    f = feed(
        vev("w", "DTSTART:20261020T150000Z", "RRULE:FREQ=WEEKLY;COUNT=3", "SUMMARY:Zebranie"),
        vev("w", "RECURRENCE-ID:20261027T150000Z", "DTSTART:20261027T150000Z",
            "STATUS:CANCELLED", "SUMMARY:Zebranie"),
    )
    assert [e["start_date"] for e in pobierz(monkeypatch, f)] == ["2026-10-20", "2026-11-03"]


def test_roczne_urodziny_sprzed_lat(monkeypatch):
    f = feed(vev("u", "DTSTART;VALUE=DATE:19900102", "RRULE:FREQ=YEARLY", "SUMMARY:Urodziny Ani"),
             vev("u2", "DTSTART;VALUE=DATE:20101105", "RRULE:FREQ=YEARLY", "SUMMARY:Urodziny Basi"))
    ev = pobierz(monkeypatch, f)
    assert len(ev) == 1  # styczniowe jest poza oknem 30 dni
    assert ev[0]["summary"] == "Urodziny Basi"
    assert ev[0]["all_day"] is True
    assert ev[0]["start_date"] == "2026-11-05"
    assert ev[0]["start_time"] is None
    assert ev[0]["days_until"] == 16


def test_strefa_new_york_i_utc_na_czas_warszawski(monkeypatch):
    f = feed(vev("ny", "DTSTART;TZID=America/New_York:20261021T090000",
                 "DTEND;TZID=America/New_York:20261021T100000", "SUMMARY:NY"),
             vev("utc", "DTSTART:20261021T080000Z", "DTEND:20261021T090000Z", "SUMMARY:UTC"))
    ev = {e["summary"]: e for e in pobierz(monkeypatch, f)}
    assert ev["NY"]["start_time"] == "15:00"    # EDT = UTC-4, Warszawa CEST = UTC+2
    assert ev["NY"]["start_dt"] == "2026-10-21T15:00:00"
    assert ev["UTC"]["start_time"] == "10:00"


def test_czas_plywajacy_traktowany_jako_warszawski(monkeypatch):
    plyw = feed(vev("p", "DTSTART:20261021T093000", "SUMMARY:Pływające"))
    assert pobierz(monkeypatch, plyw)[0]["start_time"] == "09:30"


def test_vtimezone_zdefiniowany_w_feedzie(monkeypatch, fixtures_dir):
    # strefa zdefiniowana we własnym VTIMEZONE (CEST +2, 12:00 -> 12:00)
    ev = pobierz(monkeypatch, (fixtures_dir / "vtimezone.ics").read_bytes())
    assert [(e["summary"], e["start_time"]) for e in ev] == [("Własna strefa", "12:00")]


def test_tygodniowe_18_00_zostaje_18_00_po_zmianie_czasu(monkeypatch):
    f = feed(vev("w", "DTSTART;TZID=Europe/Warsaw:20260106T180000",
                 "DTEND;TZID=Europe/Warsaw:20260106T190000", "RRULE:FREQ=WEEKLY", "SUMMARY:Basen"))
    ev = pobierz(monkeypatch, f)
    daty = {e["start_date"]: e["start_time"] for e in ev}
    assert daty["2026-10-20"] == "18:00"   # przed zmianą (25.10)
    assert daty["2026-10-27"] == "18:00"   # po zmianie
    assert daty["2026-11-03"] == "18:00"


def test_tygodniowe_utc_trzyma_czas_utc_a_nie_lokalny(monkeypatch):
    """Wydarzenie zapisane w UTC przesuwa się w czasie lokalnym — to poprawne."""
    f = feed(vev("w", "DTSTART:20260106T170000Z", "RRULE:FREQ=WEEKLY", "SUMMARY:UTC cyklicznie"))
    daty = {e["start_date"]: e["start_time"] for e in pobierz(monkeypatch, f)}
    assert daty["2026-10-20"] == "19:00"
    assert daty["2026-10-27"] == "18:00"


def test_wielodniowe_calodniowe_zachowuje_prezentacje(monkeypatch):
    f = feed(vev("m", "DTSTART;VALUE=DATE:20261022", "DTEND;VALUE=DATE:20261025", "SUMMARY:Wyjazd"))
    ev = pobierz(monkeypatch, f)
    assert len(ev) == 1
    assert ev[0]["all_day"] is True
    assert ev[0]["end_dt"] == "2026-10-25T00:00:00"
    assert ev[0]["date_label"] == "Czwartek 22 października – Sobota 24 października"


def test_trwajace_wielodniowe_ma_etykiete_trwa_a_zakonczone_znika(monkeypatch):
    f = feed(vev("t", "DTSTART;VALUE=DATE:20261018", "DTEND;VALUE=DATE:20261021", "SUMMARY:Trwa jeszcze"),
             vev("k", "DTSTART;VALUE=DATE:20261018", "DTEND;VALUE=DATE:20261020", "SUMMARY:Skończone wczoraj"))
    ev = pobierz(monkeypatch, f)
    assert [e["summary"] for e in ev] == ["Trwa jeszcze"]
    assert ev[0]["date_label"].startswith("Trwa – ")


def test_wydarzenie_calkowicie_w_przeszlosci_nie_wraca(monkeypatch):
    f = feed(vev("s", "DTSTART:20260301T100000Z", "DTEND:20260301T110000Z", "SUMMARY:Stare"),
             vev("n", "DTSTART:20261021T100000Z", "SUMMARY:Nowe"))
    assert [e["summary"] for e in pobierz(monkeypatch, f)] == ["Nowe"]


def test_to_samo_wydarzenie_z_dwoch_zrodel_raz_a_dwa_treningi_oba(monkeypatch):
    wsp = vev("wspolne", "DTSTART:20261021T100000Z", "SUMMARY:Rodzinny obiad")
    f1 = feed(wsp,
              vev("t1", "DTSTART;TZID=Europe/Warsaw:20261021T090000", "SUMMARY:Trening"),
              vev("t2", "DTSTART;TZID=Europe/Warsaw:20261021T170000", "SUMMARY:Trening"))
    f2 = feed(wsp)
    cal = kalendarz(monkeypatch, {"http://a": f1, "http://b": f2})
    ev = cal.get_upcoming()
    assert [(e["summary"], e["start_time"]) for e in ev] == [
        ("Trening", "09:00"), ("Rodzinny obiad", "12:00"), ("Trening", "17:00")]


def test_calodniowe_i_godzinowe_o_tym_samym_tytule_to_rozne_wydarzenia(monkeypatch):
    f = feed(vev("a", "DTSTART;VALUE=DATE:20261021", "SUMMARY:Dentysta"),
             vev("b", "DTSTART;TZID=Europe/Warsaw:20261021T000000", "SUMMARY:Dentysta"))
    assert len(pobierz(monkeypatch, f)) == 2


def test_padniete_zrodlo_zachowuje_swoje_poprzednie_wydarzenia(monkeypatch):
    a = feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:Z A"))
    b = feed(vev("b", "DTSTART:20261022T100000Z", "SUMMARY:Z B"))
    odp = {"http://a": a, "http://b": b}
    cal = kalendarz(monkeypatch, odp)
    assert [e["summary"] for e in cal.get_upcoming()] == ["Z A", "Z B"]

    odp["http://b"] = requests.ConnectionError("padło")
    cal._last_fetch = 0.0
    Path(calendar_ical.CACHE_PATH).unlink()
    odp["http://a"] = feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:Z A (nowe)"))
    assert [e["summary"] for e in cal.get_upcoming()] == ["Z A (nowe)", "Z B"]


def test_nieparsowalny_feed_nie_kasuje_wczesniejszych_wydarzen(monkeypatch, caplog):
    a = feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:Z A"))
    odp = {"http://a": a, "http://b": feed(vev("b", "DTSTART:20261022T100000Z", "SUMMARY:Z B"))}
    cal = kalendarz(monkeypatch, odp)
    assert len(cal.get_upcoming()) == 2

    odp["http://b"] = b"<html>to nie jest kalendarz</html>"
    cal._last_fetch = 0.0
    Path(calendar_ical.CACHE_PATH).unlink()
    with caplog.at_level("WARNING"):
        ev = cal.get_upcoming()
    assert [e["summary"] for e in ev] == ["Z A", "Z B"]
    assert "Błąd pobierania kalendarza" in caplog.text


def test_wszystkie_zrodla_pada_zachowuje_dane_i_ponawia_po_5_minutach(monkeypatch):
    odp = {"http://a": feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:Z A"))}
    cal = kalendarz(monkeypatch, odp)
    assert len(cal.get_upcoming()) == 1
    odp["http://a"] = Odp(status=500)
    cal._last_fetch = 0.0
    Path(calendar_ical.CACHE_PATH).unlink()
    assert len(cal.get_upcoming()) == 1
    assert not Path(calendar_ical.CACHE_PATH).exists()
    pozostalo = calendar_ical.CACHE_TTL - (__import__("time").time() - cal._last_fetch)
    assert 0 < pozostalo <= calendar_ical.RETRY_AFTER_FAIL


def test_wadliwe_wydarzenie_nie_psuje_reszty_feedu(monkeypatch):
    f = feed(vev("z", "DTSTART;TZID=Nie/Istnieje:20261021T100000", "SUMMARY:Zła strefa"),
             vev("b", "DTSTART:20261021T100000Z", "SUMMARY:Dobre"))
    assert "Dobre" in [e["summary"] for e in pobierz(monkeypatch, f)]


def test_cache_zawiera_tylko_okno_a_nie_cala_serie(monkeypatch):
    f = feed(vev("d", "DTSTART;VALUE=DATE:20000101", "RRULE:FREQ=DAILY", "SUMMARY:Codziennie"))
    cal = kalendarz(monkeypatch, {"http://a": f})
    cal.get_upcoming()
    zapis = json.loads(Path(calendar_ical.CACHE_PATH).read_text(encoding="utf-8"))
    daty = sorted(e["start_date"] for e in zapis["events"])
    assert daty[0] == "2026-10-20"
    assert daty[-1] == "2026-11-20"
    assert len(daty) == 32


def test_zmiana_url_czysci_cache_a_ten_sam_nie(monkeypatch):
    Path("board_config.json").write_text(
        json.dumps({"calendar": {"ical_urls": ["http://a"]}}), encoding="utf-8")
    cal = CalendarICal()
    cal.load_config()
    Path(calendar_ical.CACHE_PATH).write_text("{}", encoding="utf-8")
    cal.load_config()
    assert Path(calendar_ical.CACHE_PATH).exists()
    Path("board_config.json").write_text(
        json.dumps({"calendar": {"ical_urls": ["http://b"]}}), encoding="utf-8")
    cal.load_config()
    assert not Path(calendar_ical.CACHE_PATH).exists()


def test_swieta_w_tym_wigilia_od_2025(monkeypatch):
    assert calendar_ical.is_polish_holiday(date(2025, 12, 24))
    assert not calendar_ical.is_polish_holiday(date(2024, 12, 24))
    f = feed(vev("h", "DTSTART;VALUE=DATE:20261111", "SUMMARY:Coś"))
    assert pobierz(monkeypatch, f)[0]["is_holiday"] is True


# ── last_success_ts ───────────────────────────────────────────────────────────

def test_last_success_ts_najstarsze_zrodlo_i_awaria_nie_odswieza(monkeypatch):
    import time
    a = feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:Z A"))
    b = feed(vev("b", "DTSTART:20261022T100000Z", "SUMMARY:Z B"))
    odp = {"http://a": a, "http://b": b}
    cal = kalendarz(monkeypatch, odp)
    assert cal.last_success_ts is None
    cal.get_upcoming()
    t1 = cal.last_success_ts
    assert t1 is not None

    odp["http://b"] = requests.ConnectionError("padło")
    cal._last_fetch = 0.0
    Path(calendar_ical.CACHE_PATH).unlink()
    cal._src_ok_ts = {k: v - 1000 for k, v in cal._src_ok_ts.items()}   # „starsze” pobranie
    cal.get_upcoming()
    ts = cal.last_success_ts
    assert ts == t1 - 1000                   # B zostało na starym czasie
    assert cal._src_ok_ts[cal._src_id("http://a")] > ts


def test_last_success_ts_z_pliku_cache_to_czas_z_pliku(monkeypatch):
    import time
    cal = kalendarz(monkeypatch, {"http://a": feed()})
    ts = time.time() - 120
    Path(calendar_ical.CACHE_PATH).write_text(json.dumps(
        {"ts": ts, "events": []}), encoding="utf-8")
    cal.ensure_fresh()
    assert cal.last_success_ts == ts


def test_last_success_ts_zrodlo_bez_danych_jest_pomijane(monkeypatch):
    cal = kalendarz(monkeypatch, {"http://a": feed(vev("a", "DTSTART:20261021T100000Z", "SUMMARY:A")),
                                  "http://b": requests.ConnectionError("padło")})
    cal.get_upcoming()
    assert cal.last_success_ts == cal._src_ok_ts[cal._src_id("http://a")]
