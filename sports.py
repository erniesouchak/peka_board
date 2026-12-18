"""
sports.py – dane sportowe dla PEKA Board

Źródła:
- NFL/MLB: ESPN nieoficjalne API
- Piłka nożna (Championship, Eerste Divisie): ESPN nieoficjalne API

Konfiguracja w board_config.json:
{
  "sports": {
    "nfl_team":     "Seattle Seahawks",
    "nfl_division": "NFC West",
    "mlb_team":     "Seattle Mariners",
    "mlb_division": "West",
    "mlb_league":   "American League",
    "soccer": [
      {"league": "eng.2", "team": "Southampton",     "name": "Championship"},
      {"league": "ned.2", "team": "Vitesse",         "name": "Eerste Divisie"}
    ]
  }
}
"""

from __future__ import annotations

import gzip
import json
import logging
import time
from pathlib import Path
from typing import Optional

import requests

from fsutil import write_text_atomic

log = logging.getLogger(__name__)

BOARD_CONFIG_PATH = Path("board_config.json")
CACHE_PATH        = Path("sports_cache.json")
CACHE_TTL         = 3600  # 1 godzina
RETRY_AFTER_FAIL  = 300   # 5 minut do ponowienia po nieudanym odświeżeniu

ESPN_SOCCER   = "https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings"
ESPN_NFL      = "https://site.api.espn.com/apis/v2/sports/football/nfl/standings?level=3"
ESPN_MLB      = "https://site.api.espn.com/apis/v2/sports/baseball/mlb/standings?level=3"
ESPN_NFL_SCO  = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
ESPN_MLB_SCO  = "https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard"
ESPN_SOC_SCO  = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard"
ESPN_SOC_LEAGUES = "https://site.api.espn.com/apis/site/v2/leagues/dropdown?sport=soccer&limit=300"

SCORES_CACHE_TTL  = 120    # 2 minuty dla wyników
LEAGUES_CACHE_TTL = 86400  # 24h dla listy lig (rzadko się zmienia)

# BEZ User-Agent — Akamai (CDN ESPN) zwraca 403 dla podszytych UA przeglądarki;
# domyślny UA python-requests przechodzi (zweryfikowane 2026-08-05).
HEADERS = {
    "Accept-Encoding": "identity",
}


