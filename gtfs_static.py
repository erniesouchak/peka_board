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
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo
import requests

log = logging.getLogger(__name__)

GTFS_LIST_URL  = "https://www.ztm.poznan.pl/otwarte-dane/gtfsfiles/"
GTFS_BASE_URL  = "https://www.ztm.poznan.pl/pl/dla-deweloperow/getGTFSFile/?file="
CACHE_PATH      = Path("gtfs_cache.zip")
CACHE_PREV_PATH = Path("gtfs_cache_prev.zip")
# Paczki pobrane, ale jeszcze niewczytane — zastępują kopie powyżej dopiero
# po udanym wczytaniu, żeby zły plik z sieci nie zniszczył dobrej kopii.
CACHE_NEW_PATH      = Path("gtfs_cache_new.zip")
CACHE_PREV_NEW_PATH = Path("gtfs_cache_prev_new.zip")
VEHICLE_DICT_URL = "https://www.ztm.poznan.pl/pl/dla-deweloperow/getGtfsRtFile/?file=vehicle_dictionary.csv"

# stop_times.txt (~1,1 mln wierszy) trzymamy w SQLite zamiast w RAM — na RPi
# z 4GB RAM materializacja całego pliku jako listy dictów w Pythonie potrafiła
# zająć >1GB i zawiesić serwis. DB_TMP_PATH budowana jest od zera przy każdym
# przeładowaniu i podmieniana atomowo (os.replace) na DB_PATH dopiero po sukcesie
# całego parsowania; razem z bazą publikowana jest jedna migawka (_Snapshot).
DB_PATH     = Path("gtfs_static.db")
DB_TMP_PATH = Path("gtfs_static.db.new")

# Back-off ponawiania ładowania: bez niego każde żądanie przy niedostępnym ZTM
# (lub paczce nie obejmującej dziś) blokowało wątek na pobieraniu i parsowaniu.
RETRY_AFTER_FAIL = 900    # 15 min po nieudanym pobraniu/parsowaniu
RETRY_NOT_FRESH  = 3600   # 1 h po udanym ładowaniu paczki, która nie obejmuje dziś

# Strefa rozkładu ZTM: godziny w GTFS to czas zegarowy w Poznaniu, niezależnie
# od strefy systemu (ten sam wzorzec co TZ_LOCAL w calendar_ical.py).
TZ_ROZKLADU = ZoneInfo("Europe/Warsaw")

# O tyle cofamy próg SQL (porównanie tekstowe czasów GTFS): wiosną kurs
# z nieistniejącej godziny 02:xx odjeżdża naprawdę o 03:xx, więc próg równy
# bieżącej godzinie zegarowej wyciąłby go, zanim odjedzie. Dokładny odsiew
# robi porównanie chwil bezwzględnych.
ZAPAS_ZMIANY_CZASU = timedelta(hours=1)


def _chwila(zegarowy: datetime) -> datetime:
    """Naiwny czas zegarowy strefy rozkładu → chwila w UTC (świadomy datetime).

    Godzina nieistniejąca (wiosna) daje chwilę o godzinę późniejszą na zegarze,
    podwójna (jesień) — pierwsze wystąpienie (fold=0)."""
    return zegarowy.replace(tzinfo=TZ_ROZKLADU).astimezone(timezone.utc)


def _prog_gtfs(od_polnocy: timedelta) -> str:
    """Przesunięcie od północy doby usługi jako tekst HH:MM:SS (HH może być >= 24),
    porównywalny tekstowo z czasami w stop_times."""
    sek = max(0, int(od_polnocy.total_seconds()))
    return f"{sek // 3600:02d}:{sek % 3600 // 60:02d}:{sek % 60:02d}"


