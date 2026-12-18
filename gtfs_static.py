from __future__ import annotations
"""
gtfs_static.py – ładowanie i parsowanie statycznego rozkładu GTFS ZTM Poznań

Pliki w paczce ZIP:
  stops.txt        – przystanki: stop_id, stop_code (=symbol bollardu), stop_name
  stop_times.txt   – godziny: trip_id, arrival_time, departure_time, stop_id, stop_sequence
  trips.txt        – kursy: trip_id, route_id, service_id, trip_headsign, direction_id
  routes.txt       – linie: route_id, route_short_name
  calendar.txt     – kiedy kursuje: service_id, monday..sunday, start_date, end_date
  calendar_dates.txt – wyjątki (święta, korekty)
  feed_info.txt    – feed_end_date (do sprawdzania ważności)
"""

import csv
import io
import logging
import os
import sqlite3
import threading
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
import requests

log = logging.getLogger(__name__)

GTFS_LIST_URL  = "https://www.ztm.poznan.pl/otwarte-dane/gtfsfiles/"
GTFS_BASE_URL  = "https://www.ztm.poznan.pl/pl/dla-deweloperow/getGTFSFile/?file="
CACHE_PATH      = Path("gtfs_cache.zip")
CACHE_PREV_PATH = Path("gtfs_cache_prev.zip")
VEHICLE_DICT_URL = "https://www.ztm.poznan.pl/pl/dla-deweloperow/getGtfsRtFile/?file=vehicle_dictionary.csv"

# stop_times.txt (~1,1 mln wierszy) trzymamy w SQLite zamiast w RAM — na RPi
# z 4GB RAM materializacja całego pliku jako listy dictów w Pythonie potrafiła
# zająć >1GB i zawiesić serwis. DB_TMP_PATH budowana jest od zera przy każdym
# przeładowaniu i podmieniana atomowo (os.replace) na DB_PATH dopiero po sukcesie.
DB_PATH     = Path("gtfs_static.db")
DB_TMP_PATH = Path("gtfs_static.db.new")

# Back-off ponawiania ładowania: bez niego każde żądanie przy niedostępnym ZTM
# (lub paczce nie obejmującej dziś) blokowało wątek na pobieraniu i parsowaniu.
RETRY_AFTER_FAIL = 900    # 15 min po nieudanym pobraniu/parsowaniu
RETRY_NOT_FRESH  = 3600   # 1 h po udanym ładowaniu paczki, która nie obejmuje dziś