class Sports:
    def __init__(self):
        self._nfl_team:     str = ""
        self._nfl_division: str = "NFC West"
        self._mlb_team:     str = ""
        self._mlb_division: str = "West"
        self._mlb_league:   str = "American League"
        self._soccer:       list[dict] = []
        self._cache:        dict = {}
        self._last_fetch:   float = 0.0
        self._configured    = False
        self._enabled:      bool = True
        self._scores_cache:     dict = {}
        self._scores_fetch_ts:  float = 0.0
        self._leagues_cache:    list[dict] = []
        self._leagues_fetch_ts: float = 0.0

    def load_config(self):
        if not BOARD_CONFIG_PATH.exists():
            return
        try:
            cfg = json.loads(BOARD_CONFIG_PATH.read_text(encoding="utf-8"))
            sp = cfg.get("sports", {})
            self._nfl_team     = sp.get("nfl_team", "")
            self._nfl_division = sp.get("nfl_division", "NFC West")
            self._mlb_team     = sp.get("mlb_team", "")
            self._mlb_division = sp.get("mlb_division", "West")
            self._mlb_league   = sp.get("mlb_league", "American League")
            self._soccer       = sp.get("soccer", [])
            self._configured   = bool(self._nfl_team or self._mlb_team or self._soccer)
            self._enabled      = bool(sp.get("enabled", True))
            self._last_fetch   = 0.0
            self._cache        = {}
            self._scores_cache     = {}
            self._scores_fetch_ts  = 0.0
            try:
                CACHE_PATH.unlink(missing_ok=True)
            except Exception:
                pass
            if self._configured:
                log.info("Sports: NFL=%s MLB=%s soccer=%d",
                         self._nfl_team, self._mlb_team, len(self._soccer))
        except Exception as e:
            log.warning("Sports: błąd konfiguracji: %s", e)

    def ensure_fresh(self):
        if self._cache and time.time() - self._last_fetch < CACHE_TTL:
            return
        if CACHE_PATH.exists():
            try:
                cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
                if time.time() - cached.get("ts", 0) < CACHE_TTL:
                    self._cache = cached
                    self._last_fetch = cached["ts"]
                    if "nfl_division" in cached:
                        self._nfl_division = cached["nfl_division"]
                    if "mlb_division" in cached:
                        self._mlb_division = cached["mlb_division"]
                    return
            except Exception:
                pass
        self._fetch_all()

    def _fetch_all(self):
        prev  = self._cache or {}
        data  = {"ts": time.time(), "soccer": [], "nfl": [], "mlb": []}
        fresh = False  # czy cokolwiek udało się pobrać na świeżo

        # Piłka nożna — przy błędzie zostaw poprzedni wpis tej ligi
        for sc in self._soccer:
            result = self._fetch_soccer(sc["league"], sc["team"], sc.get("name", ""))
            if result:
                result["league_key"] = sc["league"]
                data["soccer"].append(result)
                fresh = True
            else:
                old = next((e for e in prev.get("soccer", [])
                            if e.get("league_key") == sc["league"]), None)
                if old:
                    data["soccer"].append(old)

        # NFL
        if self._nfl_team:
            data["nfl"] = self._fetch_nfl_division()
            if data["nfl"]:
                fresh = True
            elif prev.get("nfl"):
                data["nfl"] = prev["nfl"]

        # MLB
        if self._mlb_team:
            data["mlb"] = self._fetch_mlb_division()
            if data["mlb"]:
                fresh = True
            elif prev.get("mlb"):
                data["mlb"] = prev["mlb"]

        # Nic nie pobrano, a mamy stare dane — "stale beats no data":
        # zostaw poprzedni cache, nie zapisuj pliku, ponów za RETRY_AFTER_FAIL.
        if not fresh and prev:
            log.warning("Sports: odświeżenie nieudane, zachowuję poprzednie dane (ponowienie za %ds)",
                        RETRY_AFTER_FAIL)
            self._last_fetch = time.time() - CACHE_TTL + RETRY_AFTER_FAIL
            return

        # Nic nie pobrano i nie ma starych danych (np. zimny start przy awarii ESPN):
        # nie utrwalaj pustego wyniku na godzinę — ponów za RETRY_AFTER_FAIL.
        configured = bool(self._soccer or self._nfl_team or self._mlb_team)
        if not fresh and configured:
            data["nfl_division"] = self._nfl_division
            data["mlb_division"] = self._mlb_division
            self._cache = data
            self._last_fetch = time.time() - CACHE_TTL + RETRY_AFTER_FAIL
            return

        data["nfl_division"] = self._nfl_division
        data["mlb_division"] = self._mlb_division
        self._cache = data
        self._last_fetch = data["ts"]
        try:
            write_text_atomic(CACHE_PATH, json.dumps(data, ensure_ascii=False))
        except Exception as e:
            log.warning("Sports: błąd zapisu cache: %s", e)

    def _espn_get(self, url: str) -> Optional[dict]:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            content = r.content
            # Status sprawdzamy PRZED gzip-decompress — gzipnięte/ucięte ciało
            # błędu potrafi wysypać gzip.decompress i zgubić diagnostykę statusu.
            if r.status_code != 200:
                log.warning(
                    "ESPN: status %s dla %s (content-type=%s, len=%d): %s",
                    r.status_code, url[-40:], r.headers.get("Content-Type", "?"),
                    len(content), content[:120].decode("utf-8", errors="replace"),
                )
                return None
            if content[:2] == b'\x1f\x8b':
                content = gzip.decompress(content)
            try:
                return json.loads(content)
            except Exception:
                log.warning(
                    "ESPN: nieprawidłowy JSON mimo status %s dla %s (content-type=%s, len=%d): %s",
                    r.status_code, url[-40:], r.headers.get("Content-Type", "?"),
                    len(content), content[:120].decode("utf-8", errors="replace"),
                )
                return None
        except Exception as e:
            log.warning("ESPN: błąd %s: %s", url[-40:], e)
            return None

    def get_soccer_leagues(self) -> list[dict]:
        """Zwróć listę lig piłkarskich z ESPN, które mają tabelę (hasStandings).

        Cache w pamięci na LEAGUES_CACHE_TTL (24h) — lista lig zmienia się rzadko.
        Przy błędzie ESPN zwróć przeterminowany cache jeśli jest, inaczej [].
        """
        now = time.time()
        if self._leagues_cache and now - self._leagues_fetch_ts < LEAGUES_CACHE_TTL:
            return self._leagues_cache
        data = self._espn_get(ESPN_SOC_LEAGUES)
        if not data:
            return self._leagues_cache
        try:
            leagues = []
            for lg in data.get("leagues", []):
                has_standings = lg.get("season", {}).get("type", {}).get("hasStandings", False)
                if not has_standings:
                    continue
                slug = lg.get("slug", "")
                name = lg.get("name", "")
                if slug and name:
                    leagues.append({"id": slug, "name": name})
            leagues.sort(key=lambda x: x["name"])
            self._leagues_cache    = leagues
            self._leagues_fetch_ts = now
            return leagues
        except Exception as e:
            log.warning("Sports: błąd parsowania lig soccer: %s", e)
            return self._leagues_cache

    def _fetch_soccer(self, league: str, team_name: str, league_display: str) -> Optional[dict]:
        data = self._espn_get(ESPN_SOCCER.format(league=league))
        if not data:
            return None
        try:
            entries = data["children"][0]["standings"]["entries"]
            for e in entries:
                name = e["team"].get("displayName", "")
                if team_name.lower() in name.lower():
                    stats = {s["name"]: s.get("value", 0) for s in e.get("stats", [])}
                    return {
                        "league":        league_display or league,
                        "team":          name,
                        "rank":          int(stats.get("rank", 0)),
                        "played":        int(stats.get("gamesPlayed", 0)),
                        "wins":          int(stats.get("wins", 0)),
                        "draws":         int(stats.get("ties", 0)),
                        "losses":        int(stats.get("losses", 0)),
                        "goals_for":     int(stats.get("pointsFor", 0)),
                        "goals_against": int(stats.get("pointsAgainst", 0)),
                        "goal_diff":     int(stats.get("pointDifferential", 0)),
                        "points":        int(stats.get("points", 0)),
                    }
        except Exception as e:
            import traceback
            log.warning("Sports: błąd parsowania %s: %s\n%s", league, e, traceback.format_exc())
        return None

    def _fetch_nfl_division(self) -> list[dict]:
        data = self._espn_get(ESPN_NFL)
        if not data:
            return []
        try:
            # Próba iteracji po dywizjach (konferencja → dywizja → drużyny)
            for conf in data.get("children", []):
                for div in conf.get("children", []):
                    for e in div.get("standings", {}).get("entries", []):
                        name = e["team"].get("displayName", "")
                        if self._nfl_team.lower() not in name.lower():
                            continue
                        stats = {s["name"]: s.get("value", 0) for s in e.get("stats", [])}
                        self._nfl_division = div.get("name", self._nfl_division)
                        log.info("Sports: NFL %s %s-%s (%s)", name,
                                 int(stats.get("wins", 0)), int(stats.get("losses", 0)),
                                 self._nfl_division)
                        return [{
                            "team":    name,
                            "wins":    int(stats.get("wins", 0)),
                            "losses":  int(stats.get("losses", 0)),
                            "pct":     round(float(stats.get("winPercent", 0)), 3),
                            "is_ours": True,
                        }]
            # Fallback: płaski widok po konferencjach
            for conf in data.get("children", []):
                for e in conf.get("standings", {}).get("entries", []):
                    name = e["team"].get("displayName", "")
                    if self._nfl_team.lower() not in name.lower():
                        continue
                    stats = {s["name"]: s.get("value", 0) for s in e.get("stats", [])}
                    log.info("Sports: NFL %s %s-%s", name,
                             int(stats.get("wins", 0)), int(stats.get("losses", 0)))
                    return [{
                        "team":    name,
                        "wins":    int(stats.get("wins", 0)),
                        "losses":  int(stats.get("losses", 0)),
                        "pct":     round(float(stats.get("winPercent", 0)), 3),
                        "is_ours": True,
                    }]
        except Exception as e:
            log.warning("Sports: błąd NFL: %s", e)
        return []

    def _fetch_mlb_division(self) -> list[dict]:
        data = self._espn_get(ESPN_MLB)
        if not data:
            return []
        try:
            # Iteracja po ligach → dywizjach → drużynach (auto-detekcja)
            for league in data.get("children", []):
                lg_name = league.get("name", "")
                lg_abbr = league.get("abbreviation") or ("AL" if "American" in lg_name else "NL")
                for div in league.get("children", []):
                    for e in div.get("standings", {}).get("entries", []):
                        name = e["team"].get("displayName", "")
                        if self._mlb_team.lower() not in name.lower():
                            continue
                        stats = {s["name"]: s.get("value", 0) for s in e.get("stats", [])}
                        self._mlb_division = _short_mlb_division(div.get("name", ""), lg_name, lg_abbr)
                        log.info("Sports: MLB %s %s-%s (%s)", name,
                                 int(stats.get("wins", 0)), int(stats.get("losses", 0)),
                                 self._mlb_division)
                        return [{
                            "team":    name,
                            "wins":    int(stats.get("wins", 0)),
                            "losses":  int(stats.get("losses", 0)),
                            "pct":     round(float(stats.get("winPercent", 0)), 3),
                            "is_ours": True,
                        }]
            # Fallback: płaski widok filtrowany po lidze
            for league in data.get("children", []):
                if self._mlb_league and self._mlb_league.lower() not in league.get("name", "").lower():
                    continue
                for e in league.get("standings", {}).get("entries", []):
                    name = e["team"].get("displayName", "")
                    if self._mlb_team.lower() not in name.lower():
                        continue
                    stats = {s["name"]: s.get("value", 0) for s in e.get("stats", [])}
                    log.info("Sports: MLB %s %s-%s", name,
                             int(stats.get("wins", 0)), int(stats.get("losses", 0)))
                    return [{
                        "team":    name,
                        "wins":    int(stats.get("wins", 0)),
                        "losses":  int(stats.get("losses", 0)),
                        "pct":     round(float(stats.get("winPercent", 0)), 3),
                        "is_ours": True,
                    }]
        except Exception as e:
            log.warning("Sports: błąd MLB: %s", e)
        return []

    def get_team_suggestions(self, sport: str, league: str = "") -> list[dict]:
        """Zwróć listę drużyn z ESPN dla autocomplete w konfiguracji."""
        try:
            if sport == "nfl":
                data = self._espn_get(ESPN_NFL)
                if not data:
                    return []
                results = []
                for conf in data.get("children", []):
                    for div in conf.get("children", []):
                        div_name = div.get("name", "")
                        for e in div.get("standings", {}).get("entries", []):
                            name = e.get("team", {}).get("displayName", "")
                            if name:
                                results.append({"name": name, "division": div_name})
                    # Fallback: flat entries at conference level
                    for e in conf.get("standings", {}).get("entries", []):
                        name = e.get("team", {}).get("displayName", "")
                        if name and not any(r["name"] == name for r in results):
                            results.append({"name": name, "division": ""})
                return sorted(results, key=lambda x: x["name"])

            elif sport == "mlb":
                data = self._espn_get(ESPN_MLB)
                if not data:
                    return []
                results = []
                for lg in data.get("children", []):
                    lg_name = lg.get("name", "")
                    abbr = lg.get("abbreviation") or ("AL" if "American" in lg_name else "NL")
                    for div in lg.get("children", []):
                        div_label = _short_mlb_division(div.get("name", ""), lg_name, abbr)
                        for e in div.get("standings", {}).get("entries", []):
                            name = e.get("team", {}).get("displayName", "")
                            if name:
                                results.append({"name": name, "division": div_label})
                    for e in lg.get("standings", {}).get("entries", []):
                        name = e.get("team", {}).get("displayName", "")
                        if name and not any(r["name"] == name for r in results):
                            results.append({"name": name, "division": abbr})
                return sorted(results, key=lambda x: x["name"])

            elif sport == "soccer" and league:
                data = self._espn_get(ESPN_SOCCER.format(league=league))
                if not data:
                    return []
                results = []
                try:
                    entries = data["children"][0]["standings"]["entries"]
                    for e in entries:
                        name = e.get("team", {}).get("displayName", "")
                        if name:
                            results.append({"name": name})
                except Exception:
                    pass
                return sorted(results, key=lambda x: x["name"])
        except Exception as ex:
            log.warning("Sports: get_team_suggestions błąd: %s", ex)
        return []

    def get_all(self) -> dict:
        self.ensure_fresh()
        return {
            "nfl_team":     self._nfl_team,
            "nfl_division": self._nfl_division,
            "nfl":          self._cache.get("nfl", []),
            "mlb_team":     self._mlb_team,
            "mlb_division": self._mlb_division,
            "mlb":          self._cache.get("mlb", []),
            "soccer":       self._cache.get("soccer", []),
            "updated":      _fmt_time(self._last_fetch),
        }

    def get_scores(self) -> dict:
        """Pobierz ostatni i następny mecz dla każdej drużyny.

        Cache w pamięci na SCORES_CACHE_TTL (2 min) — frontend odpytuje co 60s,
        a pojedyncze wywołanie robi 3+ requesty do ESPN (MLB z historią do 7 dodatkowych).
        """
        now = time.time()
        if self._scores_cache and now - self._scores_fetch_ts < SCORES_CACHE_TTL:
            return self._scores_cache

        raw: dict[str, Optional[dict]] = {}

        if self._nfl_team:
            raw["nfl"] = self._fetch_scores(
                ESPN_NFL_SCO, self._nfl_team, "nfl"
            )

        if self._mlb_team:
            raw["mlb"] = self._fetch_scores_with_history(
                ESPN_MLB_SCO, self._mlb_team, "mlb"
            )

        for sc in self._soccer:
            from datetime import datetime, timedelta
            today = datetime.now()
            date_from = (today - timedelta(days=7)).strftime("%Y%m%d")
            date_to   = (today + timedelta(days=30)).strftime("%Y%m%d")
            url = ESPN_SOC_SCO.format(league=sc["league"]) + f"?dates={date_from}-{date_to}"
            key = sc["league"]
            raw[key] = self._fetch_scores(url, sc["team"], "soccer")

        # Całkowita porażka transportowa (wszystkie ligi None) — trzymaj stary cache
        # zamiast gasić UI, ale odśwież znacznik czasu, żeby nie było retry-burst
        # przy każdym odpytaniu frontendu.
        if raw and all(v is None for v in raw.values()) and self._scores_cache:
            self._scores_fetch_ts = now
            return self._scores_cache

        # Częściowa porażka: dla klucza, który padł, zostaw poprzednią wartość
        result = {}
        for k, v in raw.items():
            if v is None and k in self._scores_cache:
                result[k] = self._scores_cache[k]
            else:
                result[k] = v or {}

        self._scores_cache    = result
        self._scores_fetch_ts = now
        return result

    def _fetch_scores_with_history(self, base_url: str, team_name: str, sport: str) -> Optional[dict]:
        """Pobierz wyniki z historią — szuka wstecz jeśli brak ostatniego meczu.

        None = bazowy fetch padł transportowo (nie ma sensu młócić backfillu).
        """
        from datetime import datetime, timedelta

        # Najpierw spróbuj bieżący scoreboard
        result = self._fetch_scores(base_url, team_name, sport)
        if result is None:
            return None

        # Jeśli brak ostatniego meczu — szukaj wstecz (tylko gdy bazowy fetch się udał)
        if not result.get("last"):
            today = datetime.now()
            for days_back in range(1, 8):
                check_date = (today - timedelta(days=days_back)).strftime("%Y%m%d")
                url = f"{base_url}?dates={check_date}"
                hist = self._fetch_scores(url, team_name, sport)
                if hist is None:
                    # błąd transportu — przerwij, nie młóć kolejnych dni w blokadzie
                    break
                if hist.get("last"):
                    result["last"] = hist["last"]
                    break

        return result

    def _fetch_scores(self, url: str, team_name: str, sport: str) -> Optional[dict]:
        """Pobierz ostatni i następny mecz drużyny.

        None = błąd transportu/parsowania (odróżnij od poprawnej odpowiedzi bez meczów).
        """
        data = self._espn_get(url)
        if data is None:
            return None
        try:
            events = data.get("events", [])
            last  = None
            next_ = None

            for ev in events:
                comps = ev.get("competitions", [{}])
                comp  = comps[0] if comps else {}
                teams = comp.get("competitors", [])
                # Sprawdź czy nasza drużyna gra
                our_team = None
                opp_team = None
                for t in teams:
                    tname = t.get("team", {}).get("displayName", "")
                    if team_name.lower() in tname.lower():
                        our_team = t
                    else:
                        opp_team = t

                if not our_team or not opp_team:
                    continue

                status = ev.get("status", {}).get("type", {}).get("state", "")
                our_score = our_team.get("score", "")
                opp_score = opp_team.get("score", "")
                our_home  = our_team.get("homeAway", "") == "home"
                opp_name  = opp_team.get("team", {}).get("abbreviation", "?")
                date_str  = ev.get("date", "")
                name      = ev.get("name", "")

                game = {
                    "status":     status,
                    "our_score":  our_score,
                    "opp_score":  opp_score,
                    "opp":        opp_name,
                    "home":       our_home,
                    "date":       date_str,
                    "won":        None,
                    "scorers":    [],
                    "game_clock": ev.get("status", {}).get("type", {}).get("shortDetail", ""),
                }

                # Zbierz strzelców bramek
                our_team_id = our_team.get("team", {}).get("id", "")
                for detail in comp.get("details", []):
                    if not detail.get("scoringPlay"):
                        continue
                    athletes = detail.get("athletesInvolved", [])
                    if not athletes:
                        continue
                    scorer_name = athletes[0].get("shortName", "")
                    minute = detail.get("clock", {}).get("displayValue", "")
                    own_goal = detail.get("ownGoal", False)
                    scorer_team = detail.get("team", {}).get("id", "")
                    is_ours = scorer_team == our_team_id
                    game["scorers"].append({
                        "name":     scorer_name,
                        "minute":   minute,
                        "is_ours":  is_ours,
                        "own_goal": own_goal,
                    })

                if status == "post":
                    try:
                        our = int(our_score)
                        opp = int(opp_score)
                        game["won"] = True if our > opp else (None if our == opp else False)
                    except Exception:
                        pass
                    last = game
                elif status == "in" and next_ is None:
                    next_ = game
                elif status == "pre" and next_ is None:
                    next_ = game

            return {"last": last, "next": next_}
        except Exception as e:
            log.warning("Sports scores błąd %s: %s", url[-40:], e)
            return None

    @property
    def is_configured(self) -> bool:
        return self._configured

    @property
    def is_disabled(self) -> bool:
        return not self._enabled


def _fmt_time(ts: float) -> str:
    if not ts:
        return "—"
    from datetime import datetime
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def _short_mlb_division(div_name: str, lg_name: str, abbr: str) -> str:
    """Skróć nazwę dywizji MLB, zamieniając pełną nazwę ligi na skrót.

    Przy ?level=3 ESPN zwraca pełne nazwy dywizji, np. "American League West" —
    zamieniamy je na "AL West" (lg_name = "American League", abbr = "AL").
    """
    if lg_name and div_name.startswith(lg_name):
        return f"{abbr} {div_name[len(lg_name):].strip()}".strip()
    return f"{abbr} {div_name}".strip()
