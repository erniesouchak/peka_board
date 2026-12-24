from __future__ import annotations
"""
main.py – FastAPI backend tablicy PEKA
"""

import asyncio
import ipaddress
import json
import logging
import os
import re
import time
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
from starlette.datastructures import MutableHeaders

from gtfs_static import GTFSStatic
from gtfs_rt import GTFSRealtime
from peka_vm import PekaVM
from waste_schedule import WasteSchedule
from photos import PhotoManager, PhotoPathError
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
# Identyfikator tego uruchomienia serwera — tablica przeładowuje się, gdy się zmieni
APP_VERSION       = secrets.token_hex(8)

# Domyślne godziny trybu ciemnego (jedno źródło prawdy; settings page bierze je z /api/board-settings)
DEFAULT_THEME = {"dark_from": 21, "dark_until": 7}


def _theme_hours(cfg: dict) -> dict:
    """Godziny trybu ciemnego z konfiguracji; brakujące lub błędne klucze → DEFAULT_THEME."""
    t = cfg.get("theme") if isinstance(cfg, dict) else None
    if not isinstance(t, dict):
        t = {}
    hours = dict(DEFAULT_THEME)
    for key in DEFAULT_THEME:
        try:
            hours[key] = int(t[key])
        except (KeyError, TypeError, ValueError):
            pass
    return hours


def _initial_theme() -> str:
    cfg: dict = {}
    if BOARD_CONFIG_PATH.exists():
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    hours = _theme_hours(cfg)
    dark_from, dark_until = hours["dark_from"], hours["dark_until"]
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
_http_security_opt = HTTPBasic(auto_error=False)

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


# ── Adresy kiosku (kiosk_ips) ───────────────────────────────────────────────────
# Opcjonalne ograniczenie czterech endpointów bez hasła (/light, /dark, /set-theme,
# POST /api/active-board) do adresów kiosku. Brak ustawienia lub pusta lista = bez ograniczenia.
# Rozpoznajemy WYŁĄCZNIE request.client.host; X-Forwarded-For i podobne nagłówki są celowo
# ignorowane (można je podrobić). Za reverse proxy każdy klient wygląda jak proxy — to znane
# ograniczenie, nie jest tu rozwiązywane.

# Sparsowane sieci z board_config.json; None = brak ograniczenia. Odświeżane przez _load_kiosk_ips()
# przy starcie i po każdym zapisie ustawień (POST /api/board-settings).
_kiosk_networks: Optional[list] = None


def _parse_kiosk_ips(raw) -> tuple[list, list]:
    """Zamień listę napisów (adres lub CIDR) na sieci; zwróć (sieci, błędne_wpisy)."""
    networks, bad = [], []
    for entry in raw:
        try:
            if not isinstance(entry, str):
                raise ValueError("oczekiwano napisu")
            networks.append(ipaddress.ip_network(entry.strip(), strict=False))
        except ValueError:
            bad.append(entry)
    return networks, bad


def _load_kiosk_ips() -> None:
    """Wczytaj kiosk_ips z board_config.json do cache; błędne wpisy pomiń z ostrzeżeniem."""
    global _kiosk_networks
    _kiosk_networks = None
    if not BOARD_CONFIG_PATH.exists():
        return
    try:
        cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        log.warning("kiosk_ips: nie można odczytać board_config.json (%s) — bez ograniczenia", e)
        return
    raw = cfg.get("kiosk_ips") if isinstance(cfg, dict) else None
    if raw is None or raw == []:
        return
    if not isinstance(raw, list):
        log.warning("kiosk_ips: oczekiwano listy, jest %s — ustawienie ignorowane, bez ograniczenia",
                    type(raw).__name__)
        return
    networks, bad = _parse_kiosk_ips(raw)
    for entry in bad:
        log.warning("kiosk_ips: pomijam nieprawidłowy wpis %r", entry)
    if not networks:
        log.warning("kiosk_ips: brak poprawnych wpisów — ustawienie ignorowane, bez ograniczenia")
        return
    _kiosk_networks = networks


def _credentials_ok(credentials: Optional[HTTPBasicCredentials]) -> bool:
    """Czy dane Basic auth są poprawne (te same co w verify_auth); bez wyjątków."""
    if credentials is None:
        return False
    try:
        correct_password = _get_config_password()
    except ConfigCorruptError:
        return False
    return (
        secrets.compare_digest(credentials.username.encode(), b"peka")
        and secrets.compare_digest(credentials.password.encode(), correct_password.encode())
    )


def _kiosk_allowed(request: Request, credentials: Optional[HTTPBasicCredentials]) -> bool:
    """Brak ograniczenia, adres kiosku / loopback albo poprawne hasło."""
    if _kiosk_networks is None:
        return True
    try:
        addr = ipaddress.ip_address(request.client.host if request.client else "")
        # Serwer nasłuchujący na IPv6 widzi klientów IPv4 jako ::ffff:a.b.c.d
        mapped = getattr(addr, "ipv4_mapped", None)
        if mapped is not None:
            addr = mapped
        if addr.is_loopback or any(addr in net for net in _kiosk_networks):
            return True
    except ValueError:
        pass  # np. host testowy / gniazdo unix — nie jest adresem kiosku
    return _credentials_ok(credentials)


