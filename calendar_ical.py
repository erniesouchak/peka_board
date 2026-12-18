"""
calendar_ical.py – pobieranie i parsowanie kalendarza iCal

Obsługuje URL iCal z Google Calendar, iCloud itp. Wydarzenia cykliczne rozwija
biblioteka recurring-ical-events (RRULE, EXDATE, RDATE, RECURRENCE-ID).
Konfiguracja w board_config.json:
{
  "calendar": {
    "ical_url": "https://calendar.google.com/calendar/ical/..."
  }
}
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events
import requests

from fsutil import write_text_atomic

log = logging.getLogger(__name__)

BOARD_CONFIG_PATH = Path("board_config.json")
CACHE_PATH        = Path("calendar_cache.json")
CACHE_TTL         = 3600  # 1 godzina
RETRY_AFTER_FAIL  = 300   # 5 minut do ponowienia po nieudanym pobraniu

TZ_LOCAL = ZoneInfo("Europe/Warsaw")

# Najdalszy dzień, o który można zapytać get_upcoming() (main.py prosi o 30);
# do tylu dni naprzód rozwijamy wydarzenia cykliczne — nigdy bez ograniczenia
MAX_DAYS_AHEAD = 30


def _today() -> date:
    """Dzisiejsza data w Europe/Warsaw (jedno miejsce, łatwe do podmiany w testach)."""
    return datetime.now(TZ_LOCAL).date()

DAYS_PL   = ["Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela"]
MONTHS_PL = ["stycznia","lutego","marca","kwietnia","maja","czerwca",
             "lipca","sierpnia","września","października","listopada","grudnia"]


def _easter(year: int) -> date:
    """Wielkanoc wg algorytmu anonimowego Gregoirańskiego."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day   = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def is_polish_holiday(d: date) -> bool:
    """Zwraca True jeśli podana data to polskie święto ustawowo wolne od pracy."""
    # Stałe święta
    fixed = {(1, 1), (6, 1), (1, 5), (3, 5), (15, 8), (1, 11), (11, 11), (25, 12), (26, 12)}
    if (d.day, d.month) in fixed:
        return True
    # Wigilia (24.12) jest ustawowo wolna od pracy od 2025 r.
    if d.year >= 2025 and (d.day, d.month) == (24, 12):
        return True
    # Ruchome: Wielkanoc, Poniedziałek Wielkanocny, Zielone Świątki, Boże Ciało
    easter = _easter(d.year)
    moveable = {
        easter,
        easter + timedelta(days=1),   # Poniedziałek Wielkanocny
        easter + timedelta(days=49),  # Zielone Świątki (Niedziela)
        easter + timedelta(days=60),  # Boże Ciało
    }
    return d in moveable


