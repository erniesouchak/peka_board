from __future__ import annotations
"""
main.py – FastAPI backend tablicy PEKA
"""

import asyncio
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, date
from pathlib import Path
from typing import Optional

import secrets

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from gtfs_static import GTFSStatic
from gtfs_rt import GTFSRealtime
from peka_vm import PekaVM
from waste_schedule import WasteSchedule
from photos import PhotoManager, IMAGE_EXTS
from weather import Weather, DEFAULT_LAT, DEFAULT_LON
from fsutil import write_text_atomic
from calendar_ical import CalendarICal
from sports import Sports

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

BOARD_CONFIG_PATH = Path("board_config.json")
BOARDS_PATH       = Path("boards.json")
MAX_DEPARTURES_PER_STOP = 20
MAX_BOARDS        = 3


def _initial_theme() -> str:
    dark_from, dark_until = 21, 7
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            t = cfg.get("theme", {})
            dark_from = int(t.get("dark_from", 21))
            dark_until = int(t.get("dark_until", 7))
        except Exception:
            pass
    h = datetime.now().hour
    if dark_from > dark_until:      # okres ciemny przechodzi przez północ
        dark = h >= dark_from or h < dark_until
    elif dark_from < dark_until:    # okres ciemny w obrębie jednej doby
        dark = dark_from <= h < dark_until
    else:
        dark = False
    return "dark" if dark else "light"

_current_theme: str = _initial_theme()
_theme_subscribers: list[asyncio.Queue] = []

# Tablice (a'la HA dashboard) — układ + aktywna tablica
_board_subscribers: list[asyncio.Queue] = []

_http_security = HTTPBasic()

gtfs_static    = GTFSStatic()
gtfs_rt        = GTFSRealtime()
peka_vm        = PekaVM()
waste_schedule = WasteSchedule()
photos         = PhotoManager()
weather        = Weather()
calendar       = CalendarICal()
sports_data    = Sports()


class ConfigCorruptError(Exception):
    """board_config.json istnieje, ale nie da się go odczytać / sparsować."""


def _get_config_password() -> str:
    """Wczytaj hasło do config-page z board_config.json.

    Domyślne "admin" tylko dla braku pliku lub braku klucza (pierwsze uruchomienie).
    Uszkodzony plik → ConfigCorruptError (nie wolno cofać hasła do domyślnego).
    """
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            pwd = cfg.get("config_password", "")
        except Exception as e:
            log.error("Uszkodzony board_config.json: %s", e)
            raise ConfigCorruptError(str(e)) from e
        if pwd:
            return str(pwd)
    return "admin"  # domyślne, jeśli brak konfiguracji


def verify_auth(credentials: HTTPBasicCredentials = Depends(_http_security)):
    """Dependency sprawdzające HTTP Basic Auth dla config-page."""
    try:
        correct_password = _get_config_password()
    except ConfigCorruptError:
        raise HTTPException(
            status_code=503,
            detail="Konfiguracja uszkodzona — popraw board_config.json",
        )
    correct_username = "peka"
    ok = (
        secrets.compare_digest(credentials.username.encode(), correct_username.encode())
        and secrets.compare_digest(credentials.password.encode(), correct_password.encode())
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nieprawidłowe hasło",
            headers={"WWW-Authenticate": 'Basic realm="PEKA Board Config"'},
        )
    return credentials


# ── Tablice ─────────────────────────────────────────────────────────────────────

def _default_boards() -> dict:
    return {"active": 0, "boards": []}


def load_boards() -> dict:
    if BOARDS_PATH.exists():
        try:
            data = json.loads(BOARDS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("boards"), list):
                data.setdefault("active", 0)
                return data
        except Exception as e:
            log.warning("Błąd wczytywania boards.json: %s", e)
    return _default_boards()