def require_kiosk_get(request: Request, credentials=Depends(_http_security_opt)):
    """Dependency dla GET /light, /dark, /set-theme: 401 + WWW-Authenticate (okno hasła w przeglądarce)."""
    if not _kiosk_allowed(request, credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Dostęp tylko z adresu kiosku lub po podaniu hasła",
            headers={"WWW-Authenticate": 'Basic realm="PEKA Board Config"'},
        )


_load_kiosk_ips()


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


# Aktywna tablica żyje tylko w pamięci (przełączanie z keypada nie zapisuje nic na kartę SD).
# `active` w boards.json to tablica domyślna — wartość początkowa po starcie.
_active_board: int = 0


def _clamp_active(value, n: int) -> int:
    """Zawęź indeks tablicy do 0..n-1 (n == 0 → 0); wartość nieliczbowa → 0."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(value, n - 1)) if n > 0 else 0


def _load_active_board():
    """Ustaw aktywną tablicę na domyślną z boards.json."""
    global _active_board
    data = load_boards()
    _active_board = _clamp_active(data.get("active", 0), len(data["boards"]))


_load_active_board()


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


class NoCacheAssets:
    """Cache-Control: no-cache dla HTML, JS i CSS, żeby po wdrożeniu przeglądarka wzięła nowe pliki.

    JS/CSS rozpoznawane po ścieżce, bo odpowiedź 304 ze StaticFiles nie ma Content-Type.
    Czyste ASGI, bo @app.middleware("http") opakowuje także strumienie SSE.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        async def send_no_cache(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if (scope["path"].endswith((".js", ".css", ".html"))
                        or headers.get("content-type", "").startswith("text/html")):
                    headers["Cache-Control"] = "no-cache"
            await send(message)

        await self.app(scope, receive, send_no_cache)


app = FastAPI(title="PEKA Board", lifespan=lifespan)
app.add_middleware(NoCacheAssets)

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


@app.get("/light", dependencies=[Depends(require_kiosk_get)])
async def dashboard_light():
    global _current_theme
    _current_theme = "light"
    for q in _theme_subscribers:
        await q.put("light")
    return RedirectResponse("/", status_code=302)


@app.get("/dark", dependencies=[Depends(require_kiosk_get)])
async def dashboard_dark():
    global _current_theme
    _current_theme = "dark"
    for q in _theme_subscribers:
        await q.put("dark")
    return RedirectResponse("/", status_code=302)


@app.get("/set-theme", dependencies=[Depends(require_kiosk_get)])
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
    """Pełna konfiguracja tablic (edytor + viewer); `active` = bieżąca tablica z pamięci."""
    data = load_boards()
    n = len(data["boards"])
    data["default_active"] = _clamp_active(data.get("active", 0), n)  # tablica domyślna z pliku
    data["active"]         = _clamp_active(_active_board, n)
    return data


@app.post("/api/boards")
async def api_save_boards(request: Request, _auth=Depends(verify_auth)):
    """Zapisz układ tablic i powiadom kioski przez SSE (reload)."""
    data = await request.json()
    if not isinstance(data, dict) or not isinstance(data.get("boards"), list):
        return JSONResponse({"error": "Oczekiwano obiektu z listą 'boards'"}, status_code=400)
    global _active_board
    boards = data["boards"][:MAX_BOARDS]
    n = len(boards)
    # Do pliku trafia tablica domyślna: jawne `default_active` albo dotychczasowa z pliku.
    # Pole `active` z edytora (zakładka, którą akurat edytowano) jest ignorowane —
    # nie nadpisuje ani domyślnej, ani tablicy aktualnie wyświetlanej na kiosku.
    try:
        default = (int(data["default_active"]) if "default_active" in data
                   else int(load_boards().get("active", 0)))
    except (TypeError, ValueError):
        return JSONResponse({"error": "'default_active' musi być liczbą całkowitą"}, status_code=400)
    cfg = {
        "active": _clamp_active(default, n),
        "boards": boards,
    }
    try:
        save_boards(cfg)
    except OSError as e:
        log.error("Błąd zapisu boards.json: %s", e)
        return JSONResponse({"error": f"Nie można zapisać pliku: {e}"}, status_code=500)
    _active_board = active = _clamp_active(_active_board, n)  # usunięcie tablic może wyprowadzić poza zakres
    await _broadcast_boards({"type": "reload", "active": active})
    return {"ok": True, "count": n, "active": active}


@app.get("/api/active-board")
async def api_get_active_board():
    n = len(load_boards()["boards"])
    return {"active": _clamp_active(_active_board, n)}


@app.post("/api/active-board")
async def api_set_active_board(request: Request, credentials=Depends(_http_security_opt)):
    """Ustaw aktywną tablicę. Body: {"index": N} lub {"delta": +1/-1}.

    Bez hasła, o ile nie ustawiono kiosk_ips (wtedy tylko adresy kiosku lub poprawne Basic auth).
    """
    # 403 bez WWW-Authenticate: wołane ze skryptu strony — obcy widz nie dostaje okna hasła
    if not _kiosk_allowed(request, credentials):
        return JSONResponse({"error": "Zmiana tablicy tylko z adresu kiosku"}, status_code=403)
    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict):
        return JSONResponse({"error": "Oczekiwano obiektu JSON"}, status_code=400)
    global _active_board
    n = len(load_boards()["boards"])
    if n == 0:
        return JSONResponse({"error": "Brak skonfigurowanych tablic"}, status_code=409)
    cur = _clamp_active(_active_board, n)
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
        return {"ok": True, "active": new}  # bez broadcastu
    _active_board = new  # tylko w pamięci — boards.json się nie zmienia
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
            n = len(load_boards()["boards"])
            yield f"data: {json.dumps({'type': 'active', 'active': _clamp_active(_active_board, n)})}\n\n"
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            _board_subscribers.remove(queue)

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Ustawienia ogólne (sport / zdjęcia / kalendarz) ────────────────────────────