@dataclass(frozen=True)
class _Snapshot:
    """Wszystko, co należy do jednej załadowanej paczki GTFS.

    Budowana w całości poza obiegiem i publikowana jednym przypisaniem
    (GTFSStatic._snap) dopiero po udanym sparsowaniu całej paczki — czytelnik
    widzi albo całą starą, albo całą nową paczkę, nigdy mieszankę.
    Słowniki po publikacji nie są modyfikowane.
    """
    # LUKLL02 → "1234" i odwrotnie
    stop_code_to_id: dict = field(default_factory=dict)
    stop_id_to_code: dict = field(default_factory=dict)
    stop_id_to_name: dict = field(default_factory=dict)
    # trip_id → {route_id, service_id, headsign, direction}
    trips:           dict = field(default_factory=dict)
    # route_id → route_short_name (numer linii)
    routes:          dict = field(default_factory=dict)
    # service_id → {days: set, start, end}
    calendar:        dict = field(default_factory=dict)
    # service_id → { date_str: exception_type }  (1=dodany, 2=usunięty)
    calendar_dates:  dict = field(default_factory=dict)
    # Kalendarz z poprzedniej paczki (dla kursów overnight)
    prev_calendar:       dict = field(default_factory=dict)
    prev_calendar_dates: dict = field(default_factory=dict)
    # Fallback trip_id (bez prefiksu prev_) → {seq → stop_name} dla kursów
    # nocnych — enrich_departures w gtfs_rt.py szuka po nieprefiksowanym id.
    overnight_trip_stop_names: dict = field(default_factory=dict)
    # Mapowanie prev_trip_id → current_trip_id (po route+stop+time)
    overnight_trip_map:        dict = field(default_factory=dict)

    feed_start:       Optional[date] = None
    feed_end:         Optional[date] = None
    # Czy feed_start pochodzi z feed_info.txt (a nie z domyślnej wartości)
    feed_start_known: bool = False

    # Baza SQLite tej paczki (stop_times) i i-węzeł jej pliku — pozwala
    # czytelnikowi sprawdzić, że otwarty plik pasuje do tej migawki.
    db_path: Optional[Path] = None
    db_ino:  Optional[int]  = None


_EMPTY_SNAPSHOT = _Snapshot()