class GTFSStatic:
    def __init__(self):
        self.stop_code_to_id: dict[str, str] = {}   # LUKLL02 → "1234"
        self.stop_id_to_code: dict[str, str] = {}
        self.stop_id_to_name: dict[str, str] = {}

        # stop_times.txt jest w SQLite (gtfs_static.db, tabela stop_times) —
        # zbyt duże (~1,1 mln wierszy), by trzymać w RAM jako dict Pythona.

        # trip_id → {route_id, service_id, headsign, direction_id}
        self.trips: dict[str, dict] = {}

        # route_id → route_short_name (numer linii)
        self.routes: dict[str, str] = {}

        # service_id → {days: set, start, end}
        self.calendar: dict[str, dict] = {}

        # service_id → { date_str: exception_type }  (1=dodany, 2=usunięty)
        self.calendar_dates: dict[str, dict[str, int]] = {}

        # vehicle_id → {low_floor, air_conditioner, ramp, ticket_machine, usb}
        self.vehicles: dict[str, dict] = {}

        # Fallback trip_id (bez prefiksu prev_) → {seq → stop_name} dla kursów
        # nocnych — enrich_departures w gtfs_rt.py szuka po nieprefiksowanym
        # id, więc te wpisy nie mogą trafić do tabeli stop_times pod prev_id.
        # Rozmiar = liczba nocnych wpisów (setki-tysiące), nie problem pamięciowy.
        self._overnight_trip_stop_names: dict[str, dict[int, str]] = {}

        # Kalendarz z poprzedniej paczki (dla kursów overnight)
        self.prev_calendar: dict[str, dict] = {}
        self.prev_calendar_dates: dict[str, dict[str, int]] = {}

        # Mapowanie prev_trip_id → current_trip_id (po route+stop+time)
        self._overnight_trip_map: dict[str, str] = {}

        self._feed_end_date: Optional[date] = None
        self._feed_start_date: Optional[date] = None
        self._loaded = False
        self._current_package_url: Optional[str] = None

        # time.time() przed którym nie ponawiamy ładowania z sieci (back-off)
        self._next_attempt_ts: float = 0.0

        # Chroni budowę/podmianę bazy SQLite między wątkami OS (threadpool
        # FastAPI dla sync endpointów + osobny wątek _gtfs_watcher) — w
        # przeciwieństwie do asyncio.Lock, który nie chroni między wątkami.
        self._build_lock = threading.Lock()

    # ── Pobieranie i ładowanie ────────────────────────────────────────────────

    def _is_fresh(self, today: date) -> bool:
        """Czy aktualnie załadowana paczka obejmuje dzisiejszą datę?"""
        return bool(self._loaded
                    and self._feed_end_date
                    and self._feed_start_date
                    and self._feed_start_date <= today <= self._feed_end_date)

    def _backoff_active(self) -> bool:
        """Czy jesteśmy w oknie back-off? Gdy nic nie załadowano — RuntimeError
        (wywołujący zamieniają wyjątki na 503), bez żadnego I/O sieciowego."""
        if time.time() >= self._next_attempt_ts:
            return False
        if self._loaded:
            return True
        raise RuntimeError("Rozkład GTFS niedostępny — ponowna próba pobrania wkrótce")

    def ensure_loaded(self):
        """Załaduj dane jeśli brak lub paczka nie obejmuje dzisiaj."""
        today = date.today()
        if self._is_fresh(today):
            return
        if self._backoff_active():
            return
        with self._build_lock:
            # Inny wątek mógł już przeładować dane, zanim zdobyliśmy lock.
            if self._is_fresh(today):
                return
            if self._backoff_active():
                return
            log.info("Pobieram paczkę GTFS na %s…", today)
            try:
                prev_url, curr_url = self._find_package_urls()
                self._download_file(curr_url, CACHE_PATH)
                if prev_url:
                    self._download_file(prev_url, CACHE_PREV_PATH)
                else:
                    CACHE_PREV_PATH.unlink(missing_ok=True)
                self._parse_zip()
                self._load_vehicle_dict()
                self._current_package_url = curr_url
                self._loaded = True
            except Exception as e:
                self._next_attempt_ts = time.time() + RETRY_AFTER_FAIL
                log.error("Ładowanie GTFS nie powiodło się: %s (kolejna próba za %d s)",
                          e, RETRY_AFTER_FAIL)
                if self._loaded:
                    return  # stare dane nadal działają
                if self._load_from_cache():
                    return
                raise
            log.info("GTFS załadowany. Ważny: %s – %s",
                     self._feed_start_date, self._feed_end_date)
            if self._is_fresh(today):
                self._next_attempt_ts = 0.0
            else:
                self._next_attempt_ts = time.time() + RETRY_NOT_FRESH
                log.warning("Załadowana paczka GTFS (%s – %s) nie obejmuje dziś (%s); "
                            "kolejna próba za %d s",
                            self._feed_start_date, self._feed_end_date, today,
                            RETRY_NOT_FRESH)

    def _load_from_cache(self) -> bool:
        """Zimny start bez sieci: wczytaj lokalną kopię gtfs_cache.zip z poprzedniego
        uruchomienia. Back-off ustawiony przez nieudaną próbę sieciową zostaje."""
        if not CACHE_PATH.exists():
            return False
        try:
            self._parse_zip()
            self._load_vehicle_dict()
            self._loaded = True
        except Exception as e:
            log.error("Nie udało się wczytać lokalnej kopii GTFS: %s", e)
            return False
        log.warning("Brak sieci — tablica działa na lokalnej kopii GTFS ważnej %s – %s",
                    self._feed_start_date, self._feed_end_date)
        return True

    def check_for_new_package(self) -> bool:
        """Sprawdź, czy pojawiła się nowa paczka GTFS (inny URL niż aktualnie załadowana).

        Wywoływane raz na dobę przez watcher (nocą). Przy wykryciu nowej paczki
        pobiera ją razem z poprzednią (dla kursów nocnych), parsuje i podmienia dane.
        Zwraca True jeśli załadowano nową paczkę, False jeśli nic się nie zmieniło.
        Błędy sieci propagują się do wywołującego.
        """
        with self._build_lock:
            prev_url, curr_url = self._find_package_urls()
            if not curr_url or curr_url == self._current_package_url:
                log.debug("GTFS: nocna weryfikacja — brak nowej paczki (aktualna: %s).",
                          self._current_package_url)
                return False

            log.info("GTFS: wykryto nową paczkę (%s), pobieram…", curr_url)
            self._download_file(curr_url, CACHE_PATH)
            if prev_url:
                self._download_file(prev_url, CACHE_PREV_PATH)
            else:
                CACHE_PREV_PATH.unlink(missing_ok=True)
            self._parse_zip()
            self._load_vehicle_dict()
            self._current_package_url = curr_url
            self._loaded = True
            self._next_attempt_ts = 0.0
            log.info("GTFS: nowa paczka załadowana. Ważny: %s – %s",
                     self._feed_start_date, self._feed_end_date)
            return True

    def _find_package_urls(self) -> tuple:
        """Znajdź URL paczki na dziś i poprzedniej (dla nocnych)."""
        from bs4 import BeautifulSoup
        today = date.today()
        today_str = today.strftime("%Y%m%d")

        r = requests.get("https://www.ztm.poznan.pl/otwarte-dane/gtfsfiles/", timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        links = [a["href"] for a in soup.find_all("a", href=True) if ".zip" in a["href"]]

        # Zbierz wszystkie paczki z datami
        packages = []
        for link in links:
            filename = link.split("file=")[-1].replace(".zip", "")
            parts = filename.split("_")
            if len(parts) != 2:
                continue
            try:
                start_str, end_str = parts[0], parts[1]
                packages.append((start_str, end_str, link))
            except Exception:
                continue

        # Znajdź paczkę na dziś
        curr_url = None
        curr_start = None
        curr_end = None
        for start_str, end_str, link in packages:
            if start_str <= today_str <= end_str:
                if curr_start is None or start_str > curr_start:
                    curr_start = start_str
                    curr_end   = end_str
                    curr_url   = link

        if not curr_url:
            log.warning("Brak paczki na dziś, używam najnowszej")
            curr_url = packages[0][2] if packages else None
            curr_start = packages[0][0] if packages else None

        # Znajdź poprzednią paczkę (kończy się dzień przed startem aktualnej)
        prev_url = None
        if curr_start:
            yesterday_str = (datetime.strptime(curr_start, "%Y%m%d").date()
                             - timedelta(days=1)).strftime("%Y%m%d")
            for start_str, end_str, link in packages:
                if start_str <= yesterday_str <= end_str:
                    prev_url = link
                    break

        log.info("Paczka bieżąca: %s", curr_url)
        log.info("Paczka poprzednia: %s", prev_url)
        return prev_url, curr_url

    def _download_file(self, url: str, path: Path):
        """Pobierz plik GTFS pod wskazaną ścieżkę."""
        # Pobieramy do pliku tymczasowego i podmieniamy atomowo po zakończeniu —
        # zip na dysku jest zawsze kompletny, także po przerwanym pobieraniu.
        tmp = path.with_suffix(".zip.part")
        try:
            r = requests.get(url, timeout=60, stream=True)
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
            os.replace(tmp, path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        log.info("Zapisano %s (%.1f MB)", path, path.stat().st_size / 1e6)

    def _read_conn(self) -> sqlite3.Connection:
        """Świeże połączenie SQLite do aktywnej bazy (per wywołanie, nie jedno
        długożyjące połączenie) — dzięki temu każdy odczyt automatycznie widzi
        najnowszy plik po atomowej podmianie w _parse_zip()."""
        return sqlite3.connect(str(DB_PATH), timeout=5)

    def _parse_zip(self):
        """Parsuj pliki CSV z ZIP-a. Dodatkowo doładuj nocne z poprzedniej paczki.

        stop_times.txt trafia do SQLite (DB_TMP_PATH), budowanej od zera i
        podmienianej atomowo (os.replace) na DB_PATH dopiero po sukcesie —
        w razie błędu w trakcie budowy działająca baza zostaje nietknięta.
        """
        DB_TMP_PATH.unlink(missing_ok=True)
        conn = sqlite3.connect(str(DB_TMP_PATH))
        try:
            # Na czas bulk-loadu wyłączamy trwałość zapisu — DB_TMP_PATH i tak
            # jest tymczasowa, liczy się tylko szybkość budowy.
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA temp_store=MEMORY")
            conn.execute("""
                CREATE TABLE stop_times (
                    stop_id   TEXT    NOT NULL,
                    trip_id   TEXT    NOT NULL,
                    arrival   TEXT    NOT NULL,
                    departure TEXT    NOT NULL,
                    seq       INTEGER NOT NULL,
                    overnight INTEGER NOT NULL DEFAULT 0
                )
            """)

            with zipfile.ZipFile(CACHE_PATH) as zf:
                log.debug("Pliki w ZIP: %s", zf.namelist())
                self._parse_feed_info(zf)
                self._parse_stops(zf)
                self._parse_routes(zf)
                self._parse_trips(zf)
                self._parse_calendar(zf)
                self._parse_calendar_dates(zf)
                self._parse_stop_times(zf, conn)

            # Doładuj nocne kursy z poprzedniej paczki (godziny >= 24:00)
            if CACHE_PREV_PATH.exists():
                log.info("Doładowuję nocne kursy z poprzedniej paczki…")
                self._merge_overnight_from_prev(conn)
                log.info("Nocne kursy doładowane.")
            else:
                # Brak poprzedniej paczki — nie zostawiaj danych nocnych ze starej
                self._overnight_trip_stop_names = {}
                self.prev_calendar              = {}
                self.prev_calendar_dates        = {}
                self._overnight_trip_map        = {}

            conn.execute(
                "CREATE INDEX idx_stop_times_stop_dep ON stop_times(stop_id, departure)")
            conn.execute(
                "CREATE INDEX idx_stop_times_trip_seq ON stop_times(trip_id, seq)")
            conn.commit()
            conn.close()
        except Exception:
            conn.close()
            DB_TMP_PATH.unlink(missing_ok=True)
            raise

        os.replace(DB_TMP_PATH, DB_PATH)

    def _csv_reader(self, zf: zipfile.ZipFile, filename: str):
        """Otwórz plik CSV z ZIP-a jako DictReader."""
        with zf.open(filename) as f:
            content = f.read().decode("utf-8-sig")  # BOM-safe
            return list(csv.DictReader(io.StringIO(content)))

    def _parse_feed_info(self, zf: zipfile.ZipFile):
        today = date.today()
        end   = today + timedelta(days=1)
        start = today
        if "feed_info.txt" in zf.namelist():
            rows = self._csv_reader(zf, "feed_info.txt")
            if rows:
                try:
                    end = datetime.strptime(rows[0].get("feed_end_date", ""), "%Y%m%d").date()
                except ValueError:
                    end = today + timedelta(days=1)
                try:
                    start = datetime.strptime(rows[0].get("feed_start_date", ""), "%Y%m%d").date()
                except ValueError:
                    start = today
        self._feed_end_date   = end
        self._feed_start_date = start

    def _parse_stops(self, zf: zipfile.ZipFile):
        code_to_id: dict[str, str] = {}
        id_to_code: dict[str, str] = {}
        id_to_name: dict[str, str] = {}
        for row in self._csv_reader(zf, "stops.txt"):
            sid  = row["stop_id"].strip()
            code = row.get("stop_code", "").strip()
            name = row.get("stop_name", "").strip()
            id_to_name[sid] = name
            if code:
                code_to_id[code] = sid
                id_to_code[sid]  = code
        # Podmiana referencji dopiero po zbudowaniu kompletnych słowników
        self.stop_id_to_name = id_to_name
        self.stop_code_to_id = code_to_id
        self.stop_id_to_code = id_to_code

    def _parse_routes(self, zf: zipfile.ZipFile):
        routes: dict[str, str] = {}
        for row in self._csv_reader(zf, "routes.txt"):
            routes[row["route_id"].strip()] = row["route_short_name"].strip()
        self.routes = routes

    def _parse_trips(self, zf: zipfile.ZipFile):
        trips: dict[str, dict] = {}
        for row in self._csv_reader(zf, "trips.txt"):
            trips[row["trip_id"].strip()] = {
                "route_id":   row["route_id"].strip(),
                "service_id": row["service_id"].strip(),
                "headsign":   row.get("trip_headsign", "").strip(),
                "direction":  row.get("direction_id", "0").strip(),
            }
        self.trips = trips

    def _parse_calendar(self, zf: zipfile.ZipFile):
        calendar: dict[str, dict] = {}
        if "calendar.txt" not in zf.namelist():
            self.calendar = calendar
            return
        day_names = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
        for row in self._csv_reader(zf, "calendar.txt"):
            active_days = {
                i for i, d in enumerate(day_names)
                if row.get(d, "0").strip() == "1"
            }
            try:
                start = datetime.strptime(row["start_date"].strip(), "%Y%m%d").date()
                end   = datetime.strptime(row["end_date"].strip(),   "%Y%m%d").date()
            except ValueError:
                continue
            calendar[row["service_id"].strip()] = {
                "days": active_days, "start": start, "end": end
            }
        self.calendar = calendar

    def _parse_calendar_dates(self, zf: zipfile.ZipFile):
        cal_dates: dict[str, dict[str, int]] = {}
        if "calendar_dates.txt" not in zf.namelist():
            self.calendar_dates = cal_dates
            return
        for row in self._csv_reader(zf, "calendar_dates.txt"):
            sid  = row["service_id"].strip()
            dt   = row["date"].strip()
            exc  = int(row.get("exception_type", "1").strip())
            cal_dates.setdefault(sid, {})[dt] = exc
        self.calendar_dates = cal_dates

    def _parse_stop_times(self, zf: zipfile.ZipFile, conn: sqlite3.Connection):
        """Strumieniowo wczytaj stop_times.txt i wstaw do SQLite.

        Bez materializacji całego pliku w RAM: czytamy wiersz po wierszu
        z ZIP-a i wstawiamy batchami (executemany), żeby nie trzymać
        ~1,1 mln dictów na raz jak dawniej.
        """
        BATCH_SIZE = 8000
        batch: list[tuple] = []
        with zf.open("stop_times.txt") as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            for row in csv.DictReader(text):
                sid     = row["stop_id"].strip()
                trip_id = row["trip_id"].strip()
                seq     = int(row.get("stop_sequence", "0").strip())
                batch.append((
                    sid,
                    trip_id,
                    row.get("arrival_time",   "").strip(),
                    row.get("departure_time", "").strip(),
                    seq,
                    0,
                ))
                if len(batch) >= BATCH_SIZE:
                    conn.executemany(
                        "INSERT INTO stop_times "
                        "(stop_id, trip_id, arrival, departure, seq, overnight) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        batch,
                    )
                    batch.clear()
            if batch:
                conn.executemany(
                    "INSERT INTO stop_times "
                    "(stop_id, trip_id, arrival, departure, seq, overnight) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    batch,
                )

    def _load_vehicle_dict(self):
        """Pobierz i załaduj słownik pojazdów."""
        vehicles: dict[str, dict] = {}
        try:
            r = requests.get(VEHICLE_DICT_URL, timeout=15)
            r.raise_for_status()
            reader = csv.DictReader(io.StringIO(r.text))
            for row in reader:
                vid = row.get("vehicle", "").strip()
                if not vid:
                    continue
                hf_lf = row.get("hf_lf_le", "0").strip()
                vehicles[vid] = {
                    "low_floor":       hf_lf in ("1", "2"),
                    "low_floor_level": int(hf_lf) if hf_lf in ("0","1","2") else 0,
                    "low_entrance":    hf_lf == "2",
                    "air_conditioner": row.get("air_conditioner", "0").strip() == "1",
                    "ramp":            row.get("ramp", "0").strip() == "1",
                    "ticket_machine":  row.get("ticket_machine", "0").strip() == "1",
                    "usb":             row.get("usb_charger", "0").strip() == "1",
                }
            if vehicles:
                self.vehicles = vehicles
        except Exception as e:
            log.warning("Nie udało się pobrać vehicle_dictionary "
                        "(zostaje poprzedni słownik): %s", e)

    # ── Zapytania ─────────────────────────────────────────────────────────────

    def is_service_active_prev(self, service_id: str, for_date: Optional[date] = None) -> bool:
        """Sprawdź aktywność kursu w poprzedniej paczce GTFS."""
        d   = for_date or date.today()
        dow = d.weekday()
        date_str = d.strftime("%Y%m%d")

        exc = self.prev_calendar_dates.get(service_id, {}).get(date_str)
        if exc == 1:
            return True
        if exc == 2:
            return False

        cal = self.prev_calendar.get(service_id)
        if not cal:
            return False
        return cal["start"] <= d <= cal["end"] and dow in cal["days"]

    def is_service_active(self, service_id: str, for_date: Optional[date] = None) -> bool:
        """Czy dany service_id jest aktywny w podanym dniu?"""
        d = for_date or date.today()
        date_str = d.strftime("%Y%m%d")
        dow = d.weekday()  # 0=pon, 6=nie

        # Wyjątki (calendar_dates)
        exc = self.calendar_dates.get(service_id, {}).get(date_str)
        if exc == 1:
            return True
        if exc == 2:
            return False

        # Główny kalendarz
        cal = self.calendar.get(service_id)
        if not cal:
            return False
        return cal["start"] <= d <= cal["end"] and dow in cal["days"]

    def get_departures_for_stop(
        self,
        stop_code: str,
        from_time: Optional[datetime] = None,
        limit: int = 20,
    ) -> list:
        """
        Zwróć listę planowych odjazdów dla bollardu (stop_code) od from_time.
        Każdy element: {
            trip_id, line, direction, scheduled_departure,
            scheduled_departure_str, vehicle_id (puste bez RT)
        }
        """
        self.ensure_loaded()
        now = from_time or datetime.now()
        now_str = now.strftime("%H:%M:%S")
        today = now.date()

        stop_id = self.stop_code_to_id.get(stop_code)
        if not stop_id:
            log.warning("Nieznany stop_code: %s", stop_code)
            return []

        results = []

        conn = self._read_conn()
        try:
            cur = conn.execute(
                "SELECT trip_id, arrival, departure, seq, overnight "
                "FROM stop_times WHERE stop_id = ? AND departure >= ? "
                "ORDER BY departure",
                (stop_id, now_str),
            )
            for trip_id, arrival, dep, seq, overnight in cur:
                if not dep:
                    continue

                trip = self.trips.get(trip_id)
                if not trip:
                    continue

                # Kursy nocne (overnight=True) startowały wczoraj
                is_overnight = bool(overnight)
                if is_overnight:
                    continue  # linie nocne bez RT — filtrowane do czasu właściwego rozwiązania
                check_date = today - timedelta(days=1) if is_overnight else today

                if is_overnight:
                    active = self.is_service_active_prev(trip["service_id"], check_date)
                else:
                    active = self.is_service_active(trip["service_id"], check_date)

                if not active:
                    continue

                # GTFS pozwala na godziny >24:00 dla kursów po północy
                # Dla overnight używamy wczoraj jako base_date
                dep_norm, dep_date = self._normalize_time(dep, check_date)

                # Odrzuć kursy które już minęły
                if dep_date == today and dep_norm < now_str:
                    continue
                if dep_date < today:
                    continue

                line = self.routes.get(trip["route_id"], "?")
                # Dla overnight oblicz rzeczywistą godzinę (np. 26:33 → 02:33)
                sched_display = dep_norm[:5] if is_overnight else dep[:5]
                results.append({
                    "trip_id":                trip_id,
                    "line":                   line,
                    "direction":              trip["headsign"],
                    "scheduled_departure":    dep,
                    "scheduled_departure_str": sched_display,
                    "seq":                    seq,
                    "vehicle_id":             "",
                    "vehicle_info":           {},
                    "delay_seconds":          None,
                    "realtime":               False,
                    "overnight":              is_overnight,  # True/False dla wszystkich
                })

                if len(results) >= limit * 10:  # bezpieczny limit górny
                    break
        finally:
            conn.close()

        # Sortuj po rzeczywistej godzinie odjazdu
        # Nocne (26:33 → 02:33 następnego dnia) muszą być przed kursami rannymi (06:00)
        # Używamy dep_norm który już jest po przeliczeniu >24h
        def sort_key(r):
            # Użyj scheduled_departure_str który już zawiera przeliczoną godzinę
            t = r["scheduled_departure_str"]
            try:
                h, m = int(t[:2]), int(t[3:5])
                # Godziny nocne (00-05) traktuj jako < godziny dzienne (06+)
                # ale tylko dla kursów overnight
                if r.get("overnight") and h < 6:
                    return h * 60 + m  # np. 02:33 → 153
                return h * 60 + m
            except Exception:
                return 9999

        results.sort(key=sort_key)

        # Teraz odetnij do limitu
        return results[:limit]

    def _merge_overnight_from_prev(self, conn: sqlite3.Connection):
        """
        Z poprzedniej paczki GTFS załaduj tylko kursy nocne (departure >= 24:00).
        Dodaj je do istniejących stop_times (SQLite), trips i routes.
        """
        with zipfile.ZipFile(CACHE_PREV_PATH) as zf:
            # Trips z poprzedniej paczki
            prev_trips = {}
            for row in self._csv_reader(zf, "trips.txt"):
                prev_trips[row["trip_id"].strip()] = {
                    "route_id":   row["route_id"].strip(),
                    "service_id": row["service_id"].strip(),
                    "headsign":   row.get("trip_headsign", "").strip(),
                    "direction":  row.get("direction_id", "0").strip(),
                }

            # Routes z poprzedniej paczki
            prev_routes = {}
            for row in self._csv_reader(zf, "routes.txt"):
                prev_routes[row["route_id"].strip()] = row["route_short_name"].strip()

            # Calendar z poprzedniej paczki
            prev_calendar = {}
            if "calendar.txt" in zf.namelist():
                day_names = ["monday","tuesday","wednesday","thursday",
                             "friday","saturday","sunday"]
                for row in self._csv_reader(zf, "calendar.txt"):
                    active_days = {
                        i for i, d in enumerate(day_names)
                        if row.get(d, "0").strip() == "1"
                    }
                    try:
                        start = datetime.strptime(
                            row["start_date"].strip(), "%Y%m%d").date()
                        end   = datetime.strptime(
                            row["end_date"].strip(),   "%Y%m%d").date()
                    except ValueError:
                        continue
                    prev_calendar[row["service_id"].strip()] = {
                        "days": active_days, "start": start, "end": end
                    }

            # Calendar dates z poprzedniej paczki
            prev_cal_dates: dict[str, dict[str, int]] = {}
            if "calendar_dates.txt" in zf.namelist():
                for row in self._csv_reader(zf, "calendar_dates.txt"):
                    sid = row["service_id"].strip()
                    dt  = row["date"].strip()
                    exc = int(row.get("exception_type", "1").strip())
                    prev_cal_dates.setdefault(sid, {})[dt] = exc

            # Wczoraj = dzień dla którego szukamy nocnych
            yesterday = date.today() - timedelta(days=1)

            # Kopie robocze współdzielonych słowników — podmieniane na końcu
            new_trips        = dict(self.trips)
            new_routes       = dict(self.routes)
            new_stop_names: dict[str, dict] = {}
            new_overnight_map: dict[str, str] = {}

            # Indeks bieżącej paczki: (route_short_name, stop_id, departure_time) → trip_id
            # Służy do mapowania prev_trip_id → current_trip_id dla RT lookupów.
            # Budowany zapytaniem SQL do już wgranej tabeli stop_times (bieżąca
            # paczka jest w niej w całości), zamiast iteracji po RAM-dict.
            current_index: dict[tuple, str] = {}
            cur = conn.execute(
                "SELECT stop_id, departure, trip_id FROM stop_times "
                "WHERE departure >= '24:00:00'"
            )
            for sid2, dep2, trip_id2 in cur:
                ct = self.trips.get(trip_id2)
                if not ct:
                    continue
                line2 = self.routes.get(ct["route_id"], "")
                try:
                    h2 = int(dep2.split(":")[0])
                except (ValueError, IndexError):
                    continue
                if h2 >= 24:
                    current_index[(line2, sid2, dep2)] = trip_id2

            added = 0
            batch: list[tuple] = []
            BATCH_SIZE = 2000

            with zf.open("stop_times.txt") as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                for row in csv.DictReader(text):
                    dep = row.get("departure_time", "").strip()
                    # Filtr na surowym stringu wiersza CSV, od razu po odczycie
                    # departure_time, PRZED zbudowaniem czegokolwiek innego —
                    # eliminuje materializację >99% wierszy (dziennych), które
                    # i tak są odrzucane. Bezpieczne porównanie stringowe: godziny
                    # GTFS w tej paczce mają zawsze 2-cyfrowe HH.
                    if not dep or dep < "24:00:00":
                        continue

                    trip_id = row["trip_id"].strip()
                    trip    = prev_trips.get(trip_id)
                    if not trip:
                        continue

                    # Sprawdź czy kurs był aktywny wczoraj
                    service_id = trip["service_id"]
                    date_str   = yesterday.strftime("%Y%m%d")
                    dow        = yesterday.weekday()

                    exc = prev_cal_dates.get(service_id, {}).get(date_str)
                    if exc == 2:
                        continue
                    if exc != 1:
                        cal = prev_calendar.get(service_id)
                        if not cal:
                            continue
                        if not (cal["start"] <= yesterday <= cal["end"]
                                and dow in cal["days"]):
                            continue

                    # Dodaj trip i route do głównych słowników (z prefiksem prev_)
                    prefixed_trip_id = f"prev_{trip_id}"
                    if prefixed_trip_id not in new_trips:
                        new_trips[prefixed_trip_id] = trip
                        route_id = trip["route_id"]
                        if route_id not in new_routes:
                            new_routes[route_id] = prev_routes.get(route_id, "?")

                    # Dodaj stop_time
                    sid     = row["stop_id"].strip()
                    seq_val = int(row.get("stop_sequence", "0").strip())
                    batch.append((
                        sid,
                        prefixed_trip_id,
                        row.get("arrival_time", "").strip(),
                        dep,
                        seq_val,
                        1,
                    ))
                    if len(batch) >= BATCH_SIZE:
                        conn.executemany(
                            "INSERT INTO stop_times "
                            "(stop_id, trip_id, arrival, departure, seq, overnight) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            batch,
                        )
                        batch.clear()

                    # Populuj fallback pod oryginalnym trip_id (bez prev_) —
                    # enrich_departures w gtfs_rt.py szuka po rt_trip_id = stripped trip_id
                    stop_name = self.stop_id_to_name.get(sid, "")
                    if stop_name:
                        new_stop_names.setdefault(trip_id, {})[seq_val] = stop_name

                    # Mapuj prev_trip_id → current trip_id po (linia, stop, godzina)
                    if prefixed_trip_id not in new_overnight_map:
                        line_prev = prev_routes.get(trip["route_id"], "")
                        mapped_id = current_index.get((line_prev, sid, dep))
                        if mapped_id:
                            new_overnight_map[prefixed_trip_id] = mapped_id

                    added += 1

                if batch:
                    conn.executemany(
                        "INSERT INTO stop_times "
                        "(stop_id, trip_id, arrival, departure, seq, overnight) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        batch,
                    )

        # Publikacja dopiero po zakończeniu budowy
        self.prev_calendar              = prev_calendar
        self.prev_calendar_dates        = prev_cal_dates
        self.trips                      = new_trips
        self.routes                     = new_routes
        self._overnight_trip_stop_names = new_stop_names
        self._overnight_trip_map        = new_overnight_map

        log.info("Dodano %d nocnych wpisów stop_times, zmapowano %d trip_idów do bieżącej paczki",
                 added, len(new_overnight_map))

    def _normalize_time(self, gtfs_time: str, base_date: date) -> tuple:
        """Obsługa godzin >24:00 (kursy po północy)."""
        parts = gtfs_time.split(":")
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0
        if h >= 24:
            return f"{h-24:02d}:{m:02d}:{s:02d}", base_date + timedelta(days=1)
        return f"{h:02d}:{m:02d}:{s:02d}", base_date

    def get_vehicle_info(self, vehicle_id: str) -> dict:
        return self.vehicles.get(vehicle_id, {})

    def get_stop_name_at_seq(self, trip_id: str, seq: int) -> str:
        """Zwróć nazwę przystanku dla danego kursu i sekwencji."""
        conn = self._read_conn()
        try:
            row = conn.execute(
                "SELECT stop_id FROM stop_times WHERE trip_id = ? AND seq <= ? "
                "ORDER BY seq DESC LIMIT 1",
                (trip_id, seq),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT stop_id FROM stop_times WHERE trip_id = ? "
                    "ORDER BY seq ASC LIMIT 1",
                    (trip_id,),
                ).fetchone()
            if row is not None:
                return self.stop_id_to_name.get(row[0], "")
        finally:
            conn.close()

        # Trip_id nieznane SQL-owi (np. prefiksowany prev_ kurs nocny, którego
        # trip_stop_names żyje tylko w RAM pod nieprefiksowanym id) —
        # dokładnie ten sam algorytm co dawniej na self.trip_stop_names.
        stops = self._overnight_trip_stop_names.get(trip_id, {})
        if not stops:
            return ""
        if seq in stops:
            return stops[seq]
        lower = [s for s in stops if s <= seq]
        if lower:
            return stops[max(lower)]
        return stops[min(stops.keys())]

    def search_stops(self, pattern: str) -> list:
        """
        Wyszukaj unikalne nazwy przystanków pasujące do wzorca.
        Zwraca listę unikalnych nazw przystanków.
        """
        self.ensure_loaded()
        pattern_lower = pattern.lower()
        seen = set()
        results = []
        for code, sid in self.stop_code_to_id.items():
            name = self.stop_id_to_name.get(sid, "")
            if pattern_lower in name.lower() and name not in seen:
                seen.add(name)
                results.append({"name": name})
        return sorted(results, key=lambda x: x["name"])

    def get_bollards_for_stop(self, stop_name: str) -> list:
        """
        Zwróć wszystkie bollardy dla przystanku o podanej nazwie.
        Dla każdego bollardu dołącz linie z kierunkami.
        """
        self.ensure_loaded()
        results = []
        conn = self._read_conn()
        try:
            for code, sid in self.stop_code_to_id.items():
                name = self.stop_id_to_name.get(sid, "")
                if name != stop_name:
                    continue

                trip_ids = [
                    row[0] for row in
                    conn.execute("SELECT trip_id FROM stop_times WHERE stop_id = ?", (sid,))
                ]

                # Jedna pętla po Pythonie buduje naraz line_directions (unikalne
                # kierunki per linia) i all_dirs (częstość headsignów, bez
                # DISTINCT — duplikaty trip_id są tu zamierzone, liczą się do
                # wyboru najczęstszego kierunku).
                line_directions: dict[str, set] = {}
                all_dirs: dict[str, int] = {}
                for trip_id in trip_ids:
                    trip = self.trips.get(trip_id)
                    if not trip:
                        continue
                    headsign = trip["headsign"]
                    if headsign:
                        all_dirs[headsign] = all_dirs.get(headsign, 0) + 1
                    line = self.routes.get(trip["route_id"], "")
                    if not line:
                        continue
                    if headsign:
                        line_directions.setdefault(line, set()).add(headsign)

                # Zbuduj listę linii z kierunkami
                lines_with_dirs = []
                for line in sorted(line_directions.keys(), key=lambda x: (len(x), x)):
                    dirs = sorted(line_directions[line])
                    lines_with_dirs.append({
                        "line":       line,
                        "directions": dirs[:3],  # max 3 kierunki per linia
                    })

                # Główny kierunek (najczęstszy headsign)
                direction = max(all_dirs, key=all_dirs.get) if all_dirs else "—"

                results.append({
                    "symbol":            code,
                    "stop_name":         stop_name,
                    "direction":         direction,
                    "label":             f"{stop_name} → {direction}",
                    "lines":             [l["line"] for l in lines_with_dirs][:8],
                    "lines_with_dirs":   lines_with_dirs[:8],
                })
        finally:
            conn.close()

        return sorted(results, key=lambda x: x["symbol"])
