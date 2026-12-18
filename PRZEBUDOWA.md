# PEKA Board — lista na przebudowę

Rzeczy odłożone do przebudowy: znane błędy, których nie naprawiamy doraźnie, oraz zmiany zbyt duże na pojedynczą poprawkę.

## Błędy do naprawy

### 1. ESPN odrzuca zakres dat w terminarzu piłkarskim (400)

**Objaw:** widget sportu nie pokazuje wiersza z ostatnim i następnym meczem dla lig piłkarskich (eng.2, ned.2). W logu `ESPN: status 400` dla `scoreboard?dates=20261211-20270117`.

**Przyczyna** (zweryfikowane 2026-12-18 z devboxa):

- ESPN odrzuca **każdy** zakres `YYYYMMDD-YYYYMMDD`, nie tylko długi: 37 dni, 21 dni, 2 dni, jeden dzień (`20261218-20261218`), zakresy z przeszłości. Dotyczy też NFL i MLB.
- Treść odpowiedzi: `{"code":400,"message":"Failed to get events endpoint."}`.
- ESPN przyjmuje: brak parametru `dates`, pojedynczą datę `YYYYMMDD`, miesiąc `YYYYMM` (ok. 700 KB dla Championship), rok `YYYY` (ok. 1 MB).
- Kod od początku pytał o 37 dni (−7 / +30), więc zmieniło się zachowanie ESPN, nie kod. Przenosiny usługi nie mają z tym związku.
- NFL (zapytanie bez dat) i MLB (pojedyncze daty) działają.

**Miejsce w kodzie:** pętla po `self._soccer` w `Sports.get_scores()` — `sports.py`, budowanie `date_from` / `date_to`.

**Proponowana naprawa:** pobierać miesiącami (`?dates=YYYYMM`):

- bieżący miesiąc zawsze,
- poprzedni tylko gdy w bieżącym brak `last`,
- następny tylko gdy w bieżącym brak `next`.

Maksymalnie 3 żądania na ligę. Kształt odpowiedzi jest taki sam jak dla zakresu, więc `_fetch_scores` zostaje bez zmian, a strzelcy i stan LIVE działają dalej.

**Alternatywa:** `teams/{id}/schedule` (wyniki) i `teams/{id}/schedule?fixture=true` (terminarz), ok. 200 KB każde. Wymaga ID drużyny i osobnego parsowania: wynik jest obiektem (`score.displayValue`), status siedzi w `competitions[0].status`, strzelców brak.

**Niewiadoma:** nie wiadomo, czy ESPN wyłączył zakresy na stałe. Format miesięczny działa w obu przypadkach.

## Znaleziska z audytu kodu

Audyt z 2026-12-18 (przegląd kodu + audyt frontendu). Błędy poprawności, obsługi awarii i bezpieczeństwa oraz wyraźne wady frontendu zostały poprawione od razu. Poniżej to, co zostało odłożone: zmiany architektury, zmiany kierunku wizualnego i rzeczy, których nie dało się sprawdzić bez dostępu do źródła danych.

### Komunikacja (GTFS)