def save_boards(data: dict):
    write_text_atomic(BOARDS_PATH, json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


async def _broadcast_boards(event: dict):
    """Wyślij event do wszystkich subskrybentów strumienia tablic (SSE)."""
    for q in _board_subscribers:
        await q.put(event)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Startuję PEKA Board…")
    try:
        await asyncio.to_thread(gtfs_static.ensure_loaded)
    except Exception as e:
        log.error("Błąd ładowania GTFS: %s", e)
    try:
        await asyncio.to_thread(waste_schedule.ensure_loaded, "V")
    except Exception as e:
        log.error("Błąd ładowania harmonogramu wywozów: %s", e)
    try:
        photos.load_config()
        weather.load_config()
        calendar.load_config()
        sports_data.load_config()
    except Exception as e:
        log.error("Błąd ładowania konfiguracji: %s", e)
    tasks = [
        asyncio.create_task(_gtfs_watcher()),
        asyncio.create_task(_theme_watcher()),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()


app = FastAPI(title="PEKA Board", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


async def _theme_watcher():
    global _current_theme
    last_expected = _initial_theme()
    try:
        while True:
            await asyncio.sleep(60)
            expected = _initial_theme()
            # Reaguj tylko na zmianę harmonogramu (granica godziny / edycja godzin),
            # żeby nie cofać ręcznego przełączenia motywu.
            if expected == last_expected:
                continue
            last_expected = expected
            if expected != _current_theme:
                _current_theme = expected
                for q in _theme_subscribers:
                    await q.put(expected)
                log.info("Auto-zmiana motywu → %s", expected)
    except asyncio.CancelledError:
        log.debug("Theme watcher zatrzymany.")


async def _gtfs_watcher():
    last_night_check: Optional[date] = None
    try:
        while True:
            await asyncio.sleep(3600)
            try:
                today = date.today()
                if (gtfs_static._feed_start_date is None
                        or gtfs_static._feed_end_date is None
                        or not (gtfs_static._feed_start_date <= today
                                <= gtfs_static._feed_end_date)):
                    log.info("Paczka GTFS wygasła — pobieram nową…")
                    # Pobieranie + parsowanie trwa kilkanaście sekund — nie może
                    # blokować event loopu, na którym żyją strumienie SSE.
                    # Wykluczalność między wątkami zapewnia teraz GTFSStatic._build_lock.
                    await asyncio.to_thread(gtfs_static.ensure_loaded)
                    s0, e0 = gtfs_static._feed_start_date, gtfs_static._feed_end_date
                    if s0 is not None and e0 is not None and s0 <= date.today() <= e0:
                        log.info("Paczka GTFS zaktualizowana automatycznie.")
                    else:
                        log.warning("Brak paczki GTFS obejmującej dzisiejszą datę — spróbuję ponownie.")
                else:
                    log.debug("Paczka GTFS aktualna do %s.", gtfs_static._feed_end_date)

                # Nocna weryfikacja: raz na dobę, przy pierwszym ticku w oknie 03:00–04:59
                now = datetime.now()
                if 3 <= now.hour < 5 and last_night_check != today:
                    found_new = await asyncio.to_thread(gtfs_static.check_for_new_package)
                    last_night_check = today
                    if found_new:
                        log.info("GTFS: nocna weryfikacja — wgrano nową paczkę.")
                    else:
                        log.info("GTFS: nocna weryfikacja — brak zmian.")
            except Exception as e:
                log.error("Błąd auto-aktualizacji GTFS: %s", e)
    except asyncio.CancelledError:
        log.debug("GTFS watcher zatrzymany.")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    boards = load_boards()
    return templates.TemplateResponse(request, "index.html", {
        "has_boards": bool(boards.get("boards")),
        "theme":      _current_theme,
    })


@app.get("/light")
async def dashboard_light():
    global _current_theme
    _current_theme = "light"
    for q in _theme_subscribers:
        await q.put("light")
    return RedirectResponse("/", status_code=302)


@app.get("/dark")
async def dashboard_dark():
    global _current_theme
    _current_theme = "dark"
    for q in _theme_subscribers:
        await q.put("dark")
    return RedirectResponse("/", status_code=302)


@app.get("/set-theme")
async def set_theme(theme: str = "dark"):
    global _current_theme
    if theme not in ("dark", "light"):
        return JSONResponse({"error": "Nieprawidłowy motyw"}, status_code=400)
    _current_theme = theme
    for q in _theme_subscribers:
        await q.put(theme)
    log.info("Zmiana motywu na: %s", theme)
    return {"ok": True, "theme": theme}


@app.get("/api/theme-stream")
async def theme_stream():
    queue: asyncio.Queue = asyncio.Queue()
    _theme_subscribers.append(queue)

    async def generator():
        try:
            yield f"data: {_current_theme}\n\n"
            while True:
                t = await queue.get()
                yield f"data: {t}\n\n"
        finally:
            _theme_subscribers.remove(queue)

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/config-page", response_class=HTMLResponse)
async def config_page(request: Request, _auth=Depends(verify_auth)):
    return templates.TemplateResponse(request, "config.html", {})


# ── Tablice (dashboard a'la HA) ────────────────────────────────────────────────

@app.get("/api/boards")
async def api_get_boards():
    """Pełna konfiguracja tablic (edytor + viewer)."""
    return load_boards()


@app.post("/api/boards")
async def api_save_boards(request: Request, _auth=Depends(verify_auth)):
    """Zapisz układ tablic i powiadom kioski przez SSE (reload)."""
    data = await request.json()
    if not isinstance(data, dict) or not isinstance(data.get("boards"), list):
        return JSONResponse({"error": "Oczekiwano obiektu z listą 'boards'"}, status_code=400)
    boards = data["boards"][:MAX_BOARDS]
    active = int(data.get("active", 0))
    active = max(0, min(active, len(boards) - 1)) if boards else 0
    cfg = {
        "active": active,
        "boards": boards,
    }
    try:
        save_boards(cfg)
    except OSError as e:
        log.error("Błąd zapisu boards.json: %s", e)
        return JSONResponse({"error": f"Nie można zapisać pliku: {e}"}, status_code=500)
    await _broadcast_boards({"type": "reload", "active": active})
    return {"ok": True, "count": len(boards), "active": active}


@app.get("/api/active-board")
async def api_get_active_board():
    return {"active": load_boards().get("active", 0)}


@app.post("/api/active-board")
async def api_set_active_board(request: Request):
    """Ustaw aktywną tablicę. Body: {"index": N} lub {"delta": +1/-1}.

    Bez auth — żeby keypad / timer / zdalne wywołania były proste w sieci lokalnej.
    """
    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict):
        return JSONResponse({"error": "Oczekiwano obiektu JSON"}, status_code=400)
    cfg = load_boards()
    n = len(cfg.get("boards", []))
    if n == 0:
        return JSONResponse({"error": "Brak skonfigurowanych tablic"}, status_code=409)
    try:
        cur = int(cfg.get("active", 0))
    except (TypeError, ValueError):
        cur = 0
    try:
        if "index" in data:
            new = int(data["index"])
        elif "delta" in data:
            new = cur + int(data["delta"])
        else:
            return JSONResponse({"error": "Podaj 'index' lub 'delta'"}, status_code=400)
    except (TypeError, ValueError):
        return JSONResponse({"error": "'index' / 'delta' musi być liczbą całkowitą"}, status_code=400)
    new = new % n  # zawijanie (next/prev działa w pętli)
    if new == cur:
        return {"ok": True, "active": new}  # bez zapisu na kartę SD i bez broadcastu
    cfg["active"] = new
    try:
        save_boards(cfg)
    except OSError as e:
        log.error("Błąd zapisu boards.json: %s", e)
        return JSONResponse({"error": f"Nie można zapisać pliku: {e}"}, status_code=500)
    await _broadcast_boards({"type": "active", "active": new})
    log.info("Aktywna tablica → %d", new)
    return {"ok": True, "active": new}


@app.get("/api/board-stream")
async def board_stream():
    """SSE — wypycha zmiany aktywnej tablicy oraz zapisy układu (kalka theme_stream)."""
    queue: asyncio.Queue = asyncio.Queue()
    _board_subscribers.append(queue)

    async def generator():
        try:
            yield f"data: {json.dumps({'type': 'active', 'active': load_boards().get('active', 0)})}\n\n"
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            _board_subscribers.remove(queue)

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Ustawienia ogólne (sport / zdjęcia / kalendarz) ────────────────────────────

@app.get("/api/board-settings")
async def api_get_board_settings(_auth=Depends(verify_auth)):
    """Zwróć edytowalne sekcje board_config.json (bez hasła)."""
    cfg: dict = {}
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    weather_cfg = cfg.get("weather", {})
    if not isinstance(weather_cfg, dict):
        weather_cfg = {}
    return {
        "sports":   cfg.get("sports",   {}),
        "photos":   cfg.get("photos",   {}),
        "calendar": cfg.get("calendar", {}),
        "weather":  {"lat": weather_cfg.get("lat", DEFAULT_LAT),
                     "lon": weather_cfg.get("lon", DEFAULT_LON)},
        "theme":    cfg.get("theme",    {"dark_from": 21, "dark_until": 7}),
    }


@app.post("/api/board-settings")
async def api_save_board_settings(request: Request, _auth=Depends(verify_auth)):
    """Zapisz sekcje konfiguracyjne do board_config.json i przeładuj moduły."""
    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict):
        return JSONResponse({"error": "Oczekiwano obiektu JSON"}, status_code=400)
    # Wczytaj istniejący config lub zacznij od pustego słownika
    cfg: dict = {}
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(cfg, dict):
                raise ValueError("oczekiwano obiektu JSON")
        except Exception as e:
            log.error("Uszkodzony board_config.json — nie nadpisuję: %s", e)
            return JSONResponse(
                {"error": "Plik board_config.json jest uszkodzony — popraw go ręcznie"},
                status_code=500)
    # Nadpisz przesłane sekcje
    for section in ("sports", "photos", "calendar", "weather", "theme"):
        if section in data:
            cfg[section] = data[section]
    # Źródło Synology Photos zostało usunięte — nie zostawiaj starego passphrase w pliku
    cfg.pop("synology", None)
    # Hasło — tylko jeśli niepuste
    if data.get("config_password"):
        cfg["config_password"] = data["config_password"]
    try:
        write_text_atomic(
            BOARD_CONFIG_PATH,
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as e:
        log.error("Błąd zapisu board_config.json: %s", e)
        return JSONResponse({"error": f"Nie można zapisać pliku: {e}"}, status_code=500)
    # Przeładuj wszystkie moduły
    try:
        photos.load_config()
        weather.load_config()
        calendar.load_config()
        sports_data.load_config()
    except Exception as e:
        log.warning("Błąd przeładowania po zapisie ustawień: %s", e)
    return {"ok": True}


@app.get("/api/stops/search")
def search_stops(q: str = ""):
    if len(q) < 2:
        return []
    try:
        gtfs_static.ensure_loaded()
        return gtfs_static.search_stops(q)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/debug/rt")
def api_debug_rt(stop: str = "", _auth=Depends(verify_auth)):
    """Diagnostyka RT: porównaj trip_idy z RT feedu z overnight odjazdami na przystanku."""
    try:
        gtfs_rt.refresh_if_stale()
        overnight_trips = []
        if stop:
            gtfs_static.ensure_loaded()
            deps = gtfs_static.get_departures_for_stop(stop, limit=20)
            overnight_trips = [
                {
                    "trip_id": d["trip_id"],
                    "rt_id":   d["trip_id"].replace("prev_", "", 1),
                    "line":    d["line"],
                    "time":    d["scheduled_departure_str"],
                    "found_in_rt": d["trip_id"].replace("prev_", "", 1) in gtfs_rt._trip_vehicles,
                }
                for d in deps if d.get("overnight")
            ]
        sample_vehicles = [
            {"trip_id": tid, "label": lbl, "vehicle_id": vid}
            for tid, (lbl, vid, _) in list(gtfs_rt._trip_vehicles.items())[:30]
        ]
        return {"rt_count": len(gtfs_rt._trip_vehicles), "rt_vehicles": sample_vehicles,
                "overnight_departures": overnight_trips,
                "overnight_mapped": len(getattr(gtfs_static, "_overnight_trip_map", {}))}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/stops/bollards")
def get_bollards(stop_name: str = ""):
    if not stop_name:
        return []
    try:
        gtfs_static.ensure_loaded()
        return gtfs_static.get_bollards_for_stop(stop_name)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


def build_stop_departures(symbol: str, rows: int) -> list[dict]:
    """Pobierz i wzbogać odjazdy dla jednego słupka (encja 'transit')."""
    rows_per_bollard = max(1, min(5, int(rows)))
    deps = gtfs_static.get_departures_for_stop(symbol, limit=MAX_DEPARTURES_PER_STOP)

    try:
        gtfs_rt.enrich_departures(deps, gtfs_static)
    except Exception as e:
        log.warning("RT enrich błąd: %s", e)

    try:
        peka_vm.enrich_missing(deps, symbol)
    except Exception as e:
        log.warning("VM enrich błąd: %s", e)

    for dep in deps:
        if not dep.get("realtime"):
            dep["current_stop"] = "brak danych"
        vid = dep.get("vehicle_id", "")
        static_info = gtfs_static.get_vehicle_info(vid) if vid else {}
        dep["vehicle_info"] = static_info if static_info else dep.get("vehicle_info", {})
        dep["minutes"] = _calc_minutes(
            dep["scheduled_departure"],
            dep.get("delay_seconds"),
            dep.get("scheduled_departure_str"),
        )

    return deps[:rows_per_bollard]


@app.get("/api/departures/{symbol}")
def api_departures_stop(symbol: str, rows: int = 3):
    """Odjazdy dla pojedynczego słupka — encja 'transit' na tablicy."""
    if not symbol:
        return JSONResponse({"error": "Brak symbolu słupka"}, status_code=400)
    try:
        gtfs_static.ensure_loaded()
    except Exception as e:
        log.error("GTFS nie załadowany: %s", e)
        return JSONResponse({"error": str(e)}, status_code=503)
    rows_per_bollard = max(1, min(5, int(rows)))
    deps = build_stop_departures(symbol, rows_per_bollard)
    return {
        "symbol":           symbol,
        "departures":       deps,
        "rows_per_bollard": rows_per_bollard,
        "error":            None,
    }


@app.get("/api/board-config")
async def api_board_config():
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            photos_cfg = cfg.get("photos", {})
            return {"photo_interval_min": int(photos_cfg.get("photo_interval_min", 5))}
        except Exception:
            pass
    return {"photo_interval_min": 5}


@app.get("/api/calendar")
def api_calendar():
    try:
        return calendar.get_upcoming(days_ahead=30)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/weather")
def api_weather():
    try:
        return weather.get_all()
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports")
def api_sports():
    try:
        if sports_data.is_disabled:
            return {"disabled": True}
        if not sports_data.is_configured:
            return {"soccer": [], "nfl": [], "mlb": [], "nfl_team": "", "mlb_team": ""}
        return sports_data.get_all()
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/soccer-leagues")
def api_soccer_leagues():
    try:
        return sports_data.get_soccer_leagues()
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/soccer-league")
def api_soccer_league_info(id: str):
    """Zwróć nazwę ligi soccer na podstawie ID ESPN (np. eng.1, ned.2)."""
    if not re.fullmatch(r"[a-z0-9._-]{1,40}", id):
        return JSONResponse({"error": "Nieprawidłowe ID ligi"}, status_code=400)
    try:
        for lg in sports_data.get_soccer_leagues():
            if lg.get("id") == id:
                return {"id": id, "name": lg.get("name")}
        # Fallback: nie znaleziono w liście lig — zapytaj bezpośrednio standings
        url = f"https://site.api.espn.com/apis/v2/sports/soccer/{id}/standings"
        data = sports_data._espn_get(url)
        if not data:
            return JSONResponse({"error": "not found"}, status_code=404)
        name = data.get("name") or data.get("shortName") or id
        return {"id": id, "name": name}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/nfl-teams")
def api_nfl_teams():
    try:
        return sports_data.get_team_suggestions("nfl")
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/mlb-teams")
def api_mlb_teams():
    try:
        return sports_data.get_team_suggestions("mlb")
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/soccer-teams")
def api_soccer_teams(league: str = ""):
    try:
        if not league:
            return []
        return sports_data.get_team_suggestions("soccer", league)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/sports/scores")
def api_sports_scores():
    """Zwróć ostatni i następny mecz dla każdej drużyny."""
    try:
        if sports_data.is_disabled:
            return {}
        if not sports_data.is_configured:
            return {}
        return sports_data.get_scores()
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/photo/random")
def api_photo_random():
    if not photos.is_configured:
        return JSONResponse({"error": "Źródło zdjęć nie skonfigurowane"}, status_code=503)
    photo = photos.get_random_photo()
    if not photo:
        return JSONResponse({"error": "Brak zdjęć"}, status_code=404)
    return photo


@app.get("/api/photo/local/{filename}")
def api_photo_local(filename: str):
    """Serwuj zdjęcie z lokalnego folderu."""
    from fastapi.responses import FileResponse
    # Zabezpieczenie przed path traversal
    if "/" in filename or "\\" in filename or filename in (".", ".."):
        return JSONResponse({"error": "Nieprawidłowa nazwa pliku"}, status_code=400)
    if photos.local_path is None:
        return JSONResponse({"error": "Lokalny folder nie skonfigurowany"}, status_code=503)
    file_path = photos.local_path / filename
    if file_path.resolve().parent != photos.local_path.resolve():
        return JSONResponse({"error": "Nieprawidłowa nazwa pliku"}, status_code=400)
    if file_path.suffix.lower() not in IMAGE_EXTS:
        return JSONResponse({"error": "Nieobsługiwany typ pliku"}, status_code=400)
    if not file_path.is_file():
        return JSONResponse({"error": "Nie znaleziono pliku"}, status_code=404)
    return FileResponse(str(file_path))


@app.get("/api/waste")
def api_waste():
    try:
        waste_schedule.ensure_loaded(rejon="V")
        return waste_schedule.get_upcoming(days_ahead=4)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/waste/status")
def api_waste_status():
    return waste_schedule.status()


@app.post("/api/waste/refresh")
async def api_waste_refresh(_auth=Depends(verify_auth)):
    """Wymuś ponowne pobranie harmonogramu wywozów ze źródła."""
    return await asyncio.to_thread(waste_schedule.refresh, "V")


@app.get("/api/status")
async def api_status():
    return {
        "waste_loaded_at":  waste_schedule.status()["loaded_at"],
        "waste_checked_at": waste_schedule.status()["checked_at"],
        "gtfs_valid_from":  str(gtfs_static._feed_start_date or "—"),
        "gtfs_valid_until": str(gtfs_static._feed_end_date   or "—"),
        "gtfs_loaded":      gtfs_static._loaded,
        "rt_last_update":   gtfs_rt.last_update,
        "rt_error":         gtfs_rt.error,
        "vm_last_update":   peka_vm.last_update,
        "vm_error":         peka_vm.error,
        "time":             datetime.now().strftime("%H:%M:%S"),
    }


def _calc_minutes(scheduled: str, delay_seconds: Optional[int],
                  scheduled_str: Optional[str] = None) -> int:
    try:
        from datetime import date, timedelta
        now = datetime.now()
        time_str = scheduled_str if scheduled_str else scheduled
        parts = time_str.split(":")
        h = int(parts[0])
        m = int(parts[1])
        s = int(parts[2]) if len(parts) > 2 else 0
        base = now.replace(hour=0, minute=0, second=0, microsecond=0)
        dep_dt = base + timedelta(hours=h, minutes=m, seconds=s)
        diff = (dep_dt - now).total_seconds()
        if diff < -43200:
            dep_dt += timedelta(days=1)
            diff = (dep_dt - now).total_seconds()
        if delay_seconds is not None:
            dep_dt += timedelta(seconds=delay_seconds)
            diff = (dep_dt - now).total_seconds()
        if diff < -60:
            return -1
        return max(0, int(diff // 60))
    except Exception:
        return -1