@app.get("/api/board-settings")
async def api_get_board_settings(request: Request, _auth=Depends(verify_auth)):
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
        "theme":    _theme_hours(cfg),
        "kiosk_ips": cfg.get("kiosk_ips") if isinstance(cfg.get("kiosk_ips"), list) else [],
        "client_ip": request.client.host if request.client else "",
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
    # Adresy kiosku: lista adresów / sieci CIDR; jeden zły wpis = 400 i nic nie jest zapisane
    if "kiosk_ips" in data:
        raw_ips = data["kiosk_ips"]
        if not isinstance(raw_ips, list):
            return JSONResponse({"error": "Adresy kiosku muszą być listą"}, status_code=400)
        _, bad = _parse_kiosk_ips(raw_ips)
        if bad:
            return JSONResponse(
                {"error": f"Nieprawidłowy adres kiosku: {bad[0]!r} (podaj adres IP lub sieć, np. 192.168.1.0/24)"},
                status_code=400)
        cfg["kiosk_ips"] = [e.strip() for e in raw_ips]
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
    _load_kiosk_ips()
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
            dep.get("departure_ts"),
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
        # Fallback: nie znaleziono w liście lig — nazwa z tabeli ligi (cache 24h w sports.py)
        name = sports_data.get_soccer_league_name(id)
        if not name:
            return JSONResponse({"error": "not found"}, status_code=404)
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


@app.get("/api/photo/local/{rel_path:path}")
def api_photo_local(rel_path: str):
    """Serwuj zdjęcie z lokalnego folderu (także z podfolderów; ścieżka względna)."""
    from fastapi.responses import FileResponse
    try:
        file_path = photos.resolve_local(rel_path)
    except PhotoPathError as e:
        return JSONResponse({"error": e.message}, status_code=e.status)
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


# Po jakim czasie od ostatniego udanego pobrania dane widgetu uznajemy za nieaktualne
# (wyraźnie dłużej niż zwykły odstęp odświeżania modułu, żeby pojedyncza nieudana
# próba nie zapalała znacznika na tablicy).
STALE_AFTER = {
    "weather":  2 * 3600,        # odświeżanie co 30 min
    "calendar": 3 * 3600,        # co godzinę
    "sports":   3 * 3600,        # co godzinę
    "waste":    14 * 86400,      # źródło sprawdzane co 7 dni
    "transit":  5 * 60,          # dane na żywo co minutę
}


def _data_age() -> dict:
    """Wiek danych per typ widgetu: {typ: {"ts": czas ostatniego udanego pobrania, "stale": bool}}.

    ts == None (nigdy nie pobrano / moduł nieskonfigurowany) nie jest „nieaktualne” —
    taki widget sam pokazuje stan pusty albo błąd.
    """
    now = time.time()
    sources = {
        "weather":  weather.last_success_ts,
        "calendar": calendar.last_success_ts,
        "sports":   sports_data.last_success_ts,
        "waste":    waste_schedule.last_success_ts,
        "transit":  gtfs_rt.last_success_ts,
    }
    result = {
        kind: {"ts": ts, "stale": ts is not None and now - ts > STALE_AFTER[kind]}
        for kind, ts in sources.items()
    }
    # Rozkład jazdy po terminie ważności paczki też jest nieaktualny
    feed_end = gtfs_static._feed_end_date
    if feed_end is not None and date.today() > feed_end:
        result["transit"]["stale"] = True
    return result


@app.get("/api/version")
async def api_version():
    return JSONResponse({"version": APP_VERSION}, headers={"Cache-Control": "no-store"})


@app.get("/api/status")
async def api_status():
    return {
        "data_age":         _data_age(),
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
                  scheduled_str: Optional[str] = None,
                  departure_ts: Optional[float] = None) -> int:
    """Minuty do odjazdu (z opóźnieniem RT); -1 = już odjechał.

    Gdy znany jest bezwzględny czas odjazdu (departure_ts z gtfs_static), liczymy
    od niego — zgadywanie doby z samej godziny myli się dla kursów po północy.
    """
    if departure_ts is not None:
        diff = departure_ts + (delay_seconds or 0) - time.time()
        return -1 if diff < -60 else max(0, int(diff // 60))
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