- **Kursy po północy są ukrywane.** `get_departures_for_stop()` w `gtfs_static.py` celowo pomija odjazdy z poprzedniej doby (`if is_overnight: continue`, komentarz „filtrowane do czasu właściwego rozwiązania"). Skutek: po północy tablica nie pokazuje kursów nocnych rozpoczętych przed 24:00. Wymaga decyzji, jak liczyć dobę rozkładową i jak łączyć te kursy z danymi na żywo.
- **Rozkład jako jedna niezmienna migawka.** Dane leżą w kilku słownikach i w bazie SQLite, podmienianych osobno. Każdy słownik jest już budowany lokalnie i podmieniany na końcu, ale błąd w połowie parsowania może zostawić część danych z nowej paczki, a część ze starej. Docelowo: jeden obiekt migawki (słowniki + ścieżka bazy) podmieniany jednym przypisaniem.

### Wspólny kod pobierania

- **Sześć modułów powtarza ten sam wzorzec** (pamięć podręczna, odstęp po nieudanej próbie, oddawanie starych danych przy awarii, blokada przed równoległym pobraniem): `weather.py`, `sports.py`, `calendar_ical.py`, `waste_schedule.py`, `gtfs_rt.py`, `peka_vm.py`. Każdy ma własną wersję i własne stałe. Docelowo jeden pomocnik.
- **Brak testów automatycznych.** Poprawki z audytu sprawdzane były jednorazowymi skryptami poza repo. Przed przebudową warto dodać `pytest` i testy dla parserów (GTFS, iCal, harmonogram odpadów, ESPN) na zapisanych próbkach odpowiedzi.

### Kalendarz

- **Brak wydarzeń cyklicznych.** Parser iCal ignoruje `RRULE` i `EXDATE`, więc powtarzające się wydarzenie pojawia się tylko w dniu pierwszego wystąpienia. Własna implementacja to dużo pracy — lepiej biblioteka `icalendar` + `recurring-ical-events`.
- **Usuwanie duplikatów** opiera się na parze (tytuł, data rozpoczęcia). Dwa różne wydarzenia o tym samym tytule tego samego dnia zlewają się w jedno.

### Harmonogram odpadów

- **Przełom roku.** `_parse()` w `waste_schedule.py` przypisuje wszystkim datom bieżący rok (`date.today().year`). Jeśli strona w grudniu opublikuje harmonogram na kolejny rok, daty trafią pod zły rok. Nie dało się sprawdzić, jak strona oznacza rok — do weryfikacji w styczniu na żywej stronie.
- **`_date_label()`** ma wpisany na stałe wyjątek „maja" (pozostałe miesiące jako liczba).
- **Etykiety „Dziś" / „Jutro"** są liczone przy pobraniu i mogą być nieaktualne do godziny po północy.

### Pogoda

- Gdy Open-Meteo nie poda `is_day`, kod przyjmuje dzień w godzinach 6–21 niezależnie od pory roku.
- Godziny prognozy zakładają, że strefa czasowa serwera to strefa lokalizacji z konfiguracji.

### Sport

- `_fetch_soccer()` zwraca `None` zarówno przy błędzie sieci, jak i gdy drużyny nie ma w tabeli — nie da się ich odróżnić w logu ani na tablicy.
- `Sports.load_config()` kasuje pamięć podręczną przy każdym zapisie ustawień, także gdy ustawienia sportu się nie zmieniły.
- Podpowiedzi lig i drużyn na stronie konfiguracji (`/api/sports/soccer-leagues` i pokrewne) pytają ESPN przy każdym wywołaniu, bez pamięci podręcznej.

### Serwer i konfiguracja

- **Zmiana stanu przez GET bez logowania:** `/light`, `/dark`, `/set-theme` oraz `POST /api/active-board`. To celowe (keypad kiosku), ale każdy w sieci lokalnej może przełączać motyw i tablicę. Do rozważenia: ograniczenie do adresu kiosku.
- **Aktywna tablica** jest zapisywana w `boards.json` przy każdej zmianie — niepotrzebne zapisy na kartę SD i mieszanie stanu z konfiguracją. Docelowo osobny mały plik stanu albo tylko pamięć.
- **Domyślne godziny motywu** są wpisane osobno w `main.py` i w `templates/config.html`.

### Frontend — tablica

- **Typografia nie skaluje się z ekranem.** Rozmiary są w stałych `rem`, a siatka ma 16 wierszy o wysokości zależnej od okna. Na innym ekranie niż 1080p tekst nie mieści się w kafelkach albo zostawia pustkę. Docelowo rozmiary liczone od wysokości wiersza (`clamp()` / jednostki kontenera).
- **Treść, która się nie mieści, jest niedostępna.** Kiosk nie ma myszy, więc ucięta lista odjazdów, wydarzeń czy wywozów po prostu znika. Potrzebna zasada: liczba wierszy dobierana do wysokości kafelka.
- **Brak sygnału, że dane są nieaktualne.** Po awarii źródła tablica pokazuje ostatnie dobre dane bez żadnego znaku. Warto dodać dyskretną informację o wieku danych.
- **Zdjęcia** podmieniają się bez wczytania w tle — widać moment ładowania.
- **Font Awesome z CDN** blokuje rysowanie strony i nie działa bez internetu. Docelowo pliki lokalne albo kilka ikon SVG.
- **CSS:** martwe i zdublowane reguły, motyw jasny zrobiony blokami nadpisań `:root` / `[data-theme="light"]` zamiast przez zmienne. Do uporządkowania razem ze zmianą typografii.

### Frontend — strona konfiguracji

- Kolory wpisane na stałe i tylko ciemny motyw.
- Zakładki tablic (`.board-tab`) to elementy `div` — nie da się do nich dojść klawiaturą.
- Zagnieżdżone ramki w ramkach i powtarzane paski w tle edytora układu (uwagi z audytu wizualnego, bez wpływu na działanie).

### Projekt

- Brak opisu produktu i systemu wizualnego (`PRODUCT.md`, `DESIGN.md`). Bez nich przebudowa wyglądu nie ma punktu odniesienia — warto spisać przed zmianą kierunku wizualnego.
