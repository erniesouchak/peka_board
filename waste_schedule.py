"""
waste_schedule.py – harmonogram wywozu odpadów KOM-LUB Luboń

Pobiera i parsuje harmonogram z kom-lub.com.pl dla zabudowy jednorodzinnej.
Dane są aktualizowane kwartalnie — plik cache jest ważny 80 dni.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup

from fsutil import write_text_atomic

log = logging.getLogger(__name__)

SCHEDULE_URL   = "https://kom-lub.com.pl/aktualny-harmonogram-wywozow/"
CACHE_PATH     = Path("waste_cache.json")
CACHE_TTL_DAYS = 80
CHECK_INTERVAL_DAYS = 7   # jak często sprawdzać źródło pod kątem korekt
RETRY_AFTER_FAIL = 3600   # sekund przerwy po nieudanym pobraniu (ensure_loaded)
CACHE_FORMAT   = 2        # 2 = daty z poprawnym rokiem (wg nagłówków „kwartał RRRR”)

# Nagłówek tabeli na stronie: „Harmonogram wywozów … I kwartał 2027 …”
QUARTER_RE = re.compile(r"([IV]+)\s+kwarta[łl]\s+(20\d\d)", re.IGNORECASE)

# Mapowanie nagłówków kolumn → typ odpadu
WASTE_TYPES = {
    "odpady zmieszane":          "zmieszane",
    "szkło":                     "szkło",
    "tworzywa sztuczne":         "tworzywa",
    "papier":                    "papier",
    "wielko gabarytowe":         "wielkogabarytowe",
    "zielone (bio)":             "bio",
}

# Mapowanie nazw miesięcy PL → numer
MONTHS_PL = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6,
    "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12,
}

# Ikony dla typów odpadów: (ikona Font Awesome, rodzaj). Kolor ikony wybiera
# frontend z tokenów motywu (--waste-<rodzaj>), żeby pasował do jasnego i ciemnego.
WASTE_ICONS = {
    "zmieszane":        ("fa-trash",        "zmieszane"),
    "szkło":            ("fa-wine-bottle",  "szklo"),
    "tworzywa":         ("fa-recycle",      "tworzywa"),
    "papier":           ("fa-newspaper",    "papier"),
    "wielkogabarytowe": ("fa-couch",        "gabaryty"),
    "bio":              ("fa-leaf",         "bio"),
}
WASTE_FALLBACK = ("fa-recycle", "inne")


def _today() -> date:
    """Dzisiejsza data (osobna funkcja, żeby testy mogły ją przypiąć)."""
    return date.today()


def _nearest_year(month: int, today: date) -> int:
    """
    Rok, który stawia środek danego miesiąca najbliżej dzisiejszej daty.
    Używane gdy strona nie podaje roku: w grudniu kolumna „I” to styczeń
    następnego roku, w styczniu kolumna „XII” to grudzień poprzedniego.
    """
    return min((today.year - 1, today.year, today.year + 1),
               key=lambda y: abs((date(y, month, 15) - today).days))


class WasteSchedule:
    def __init__(self):
        self._schedule: dict = {}   # date_str → [waste_type, ...]
        self._loaded = False
        self._loaded_at: Optional[date] = None   # ostatnia zmiana danych
        self._checked_at: Optional[date] = None  # ostatnia weryfikacja ze źródłem
        self._next_attempt_ts: float = 0.0       # nie pobieraj przed tym czasem (po błędzie)
        self._last_ok_ts: Optional[float] = None # ostatnia udana weryfikacja ze źródłem

    @property
    def last_success_ts(self) -> Optional[float]:
        """Kiedy (Unix, s) ostatnio udało się pobrać i sparsować stronę harmonogramu.

        Plik cache zapisuje tylko datę ("checked_at"), więc po restarcie to
        północ (czasu lokalnego) tego dnia — z dokładnością do doby; po
        pierwszym udanym pobraniu w tym procesie dokładny czas. None gdy brak danych."""
        return self._last_ok_ts

    def ensure_loaded(self, rejon: str = "V"):
        """Załaduj dane jeśli brak lub cache starszy niż 80 dni; co 7 dni sprawdź źródło."""
        today = _today()

        if not (self._loaded and self._loaded_at):
            self._load_cache(rejon)

        if self._loaded and self._loaded_at:
            if (today - self._loaded_at).days >= CACHE_TTL_DAYS:
                self._try_fetch(rejon)
            elif (today - (self._checked_at or self._loaded_at)).days >= CHECK_INTERVAL_DAYS:
                self._try_fetch(rejon)
            return

        log.info("Pobieram harmonogram wywozów dla rejonu %s…", rejon)
        self._try_fetch(rejon)

    def _try_fetch(self, rejon: str) -> None:
        """Pobierz ze źródła, chyba że trwa przerwa po poprzednim błędzie."""
        if time.time() < self._next_attempt_ts:
            return
        if not self._fetch_and_parse(rejon):
            self._next_attempt_ts = time.time() + RETRY_AFTER_FAIL

    def _load_cache(self, rejon: str):
        if not CACHE_PATH.exists():
            return
        try:
            data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            loaded_at = datetime.fromisoformat(data.get("loaded_at", "2000-01-01")).date()
            checked_at = datetime.fromisoformat(
                data.get("checked_at", loaded_at.isoformat())).date()
            self._schedule = data.get("schedule", {})
            self._loaded_at = loaded_at
            self._checked_at = checked_at
            self._last_ok_ts = datetime.combine(checked_at, datetime.min.time()).timestamp()
            if data.get("format") != CACHE_FORMAT:
                # Stary cache mógł mieć błędny rok — wymuś weryfikację ze źródłem
                self._checked_at = date.min
            self._loaded = True
            log.info("Harmonogram wywozów z cache (rejon %s)", rejon)
        except Exception as e:
            log.warning("Błąd odczytu cache harmonogramu: %s", e)

    def _fetch_and_parse(self, rejon: str) -> bool:
        """Pobierz i sparsuj. Przy błędzie zostawia stare dane. Zwraca True gdy pobranie się udało."""
        try:
            r = requests.get(SCHEDULE_URL, timeout=15,
                             headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            new_schedule = self._parse(soup, rejon)
            if not new_schedule:
                raise ValueError("pusty wynik parsowania")
        except Exception as e:
            log.error("Błąd pobierania harmonogramu: %s", e)
            self._loaded = True   # dane z cache (jeśli są) wystarczą; ponowienie wg _next_attempt_ts
            return False

        today = _today()
        self._last_changed = new_schedule != self._schedule
        if self._last_changed:
            log.info("Harmonogram wywozów zmieniony — %d dni z wywozem", len(new_schedule))
            self._schedule = new_schedule
            self._loaded_at = today
        elif self._loaded_at is None:
            self._loaded_at = today
        self._checked_at = today
        self._loaded = True
        self._next_attempt_ts = 0.0
        self._last_ok_ts = time.time()

        try:
            write_text_atomic(CACHE_PATH, json.dumps({
                "loaded_at":  self._loaded_at.isoformat(),
                "checked_at": self._checked_at.isoformat(),
                "rejon":      rejon,
                "format":     CACHE_FORMAT,
                "schedule":   self._schedule,
            }, ensure_ascii=False, indent=2))
        except Exception as e:
            log.warning("Nie udało się zapisać cache harmonogramu: %s", e)
        return True

    def refresh(self, rejon: str = "V") -> dict:
        """Wymuś pobranie ze źródła, niezależnie od TTL."""
        self._last_changed = False
        ok = self._fetch_and_parse(rejon)
        return {"ok": ok, "changed": ok and self._last_changed, **self.status()}

    def status(self) -> dict:
        return {
            "loaded_at":  self._loaded_at.isoformat() if self._loaded_at else None,
            "checked_at": self._checked_at.isoformat() if self._checked_at else None,
            "days":       len(self._schedule),
        }

    def _parse(self, soup: BeautifulSoup, rejon: str) -> dict[str, list[str]]:
        """
        Parsuj tabele harmonogramu dla danego rejonu.
        Zwraca słownik: "2026-05-06" → ["zmieszane", "bio"]
        """
        schedule: dict[str, list[str]] = {}
        rejon_tag = f"R {rejon}"
        today = _today()

        tables = soup.find_all("table")

        for table in tables:
            rows = table.find_all("tr")
            if not rows:
                continue

            # Rok i kwartał z nagłówka tuż nad tabelą („IV kwartał 2026”);
            # gdy go brak — rok najbliższy dzisiejszej dacie (_nearest_year)
            table_year = None
            heading = table.find_previous(string=QUARTER_RE)
            if heading:
                table_year = int(QUARTER_RE.search(heading).group(2))

            # Znajdź nagłówek kolumn (pierwszy wiersz tabeli)
            header_row = rows[0]
            header_cells = header_row.find_all(["td", "th"])
            if not header_cells:
                continue

            # Odczytaj typy odpadów z nagłówka
            waste_cols = []
            for cell in header_cells[1:]:
                text = cell.get_text(strip=True).lower()
                waste_type = next(
                    (v for k, v in WASTE_TYPES.items() if k in text), None
                )
                waste_cols.append(waste_type)

            # Szukaj wiersza z naszym rejonem
            in_our_rejon = False
            for row in rows:   # wiersz R I jest pierwszym wierszem tabeli (thead)
                cells = row.find_all(["td", "th"])
                if not cells:
                    continue

                first_cell = cells[0].get_text(strip=True)

                # Sprawdź czy to wiersz z nagłówkiem rejonu
                if first_cell == rejon_tag:
                    # Zaktualizuj nagłówek kolumn dla tego rejonu
                    waste_cols = []
                    for cell in cells[1:]:
                        text = cell.get_text(strip=True).lower()
                        waste_type = next(
                            (v for k, v in WASTE_TYPES.items() if k in text), None
                        )
                        waste_cols.append(waste_type)
                    in_our_rejon = True
                    continue

                # Jeśli jesteśmy w naszym rejonie i to wiersz z miesiącem
                if in_our_rejon:
                    # Jeśli to nowy nagłówek rejonu — koniec naszego rejonu
                    if first_cell.startswith("R ") and len(first_cell) <= 6:
                        in_our_rejon = False
                        continue

                    month_text = first_cell.upper()
                    month_num = MONTHS_PL.get(month_text)
                    if not month_num:
                        continue

                    year = table_year or _nearest_year(month_num, today)

                    # Dla każdej kolumny odpadów
                    for col_idx, waste_type in enumerate(waste_cols):
                        if waste_type is None:
                            continue
                        cell_idx = col_idx + 1
                        if cell_idx >= len(cells):
                            continue

                        cell_text = cells[cell_idx].get_text(strip=True)
                        if not cell_text:
                            continue

                        days = self._parse_days(cell_text)
                        for day in days:
                            try:
                                d = date(year, month_num, day)
                                key = d.isoformat()
                                if key not in schedule:
                                    schedule[key] = []
                                if waste_type not in schedule[key]:
                                    schedule[key].append(waste_type)
                            except ValueError:
                                pass

        return schedule

    def _parse_days(self, text: str) -> list[int]:
        """Parsuj tekst z dniami np. '6,7 i 20,21' → [6, 7, 20, 21]"""
        # Usuń wszystko oprócz cyfr, przecinków i spacji
        text = text.replace(" i ", ",").replace("i", ",")
        parts = re.split(r"[,\s]+", text)
        days = []
        for p in parts:
            p = p.strip()
            if p.isdigit():
                days.append(int(p))
        return days

    # ── Zapytania ─────────────────────────────────────────────────────────────

    def get_upcoming(self, days_ahead: int = 3) -> list[dict]:
        """
        Zwróć wywozy w ciągu najbliższych X dni.
        Każdy element: { date, date_label, days_until, waste_types, items[{type, icon, kind, label}] }
        """
        today = _today()   # co żądanie — nic względnego nie jest cache'owane
        result = []

        for i in range(days_ahead + 1):
            d = today + timedelta(days=i)
            key = d.isoformat()
            waste_types = self._schedule.get(key, [])
            if waste_types:
                result.append({
                    "date":       key,
                    "date_label": self._date_label(d, today),
                    "days_until": i,
                    "waste_types": waste_types,
                    "items": [
                        {
                            "type":  wt,
                            "icon":  WASTE_ICONS.get(wt, WASTE_FALLBACK)[0],
                            "kind":  WASTE_ICONS.get(wt, WASTE_FALLBACK)[1],
                            "label": wt.capitalize(),
                        }
                        for wt in waste_types
                    ],
                })

        return result

    def _date_label(self, d: date, today: date) -> str:
        diff = (d - today).days
        date_str = f"{d.day}.{d.month:02d}"
        days_pl = ["pon.","wt.","śr.","czw.","pt.","sob.","niedz."]
        day_name = days_pl[d.weekday()]
        if diff == 0:
            return f"Dziś, {date_str}"
        elif diff == 1:
            return f"Jutro, {date_str}"
        else:
            return f"{day_name} {date_str}"

    @property
    def is_loaded(self) -> bool:
        return self._loaded