class GTFSStatic:
    def __init__(self):
        # Aktualnie opublikowana paczka (słowniki + baza). Pola poniżej
        # (stop_code_to_id, trips, routes, _feed_end_date, …) są tylko
        # właściwościami odczytu, delegującymi do tej migawki.
        self._snap: _Snapshot = _EMPTY_SNAPSHOT

        # vehicle_id → {low_floor, air_conditioner, ramp, ticket_machine, usb}
        # Słownik pojazdów jest pobierany osobno i niezależnie od paczki GTFS,
        # więc zostaje poza migawką.
        self.vehicles: dict[str, dict] = {}

        self._current_package_url: Optional[str] = None

        # time.time() przed którym nie ponawiamy ładowania z sieci (back-off)
        self._next_attempt_ts: float = 0.0

        # Chroni budowę/podmianę bazy SQLite między wątkami OS (threadpool
        # FastAPI dla sync endpointów + osobny wątek _gtfs_watcher) — w
        # przeciwieństwie do asyncio.Lock, który nie chroni między wątkami.
        self._build_lock = threading.Lock()

    # ── Widok bieżącej migawki (zgodność ze starymi nazwami atrybutów) ────────

    @property
    def stop_code_to_id(self) -> dict:
        return self._snap.stop_code_to_id

    @property
    def stop_id_to_code(self) -> dict:
        return self._snap.stop_id_to_code

    @property
    def stop_id_to_name(self) -> dict:
        return self._snap.stop_id_to_name

    @property
    def trips(self) -> dict:
        return self._snap.trips

    @property
    def routes(self) -> dict:
        return self._snap.routes

    @property
    def calendar(self) -> dict:
        return self._snap.calendar

    @property
    def calendar_dates(self) -> dict:
        return self._snap.calendar_dates

    @property
    def prev_calendar(self) -> dict:
        return self._snap.prev_calendar

    @property
    def prev_calendar_dates(self) -> dict:
        return self._snap.prev_calendar_dates

    @property
    def _overnight_trip_stop_names(self) -> dict:
        return self._snap.overnight_trip_stop_names

    @property
    def _overnight_trip_map(self) -> dict:
        return self._snap.overnight_trip_map

    @property
    def _feed_start_date(self) -> Optional[date]:
        return self._snap.feed_start

    @property
    def _feed_end_date(self) -> Optional[date]:
        return self._snap.feed_end

    @property
    def _loaded(self) -> bool:
        return self._snap.db_path is not None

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
                self._download_and_load(prev_url, curr_url)
                self._load_vehicle_dict()
                self._current_package_url = curr_url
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
        """Zimny start bez sieci: wczytaj lokalne kopie (gtfs_cache.zip i, jeśli
        jest, gtfs_cache_prev.zip) z poprzedniego uruchomienia. Kopie na dysku
        zawsze przeszły już udane wczytanie. Back-off ustawiony przez nieudaną
        próbę sieciową zostaje."""
        if not CACHE_PATH.exists():
            return False
        try:
            self._parse_zip()
            self._load_vehicle_dict()
        except Exception as e:
            log.error("Nie udało się wczytać lokalnej kopii GTFS: %s", e)
            return False
        log.warning("Brak sieci — tablica działa na lokalnej kopii GTFS ważnej %s – %s",
                    self._feed_start_date, self._feed_end_date)
        return True

    def check_for_new_package(self) -> bool:
        """Sprawdź, czy pojawiła się nowa paczka GTFS (inny URL niż aktualnie załadowana).

        Wywoływane raz na dobę przez watcher (nocą). Przy wykryciu nowej paczki
        pobiera ją razem z poprzednią (dla kursów nocnych), parsuje i podmienia dane;
        kopie na dysku zastępowane są dopiero po udanym wczytaniu.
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
            self._download_and_load(prev_url, curr_url)
            self._load_vehicle_dict()
            self._current_package_url = curr_url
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

    def _download_and_load(self, prev_url: Optional[str], curr_url: str):
        """Pobierz paczkę bieżącą (i poprzednią) obok dotychczasowych kopii,
        wczytaj je i dopiero po udanym wczytaniu zastąp nimi kopie na dysku.
        Przy każdym błędzie kopie lokalne i dane w pamięci zostają bez zmian.

        Wołać pod _build_lock (metoda sama go nie bierze)."""
        if not curr_url:
            raise RuntimeError("Brak paczki GTFS na liście ZTM")
        try:
            self._download_file(curr_url, CACHE_NEW_PATH)
            if prev_url:
                self._download_file(prev_url, CACHE_PREV_NEW_PATH)
            self._parse_zip(CACHE_NEW_PATH,
                            CACHE_PREV_NEW_PATH if prev_url else None)
        except Exception:
            CACHE_NEW_PATH.unlink(missing_ok=True)
            CACHE_PREV_NEW_PATH.unlink(missing_ok=True)
            raise
        # Dane w pamięci są już nowe i poprawne — błąd podmiany plików nie może
        # ich cofać; na dysku zostaje poprzednia kopia (następny start wczyta ją).
        try:
            os.replace(CACHE_NEW_PATH, CACHE_PATH)
            if prev_url:
                os.replace(CACHE_PREV_NEW_PATH, CACHE_PREV_PATH)
            else:
                CACHE_PREV_PATH.unlink(missing_ok=True)
                # pozostałość po przerwanym wcześniejszym pobieraniu
                CACHE_PREV_NEW_PATH.unlink(missing_ok=True)
        except OSError as e:
            log.warning("Nie udało się zastąpić lokalnych kopii GTFS nową paczką: %s "
                        "(na dysku zostaje poprzednia kopia, dane w pamięci są nowe)", e)
            CACHE_NEW_PATH.unlink(missing_ok=True)
            CACHE_PREV_NEW_PATH.unlink(missing_ok=True)

    def _download_file(self, url: str, path: Path):
        """Pobierz plik GTFS pod wskazaną ścieżkę."""
        # Pobieramy do pliku tymczasowego (*.zip.part) i podmieniamy atomowo po
        # zakończeniu — plik pod `path` jest zawsze kompletny, a przy przerwanym
        # pobieraniu zostaje nietknięty.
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

    def _open_snapshot_conn(self) -> tuple:
        """Świeże połączenie SQLite (per zapytanie) razem z migawką, do której
        pasuje otwarty plik bazy. Zwraca (migawka, połączenie).

        Plik bazy jest podmieniany przez os.replace, a migawka publikowana chwilę
        później — porównanie i-węzła pliku z zapisanym w migawce wyłapuje
        moment pomiędzy i ponawia odczyt, żeby słowniki i baza pochodziły
        z tej samej paczki. Otwarte już połączenie nadal czyta stary plik."""
        for proba in range(5):
            snap = self._snap
            if snap.db_path is None:
                raise RuntimeError("Rozkład GTFS niedostępny")
            conn = sqlite3.connect(str(snap.db_path), timeout=5)
            try:
                ino = os.stat(snap.db_path).st_ino
            except OSError:
                ino = None
            if ino == snap.db_ino or proba == 4:
                return snap, conn
            conn.close()
            time.sleep(0.05)

    def _parse_zip(self, curr: Optional[Path] = None, prev: Optional[Path] = None):
        """Wczytaj paczkę `curr` (+ nocne kursy z `prev`) i opublikuj jako nową
        migawkę — dopiero po pełnym sukcesie. W razie błędu poprzednia paczka
        (słowniki i baza) zostaje w użyciu.

        Bez argumentów (zimny start z kopii lokalnej): curr = CACHE_PATH,
        prev = CACHE_PREV_PATH, o ile istnieje. Z podanym `curr` poprzednia
        paczka jest dokładnie taka, jak podano (None = brak, nie sięgamy wtedy
        po CACHE_PREV_PATH)."""
        if curr is None:
            curr = CACHE_PATH
            prev = CACHE_PREV_PATH if CACHE_PREV_PATH.exists() else None
        self._snap = self._build_snapshot(curr, prev)

    def _build_snapshot(self, curr: Path, prev: Optional[Path]) -> _Snapshot:
        """Zbuduj kompletną migawkę poza obiegiem z paczki `curr` i (opcjonalnie)
        poprzedniej paczki `prev` (kursy nocne). Pusta paczka (brak przystanków
        z kodem, kursów lub godzin odjazdów) to ValueError.

        stop_times.txt trafia do SQLite (DB_TMP_PATH), budowanej od zera i
        podmienianej atomowo (os.replace) na DB_PATH dopiero po sukcesie.
        Nic w self nie jest tu modyfikowane.
        """
        DB_TMP_PATH.unlink(missing_ok=True)
        conn = sqlite3.connect(str(DB_TMP_PATH))
        try:
            # Na czas bulk-loadu wyłączamy trwałość zapisu — DB_TMP_PATH i tak
            # jest tymczasowa. journal_mode=OFF nie zostawia plików -journal,
            # -wal ani -shm.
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

            with zipfile.ZipFile(curr) as zf:
                log.debug("Pliki w ZIP: %s", zf.namelist())
                feed_start, feed_end, start_known = self._parse_feed_info(zf)
                id_to_name, code_to_id, id_to_code = self._parse_stops(zf)
                routes    = self._parse_routes(zf)
                trips     = self._parse_trips(zf)
                calendar  = self._parse_calendar(zf)
                cal_dates = self._parse_calendar_dates(zf)
                n_wierszy = self._parse_stop_times(zf, conn)

            if not code_to_id or not trips or not n_wierszy:
                raise ValueError("Paczka GTFS jest pusta "
                                 "(brak przystanków, kursów lub godzin odjazdów)")

            prev_calendar:  dict = {}
            prev_cal_dates: dict = {}
            stop_names:     dict = {}
            overnight_map:  dict = {}

            # Doładuj nocne kursy z poprzedniej paczki (godziny >= 24:00).
            # Brak poprzedniej paczki = brak danych nocnych (nic ze starej).
            if prev is not None:
                log.info("Doładowuję nocne kursy z poprzedniej paczki…")
                # Jedyna noc, w której te wiersze są używane, to ostatnia doba
                # przed początkiem ważności bieżącej paczki.
                if start_known:
                    noc_dnia = feed_start - timedelta(days=1)
                else:
                    noc_dnia = date.today() - timedelta(days=1)
                nocne = self._merge_overnight_from_prev(
                    conn, prev, noc_dnia, trips, routes, id_to_name)
                trips          = nocne["trips"]
                routes         = nocne["routes"]
                prev_calendar  = nocne["prev_calendar"]
                prev_cal_dates = nocne["prev_calendar_dates"]
                stop_names     = nocne["stop_names"]
                overnight_map  = nocne["overnight_map"]
                log.info("Nocne kursy doładowane.")

            conn.execute(
                "CREATE INDEX idx_stop_times_stop_dep ON stop_times(stop_id, departure)")
            conn.execute(
                "CREATE INDEX idx_stop_times_trip_seq ON stop_times(trip_id, seq)")
            conn.commit()
            conn.close()
            db_ino = os.stat(DB_TMP_PATH).st_ino
        except Exception:
            conn.close()
            DB_TMP_PATH.unlink(missing_ok=True)
            raise

        # Osierocone pliki boczne starej bazy nie mogą zostać „doczepione”
        # do nowej (zwłaszcza gorący -journal) — usuwamy je tuż przed podmianą.
        for suffix in ("-journal", "-wal", "-shm"):
            Path(str(DB_PATH) + suffix).unlink(missing_ok=True)
        os.replace(DB_TMP_PATH, DB_PATH)

        return _Snapshot(
            stop_code_to_id=code_to_id,
            stop_id_to_code=id_to_code,
            stop_id_to_name=id_to_name,
            trips=trips,
            routes=routes,
            calendar=calendar,
            calendar_dates=cal_dates,
            prev_calendar=prev_calendar,
            prev_calendar_dates=prev_cal_dates,
            overnight_trip_stop_names=stop_names,
            overnight_trip_map=overnight_map,
            feed_start=feed_start,
            feed_end=feed_end,
            feed_start_known=start_known,
            db_path=DB_PATH,
            db_ino=db_ino,
        )

    def _csv_reader(self, zf: zipfile.ZipFile, filename: str):
        """Otwórz plik CSV z ZIP-a jako DictReader."""
        with zf.open(filename) as f:
            content = f.read().decode("utf-8-sig")  # BOM-safe
            return list(csv.DictReader(io.StringIO(content)))

    def _parse_feed_info(self, zf: zipfile.ZipFile) -> tuple:
        """Zwraca (start, koniec, czy_start_znany)."""
        today = date.today()
        end   = today + timedelta(days=1)
        start = today
        start_known = False
        if "feed_info.txt" in zf.namelist():
            rows = self._csv_reader(zf, "feed_info.txt")
            if rows:
                try:
                    end = datetime.strptime(rows[0].get("feed_end_date", ""), "%Y%m%d").date()
                except ValueError:
                    end = today + timedelta(days=1)
                try:
                    start = datetime.strptime(rows[0].get("feed_start_date", ""), "%Y%m%d").date()
                    start_known = True
                except ValueError:
                    start = today
        return start, end, start_known

    def _parse_stops(self, zf: zipfile.ZipFile) -> tuple:
        """Zwraca (id_to_name, code_to_id, id_to_code)."""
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
        return id_to_name, code_to_id, id_to_code

    def _parse_routes(self, zf: zipfile.ZipFile) -> dict:
        routes: dict[str, str] = {}
        for row in self._csv_reader(zf, "routes.txt"):
            routes[row["route_id"].strip()] = row["route_short_name"].strip()
        return routes

    def _parse_trips(self, zf: zipfile.ZipFile) -> dict:
        trips: dict[str, dict] = {}
        for row in self._csv_reader(zf, "trips.txt"):
            trips[row["trip_id"].strip()] = {
                "route_id":   row["route_id"].strip(),
                "service_id": row["service_id"].strip(),
                "headsign":   row.get("trip_headsign", "").strip(),
                "direction":  row.get("direction_id", "0").strip(),
            }
        return trips

    def _parse_calendar(self, zf: zipfile.ZipFile) -> dict:
        calendar: dict[str, dict] = {}
        if "calendar.txt" not in zf.namelist():
            return calendar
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
        return calendar

    def _parse_calendar_dates(self, zf: zipfile.ZipFile) -> dict:
        cal_dates: dict[str, dict[str, int]] = {}
        if "calendar_dates.txt" not in zf.namelist():
            return cal_dates
        for row in self._csv_reader(zf, "calendar_dates.txt"):
            sid  = row["service_id"].strip()
            dt   = row["date"].strip()
            exc  = int(row.get("exception_type", "1").strip())
            cal_dates.setdefault(sid, {})[dt] = exc
        return cal_dates

    def _parse_stop_times(self, zf: zipfile.ZipFile, conn: sqlite3.Connection):
        """Strumieniowo wczytaj stop_times.txt i wstaw do SQLite.

        Bez materializacji całego pliku w RAM: czytamy wiersz po wierszu
        z ZIP-a i wstawiamy batchami (executemany), żeby nie trzymać
        ~1,1 mln dictów naraz. Zwraca liczbę wstawionych wierszy.
        """
        BATCH_SIZE = 8000
        wstawione = 0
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
                wstawione += 1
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
        return wstawione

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

    @staticmethod
    def _service_active(calendar: dict, calendar_dates: dict,
                        service_id: str, d: date) -> bool:
        """Czy service_id jest aktywny w dniu d według podanego kalendarza?"""
        date_str = d.strftime("%Y%m%d")

        # Wyjątki (calendar_dates)
        exc = calendar_dates.get(service_id, {}).get(date_str)
        if exc == 1:
            return True
        if exc == 2:
            return False

        # Główny kalendarz
        cal = calendar.get(service_id)
        if not cal:
            return False
        return cal["start"] <= d <= cal["end"] and d.weekday() in cal["days"]

    def is_service_active_prev(self, service_id: str, for_date: Optional[date] = None) -> bool:
        """Sprawdź aktywność kursu w poprzedniej paczce GTFS."""
        snap = self._snap
        return self._service_active(snap.prev_calendar, snap.prev_calendar_dates,
                                    service_id, for_date or date.today())

    def is_service_active(self, service_id: str, for_date: Optional[date] = None) -> bool:
        """Czy dany service_id jest aktywny w podanym dniu?"""
        snap = self._snap
        return self._service_active(snap.calendar, snap.calendar_dates,
                                    service_id, for_date or date.today())

    @staticmethod
    def _gtfs_offset(gtfs_time: str) -> timedelta:
        """Czas GTFS (HH:MM[:SS], HH może być >= 24) jako przesunięcie od północy
        dnia usługi. Rzuca ValueError przy złym formacie."""
        parts = gtfs_time.split(":")
        h, m = int(parts[0]), int(parts[1])
        s = int(parts[2]) if len(parts) > 2 else 0
        return timedelta(hours=h, minutes=m, seconds=s)

    def _collect_departures(
        self,
        conn: sqlite3.Connection,
        snap: _Snapshot,
        sql: str,
        params: tuple,
        service_day: date,
        active: Callable[[str], bool],
        now_utc: datetime,
        cap: int,
        until: Optional[datetime] = None,
    ) -> list:
        """Przejdź wiersze jednego źródła (dnia usługi) w kolejności czasu GTFS
        i zwróć do `cap` kandydatów (chwila_utc, trip_id, trip, dep, seq, overnight).

        Chwila odjazdu = północ dnia usługi + czas GTFS, czyli czas zegarowy
        w strefie rozkładu (Europe/Warsaw) przeliczony na UTC: godzina
        nieistniejąca (wiosna) to chwila o godzinę późniejsza na zegarze,
        podwójna (jesień) — pierwsze wystąpienie. Odrzucamy już odjechane
        (chwila < now_utc) oraz — gdy podano `until` (chwila UTC) — późniejsze
        niż granica. Porównania wyłącznie na chwilach w UTC.

        Wiersze przychodzą w kolejności czasu GTFS. Od kolejności chwil różni
        się ona tylko w godzinie wiosennej zmiany czasu (02:xx wypada po 03:00),
        więc przerwanie po `cap` lub `until` może wtedy pominąć kurs z samego
        końca listy — przy `cap` wielokrotnie większym od liczby pokazywanych
        wierszy nie zmienia to tego, co widać na tablicy."""
        midnight = datetime(service_day.year, service_day.month, service_day.day)
        found: list = []
        for trip_id, dep, seq, overnight in conn.execute(sql, params):
            if not dep:
                continue
            trip = snap.trips.get(trip_id)
            if not trip:
                continue
            try:
                abs_utc = _chwila(midnight + self._gtfs_offset(dep))
            except (ValueError, IndexError):
                continue
            if abs_utc < now_utc:
                continue
            if until is not None and abs_utc > until:
                break
            if not active(trip["service_id"]):
                continue
            found.append((abs_utc, trip_id, trip, dep, seq, bool(overnight)))
            if len(found) >= cap:
                break
        return found

    def get_departures_for_stop(
        self,
        stop_code: str,
        from_time: Optional[datetime] = None,
        limit: int = 20,
    ) -> list:
        """
        Zwróć listę planowych odjazdów dla bollardu (stop_code) od from_time.
        Każdy element: {
            trip_id, line, direction, scheduled_departure (surowy czas GTFS),
            scheduled_departure_str (godzina HH:MM na zegarze w Poznaniu),
            departure_ts (absolutny czas planowego odjazdu, Unix timestamp),
            seq, vehicle_id (puste bez RT), …
        }

        `from_time`: None (teraz), naiwny (czas zegarowy strefy rozkładu,
        z uszanowaniem `fold`) albo świadomy (dowolna strefa).

        Reguła czasu: czas z rozkładu jest czasem zegarowym w strefie
        Europe/Warsaw; każdy odjazd ma JEDNĄ chwilę bezwzględną, z której
        pochodzą naraz etykieta godziny, departure_ts, kolejność i odsiew
        odjechanych. Godzina, której nie ma (wiosna), oznacza chwilę o godzinę
        późniejszą na zegarze (02:30 → 03:30 czasu letniego); godzina podwójna
        (jesień) oznacza pierwsze wystąpienie.

        Kandydaci pochodzą z trzech dób usługi (chwila = północ doby usługi
        + czas GTFS wg reguły wyżej, a GTFS pozwala na godziny >= 24:00):
          1. dzisiejsza doba — czas GTFS >= teraz (także wpisy >= 24:00),
          2. wczorajsza doba — czas GTFS >= teraz + 24 h (kursy po północy);
             z bieżącej paczki albo, gdy wczoraj jest przed początkiem jej
             ważności, z wierszy overnight poprzedniej paczki (nigdy z obu),
          3. jutrzejsza doba — tylko tyle, ile potrzeba do wypełnienia limitu.
        Progi SQL są cofnięte o ZAPAS_ZMIANY_CZASU (dokładny odsiew robi
        porównanie chwil). Wynik: nieodjechane, posortowane po chwili,
        obcięte do limitu.
        """
        self.ensure_loaded()
        if from_time is None:
            now_utc = datetime.now(timezone.utc)
        elif from_time.tzinfo is None:
            now_utc = _chwila(from_time)
        else:
            now_utc = from_time.astimezone(timezone.utc)
        now_utc = now_utc.replace(microsecond=0)
        now_lok = now_utc.astimezone(TZ_ROZKLADU)
        today = now_lok.date()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)

        snap, conn = self._open_snapshot_conn()
        try:
            stop_id = snap.stop_code_to_id.get(stop_code)
            if not stop_id:
                log.warning("Nieznany stop_code: %s", stop_code)
                return []

            def czynna_biezaca(d: date):
                return lambda sid: self._service_active(
                    snap.calendar, snap.calendar_dates, sid, d)

            def czynna_poprzednia(d: date):
                return lambda sid: self._service_active(
                    snap.prev_calendar, snap.prev_calendar_dates, sid, d)

            base_sql = ("SELECT trip_id, departure, seq, overnight FROM stop_times "
                        "WHERE stop_id = ? AND overnight = ? AND departure >= ? "
                        "ORDER BY departure")

            od_polnocy = timedelta(hours=now_lok.hour, minutes=now_lok.minute,
                                   seconds=now_lok.second)
            prog_dzis = _prog_gtfs(od_polnocy - ZAPAS_ZMIANY_CZASU)

            # 1. Dzisiejsza doba usługi (z wpisami >= 24:00 włącznie)
            kandydaci = self._collect_departures(
                conn, snap, base_sql, (stop_id, 0, prog_dzis),
                today, czynna_biezaca(today), now_utc, limit)

            # 2. Wczorajsza doba usługi — kursy po północy (czas GTFS >= teraz + 24 h)
            prog_wczoraj = _prog_gtfs(od_polnocy + timedelta(hours=24)
                                      - ZAPAS_ZMIANY_CZASU)
            wczoraj_z_poprzedniej = (snap.feed_start_known
                                     and snap.feed_start is not None
                                     and yesterday < snap.feed_start)
            if wczoraj_z_poprzedniej:
                kandydaci += self._collect_departures(
                    conn, snap, base_sql, (stop_id, 1, prog_wczoraj),
                    yesterday, czynna_poprzednia(yesterday), now_utc, limit)
            else:
                kandydaci += self._collect_departures(
                    conn, snap, base_sql, (stop_id, 0, prog_wczoraj),
                    yesterday, czynna_biezaca(yesterday), now_utc, limit)
            kandydaci.sort(key=lambda c: c[0])

            # 3. Jutrzejsza doba usługi (czas GTFS < 24:00) — tylko gdy któryś
            # jej odjazd może się zmieścić w pierwszych `limit` wynikach.
            granica = kandydaci[limit - 1][0] if len(kandydaci) >= limit else None
            pocz_jutra = _chwila(datetime(tomorrow.year, tomorrow.month, tomorrow.day))
            if granica is None or granica > pocz_jutra:
                kandydaci += self._collect_departures(
                    conn, snap,
                    "SELECT trip_id, departure, seq, overnight FROM stop_times "
                    "WHERE stop_id = ? AND overnight = 0 AND departure < '24:00:00' "
                    "ORDER BY departure",
                    (stop_id,), tomorrow, czynna_biezaca(tomorrow), now_utc,
                    limit, until=granica)
                kandydaci.sort(key=lambda c: c[0])
        finally:
            conn.close()

        results = []
        for abs_utc, trip_id, trip, dep, seq, overnight in kandydaci[:limit]:
            results.append({
                "trip_id":                trip_id,
                "line":                   snap.routes.get(trip["route_id"], "?"),
                "direction":              trip["headsign"],
                "scheduled_departure":    dep,
                "scheduled_departure_str": abs_utc.astimezone(TZ_ROZKLADU).strftime("%H:%M"),
                "departure_ts":           abs_utc.timestamp(),
                "seq":                    seq,
                "vehicle_id":             "",
                "vehicle_info":           {},
                "delay_seconds":          None,
                "realtime":               False,
                # True tylko dla wierszy z poprzedniej paczki (prefiks prev_) —
                # na tym polega mapowanie id w gtfs_rt.enrich_departures
                "overnight":              overnight,
            })
        return results

    def _merge_overnight_from_prev(
        self,
        conn: sqlite3.Connection,
        prev_path: Path,
        noc_dnia: date,
        cur_trips: dict,
        cur_routes: dict,
        stop_id_to_name: dict,
    ) -> dict:
        """
        Z poprzedniej paczki GTFS (`prev_path`) załaduj tylko kursy nocne (departure >= 24:00)
        aktywne w dobie `noc_dnia`. Dodaje je do stop_times (SQLite, overnight=1,
        trip_id z prefiksem prev_). Nic w self nie jest modyfikowane — zwraca
        słownik z kopiami trips/routes powiększonymi o kursy nocne oraz danymi
        kalendarza i mapowań poprzedniej paczki.
        """
        with zipfile.ZipFile(prev_path) as zf:
            prev_trips = self._parse_trips(zf)
            prev_routes = self._parse_routes(zf)
            prev_calendar = self._parse_calendar(zf)
            prev_cal_dates = self._parse_calendar_dates(zf)

            # Kopie robocze słowników bieżącej paczki
            new_trips        = dict(cur_trips)
            new_routes       = dict(cur_routes)
            new_stop_names: dict[str, dict] = {}
            new_overnight_map: dict[str, str] = {}

            # Indeks bieżącej paczki: (route_short_name, stop_id, departure_time) → trip_id
            # Służy do mapowania prev_trip_id → current_trip_id dla RT lookupów.
            # Budowany zapytaniem SQL do już wgranej tabeli stop_times (bieżąca
            # paczka jest w niej w całości), zamiast iteracji po RAM-dict.
            current_index: dict[tuple, str] = {}
            cur = conn.execute(
                "SELECT stop_id, departure, trip_id FROM stop_times "
                "WHERE departure >= '24:00:00' AND overnight = 0"
            )
            for sid2, dep2, trip_id2 in cur:
                ct = cur_trips.get(trip_id2)
                if not ct:
                    continue
                line2 = cur_routes.get(ct["route_id"], "")
                try:
                    h2 = int(dep2.split(":")[0])
                except (ValueError, IndexError):
                    continue
                if h2 >= 24:
                    current_index[(line2, sid2, dep2)] = trip_id2

            added = 0
            batch: list[tuple] = []
            BATCH_SIZE = 2000
            date_str = noc_dnia.strftime("%Y%m%d")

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

                    # Sprawdź czy kurs jest aktywny w dobie noc_dnia
                    service_id = trip["service_id"]
                    exc = prev_cal_dates.get(service_id, {}).get(date_str)
                    if exc == 2:
                        continue
                    if exc != 1:
                        cal = prev_calendar.get(service_id)
                        if not cal:
                            continue
                        if not (cal["start"] <= noc_dnia <= cal["end"]
                                and noc_dnia.weekday() in cal["days"]):
                            continue

                    # Dodaj trip i route do słowników (z prefiksem prev_)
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
                    stop_name = stop_id_to_name.get(sid, "")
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

        log.info("Dodano %d nocnych wpisów stop_times, zmapowano %d trip_idów do bieżącej paczki",
                 added, len(new_overnight_map))
        return {
            "trips":               new_trips,
            "routes":              new_routes,
            "prev_calendar":       prev_calendar,
            "prev_calendar_dates": prev_cal_dates,
            "stop_names":          new_stop_names,
            "overnight_map":       new_overnight_map,
        }

    def get_vehicle_info(self, vehicle_id: str) -> dict:
        return self.vehicles.get(vehicle_id, {})

    def get_stop_name_at_seq(self, trip_id: str, seq: int) -> str:
        """Zwróć nazwę przystanku dla danego kursu i sekwencji."""
        if self._snap.db_path is None:
            return ""
        snap, conn = self._open_snapshot_conn()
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
                return snap.stop_id_to_name.get(row[0], "")
        finally:
            conn.close()

        # Trip_id nieznane SQL-owi (np. prefiksowany prev_ kurs nocny, którego
        # trip_stop_names żyje tylko w RAM pod nieprefiksowanym id) —
        # dokładnie ten sam algorytm co dawniej na self.trip_stop_names.
        stops = snap.overnight_trip_stop_names.get(trip_id, {})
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
        snap = self._snap
        pattern_lower = pattern.lower()
        seen = set()
        results = []
        for code, sid in snap.stop_code_to_id.items():
            name = snap.stop_id_to_name.get(sid, "")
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
        snap, conn = self._open_snapshot_conn()
        try:
            for code, sid in snap.stop_code_to_id.items():
                name = snap.stop_id_to_name.get(sid, "")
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
                    trip = snap.trips.get(trip_id)
                    if not trip:
                        continue
                    headsign = trip["headsign"]
                    if headsign:
                        all_dirs[headsign] = all_dirs.get(headsign, 0) + 1
                    line = snap.routes.get(trip["route_id"], "")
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