class CalendarICal:
    def __init__(self):
        self._ical_urls: list[str] = []
        self._events: list[dict] = []
        self._last_fetch: float = 0.0
        self._configured = False
        self._urls_loaded = False  # czy konfiguracja była już wczytana (do wykrycia zmiany URL-i)
        self._src_ok_ts: dict[str, float] = {}   # znacznik źródła → czas jego ostatniego udanego pobrania
        self._loaded_ts: Optional[float] = None  # "ts" pliku cache, z którego pochodzą dane z poprzedniego procesu

    @staticmethod
    def _src_id(url: str) -> str:
        """Krótki znacznik źródła — nigdy sam URL (to sekret)."""
        return hashlib.sha1(url.encode()).hexdigest()[:8]

    @property
    def last_success_ts(self) -> Optional[float]:
        """Kiedy (Unix, s) pobrano najstarsze z aktualnie skonfigurowanych źródeł iCal.

        Liczy się najstarsze, bo to mówi, jak stare mogą być pokazywane wydarzenia
        (źródło, które padło, nadal pokazuje wydarzenia sprzed jego ostatniego
        sukcesu). Źródła bez żadnych danych pomijamy; None gdy żadne nie ma danych.
        Po restarcie plik cache zna tylko jeden czas ("ts"), więc źródła, które
        jeszcze nie pobrały się w tym procesie, dostają właśnie ten czas."""
        stamps = []
        for url in self._ical_urls:
            ts = self._src_ok_ts.get(self._src_id(url), self._loaded_ts)
            if ts is not None:
                stamps.append(ts)
        return min(stamps) if stamps else None

    def load_config(self):
        if not BOARD_CONFIG_PATH.exists():
            return
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            cal = cfg.get("calendar", {})
            # Obsługa pojedynczego URL lub listy
            url = cal.get("ical_url", "")
            urls = cal.get("ical_urls", [])
            if url:
                urls.append(url)
            # Podmień webcal:// na https://
            new_urls = [u.replace("webcal://", "https://") for u in urls if u]
            # Zmiana źródeł: wyrzuć stare wydarzenia i cache, żeby kolejne
            # zapytanie pobrało nowe. Zapis ustawień wywołuje to za każdym razem,
            # więc bez zmiany cache zostaje. Pierwsze wczytanie (start) nie czyści.
            if self._urls_loaded and new_urls != self._ical_urls:
                self._events = []
                self._last_fetch = 0.0
                self._src_ok_ts = {}
                self._loaded_ts = None
                try:
                    CACHE_PATH.unlink(missing_ok=True)
                except Exception:
                    pass
                log.info("Kalendarz: zmieniono źródła, cache wyczyszczony")
            self._ical_urls = new_urls
            self._urls_loaded = True
            self._configured = bool(self._ical_urls)
            if self._configured:
                log.info("Kalendarz iCal skonfigurowany: %d źródeł", len(self._ical_urls))
        except Exception as e:
            log.warning("Błąd odczytu konfiguracji kalendarza: %s", e)

    def ensure_fresh(self):
        if self._last_fetch and time.time() - self._last_fetch < CACHE_TTL:
            return
        # Spróbuj z cache
        if CACHE_PATH.exists():
            try:
                cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
                if time.time() - cached.get("ts", 0) < CACHE_TTL:
                    self._events = cached.get("events", [])
                    self._last_fetch = cached["ts"]
                    self._loaded_ts = cached["ts"]
                    return
            except Exception:
                pass
        self._fetch()

    def _fetch(self):
        if not self._configured:
            return
        # Poprzednie wydarzenia (pamięć lub plik) — na wypadek błędu pobierania
        prev = list(self._events)
        if not prev and CACHE_PATH.exists():
            try:
                stare = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
                prev = stare.get("events", [])
                if prev and self._loaded_ts is None:
                    self._loaded_ts = stare.get("ts")
            except Exception:
                prev = []
        all_events = []
        failed = set()  # znaczniki źródeł, które się nie pobrały
        succeeded = set()
        for url in self._ical_urls:
            # Krótki znacznik źródła — nigdy sam URL (to sekret)
            src = self._src_id(url)
            try:
                r = requests.get(url, timeout=15)
                r.raise_for_status()
                # bajty, nie r.text — biblioteka sama rozpoznaje UTF-8 (bez zgadywania kodowania)
                events = self._parse(r.content)
                for ev in events:
                    ev["src"] = src
                all_events.extend(events)
                succeeded.add(src)
                log.info("Kalendarz: pobrano %d wydarzeń z %s", len(events), url[:50])
            except Exception as e:
                failed.add(src)
                log.warning("Błąd pobierania kalendarza %s: %s", url[:50], e)
        if failed:
            # Wydarzenia ze źródeł, które padły, zostają z poprzedniego pobrania
            carried = [ev for ev in prev if ev.get("src") in failed]
            all_events.extend(carried)
            if len(failed) == len({self._src_id(u) for u in self._ical_urls}):
                # Wszystkie źródła padły — nie zapisuj pliku, ponów za RETRY_AFTER_FAIL
                log.warning("Kalendarz: wszystkie źródła niedostępne, zachowuję poprzednie dane (%d)",
                            len(prev))
                if prev:
                    self._events = prev
                self._last_fetch = time.time() - CACHE_TTL + RETRY_AFTER_FAIL
                return
        # Posortuj i usuń duplikaty: ten sam tytuł, ten sam start (data i godzina)
        # i ten sam znacznik całodniowości = to samo wydarzenie z dwóch źródeł
        seen = set()
        unique = []
        for ev in sorted(all_events, key=lambda e: e.get("start_dt", "")):
            key = (ev.get("summary"), ev.get("start_dt"), bool(ev.get("all_day")))
            if key not in seen:
                seen.add(key)
                unique.append(ev)
        self._events = unique
        self._last_fetch = time.time()
        for src in succeeded:
            self._src_ok_ts[src] = self._last_fetch
        try:
            write_text_atomic(CACHE_PATH, json.dumps({
                "ts":     self._last_fetch,
                "events": self._events,
            }, ensure_ascii=False))
        except Exception as e:
            log.warning("Kalendarz: błąd zapisu cache: %s", e)
        log.info("Kalendarz: łącznie %d wydarzeń", len(self._events))

    def _parse(self, ical_text: "str | bytes", today: Optional[date] = None) -> list[dict]:
        """Parsuj iCal i zwróć wydarzenia z okna [dziś, dziś + MAX_DAYS_AHEAD + 2 dni).

        Wydarzenia cykliczne (RRULE/RDATE/EXDATE/RECURRENCE-ID) są rozwijane do
        pojedynczych wystąpień tylko w tym oknie. Nieparsowalny feed rzuca wyjątek
        (źródło traktowane jak niedostępne); pojedyncze wadliwe wydarzenie jest pomijane."""
        today = today or _today()
        win_start = datetime.combine(today, datetime.min.time(), tzinfo=TZ_LOCAL)
        win_end   = win_start + timedelta(days=MAX_DAYS_AHEAD + 2)

        cal = icalendar.Calendar.from_ical(ical_text)
        query = recurring_ical_events.of(cal, skip_bad_series=True)

        events = []
        for comp in query.between(win_start, win_end):
            try:
                event = self._process_event(comp)
            except Exception as e:
                log.warning("Kalendarz: pominięto wadliwe wydarzenie: %s", e)
                continue
            if event:
                events.append(event)
        return sorted(events, key=lambda e: e.get("start_dt", ""))

    @staticmethod
    def _to_local(val) -> tuple[datetime, bool]:
        """date/datetime z biblioteki -> (naiwny datetime czasu warszawskiego, all_day).
        Dni całodzienne zostają bez zmian; czas pływający traktujemy jako lokalny."""
        if isinstance(val, datetime):
            if val.tzinfo is not None:
                val = val.astimezone(TZ_LOCAL).replace(tzinfo=None)
            return val, False
        return datetime.combine(val, datetime.min.time()), True

    def _process_event(self, comp) -> Optional[dict]:
        """Przetwórz wystąpienie wydarzenia z biblioteki na słownik wydarzenia."""
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            return None
        if comp.get("DTSTART") is None:
            return None

        summary = str(comp.get("SUMMARY", "") or "Bez tytułu").replace("\r", "").replace("\n", " ")

        start_dt, all_day = self._to_local(comp.start)
        end_dt = None
        # Biblioteka dolicza domyślny koniec; pokazujemy go tylko, gdy feed go podał
        if comp.get("DTEND") is not None or comp.get("DURATION") is not None:
            end_dt, _ = self._to_local(comp.end)

        return {
            "summary":  summary,
            "start_dt": start_dt.isoformat(),
            "end_dt":   end_dt.isoformat() if end_dt else None,
            "all_day":  all_day,
            "start_date": start_dt.date().isoformat(),
            "start_time": start_dt.strftime("%H:%M") if not all_day else None,
        }

    def get_upcoming(self, days_ahead: int = 14) -> list[dict]:
        """Zwróć nadchodzące wydarzenia z etykietami dat."""
        self.ensure_fresh()
        today = _today()
        days_ahead = min(days_ahead, MAX_DAYS_AHEAD)
        cutoff = today + timedelta(days=days_ahead)
        result = []

        for ev in self._events:
            try:
                start_date = date.fromisoformat(ev["start_date"])
            except Exception:
                continue

            if start_date > cutoff:
                continue

            diff = (start_date - today).days
            if diff == 0:
                date_label = "Dziś"
            elif diff == 1:
                date_label = "Jutro"
            elif diff < 0:
                # Wydarzenie trwające — sprawdź koniec
                if ev.get("end_dt"):
                    try:
                        end_date = date.fromisoformat(ev["end_dt"][:10])
                        if ev.get("all_day"):
                            end_date -= timedelta(days=1)  # DTEND całodniowych jest wyłączny
                        if end_date < today:
                            continue
                        date_label = "Trwa"
                    except Exception:
                        continue
                else:
                    continue
            else:
                day_name = DAYS_PL[start_date.weekday()]
                month    = MONTHS_PL[start_date.month - 1]
                date_label = f"{day_name} {start_date.day} {month}"

            # Dla wydarzeń wielodniowych dodaj datę końca
            if ev.get("all_day") and ev.get("end_dt"):
                try:
                    end_date = date.fromisoformat(ev["end_dt"][:10])
                    # iCal end date dla all-day jest exclusive (dzień po ostatnim)
                    end_date = end_date - timedelta(days=1)
                    if end_date > start_date:
                        end_day  = DAYS_PL[end_date.weekday()]
                        end_month = MONTHS_PL[end_date.month - 1]
                        end_label = f"{end_day} {end_date.day} {end_month}"
                        if diff == 0:
                            date_label = f"Dziś – {end_label}"
                        elif diff == 1:
                            date_label = f"Jutro – {end_label}"
                        elif diff < 0:
                            date_label = f"Trwa – {end_label}"
                        else:
                            date_label = f"{date_label} – {end_label}"
                except Exception:
                    pass

            result.append({
                **{k: v for k, v in ev.items() if k != "src"},  # znacznik źródła nie wychodzi do API
                "date_label": date_label,
                "days_until": diff,
                "is_holiday": is_polish_holiday(start_date),
            })

        return result[:20]  # max 20 wydarzeń

    @property
    def is_configured(self) -> bool:
        return self._configured
