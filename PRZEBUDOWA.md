# PEKA Board — lista na przebudowę

Rzeczy odłożone: decyzje do podjęcia, znane ograniczenia i zmiany, których nie dało się domknąć bez dostępu do sprzętu albo źródła danych. Stan na 2026-12-18, po przebudowie na gałęzi `audyt-poprawki-bez-synology`.

## Do decyzji

Pytania, na które `PRODUCT.md` nie ma jeszcze odpowiedzi:

- **Odległość czytania.** Z jakiej odległości tablica jest zwykle czytana w salonie — od tego zależy najmniejszy dopuszczalny rozmiar tekstu.
- **Goście.** Czy przy gościach coś powinno być ukryte albo skrócone (np. tytuły wydarzeń z kalendarza).

## Zostało do zrobienia

### Porządki w stylach

Niespójności zauważone przy spisywaniu `DESIGN.md` — nie są błędami, ale rozmywają system:

- **Za dużo prawie takich samych rozmiarów tekstu:** na tablicy 0.65 / 0.68 / 0.7 / 0.72 / 0.75 / 0.78 / 0.8 / 0.82 / 0.85 / 0.88 / 0.9 rem. Do sprowadzenia do kilku stopni z `DESIGN.md`.
- **Prawie takie same kolory tekstu** w motywie ciemnym (np. `#a0b0cc` i `#a0b4cc`; pięć odcieni szaroniebieskiego) oraz zaokrąglenia 5 px i 6 px używane zamiennie.
- **Kolory ikon frakcji odpadów** przychodzą z Pythona (`WASTE_ICONS` w `waste_schedule.py`), są takie same w obu motywach i nie były sprawdzane pod kątem kontrastu na jasnym tle.
- **Pozostałości przewijania** w regułach kafelków (`overflow: auto` w `.tile-content`, `.calendar-body`, `.sports-body`), choć tablica nie przewija.
- **Animowane ikony pogody** nie reagują na `prefers-reduced-motion`.
- **Strona konfiguracji:** odstępy i zaokrąglenia w `px` obok rozmiarów tekstu w `rem`; część przycisków i pól nie dziedziczy kroju pisma.
- **Kroje pisma na kiosku:** projekt nie ładuje żadnej czcionki, a „Segoe UI" i „Consolas" nie ma na Raspberry Pi — tablica pokazuje to, co system podstawi. Warto wybrać i dołączyć czcionki lokalnie.

### Sprawdzenie na sprzęcie

Wszystko poniżej było mierzone w Chromium na komputerze, nie na Raspberry Pi z monitorem kiosku:

- skalowanie rozmiarów z ekranem (czcionki systemowe Pi mogą mieć inne szerokości),
- przenikanie zdjęć przy zmianie (płynność na Pi przy dużych plikach),
- dopasowanie liczby wierszy do kafelka przy prawdziwych danych,
- ekrany o proporcjach innych niż 16:9: rozmiar tekstu wyznacza węższy wymiar, więc na wyższym ekranie w kafelkach zostaje wolne miejsce w pionie,
- głębia kafelków: w motywie ciemnym kafelek różni się od podłoża tylko o kilka stopni jasności, a tanie panele gubią różnice w ciemnych tonach; cienie w motywie jasnym warto obejrzeć przy świetle dziennym w salonie.

### Komunikacja (GTFS)

- **Uszkodzona paczka na dysku.** `_download_file()` zapisuje nową paczkę w miejsce `gtfs_cache.zip` przed jej sprawdzeniem. Uszkodzone pobranie nie psuje danych w pamięci (zostaje poprzednia paczka), ale po restarcie zimny start czyta już uszkodzony plik. Naprawa: pobierać do pliku tymczasowego i podmieniać dopiero po udanym wczytaniu.
- **Zmiana czasu.** Bezwzględny czas odjazdu to północ doby rozkładowej plus czas z rozkładu, bez korekty na noc zmiany czasu (dwie noce w roku, kursy między 2:00 a 3:00).
- **Równoległe odczyty podczas przeładowania paczki** są sprawdzone tylko testem jednowątkowym.

### Wspólny kod pobierania

Powstał `fetchcache.py` (ważność danych, przerwa po błędzie, stare dane przy awarii, jedno pobranie naraz) i używają go `gtfs_rt.py` oraz `peka_vm.py`. Pozostałe cztery moduły zostały przy własnym kodzie, bo wymuszone dopasowanie wymagałoby wyjątków w pomocniku:

- `weather.py` — między sprawdzeniem ważności a pobraniem czyta plik pamięci podręcznej i czeka na blokadzie,
- `waste_schedule.py` — ważność liczona w dniach, sprawdzanie źródła co 7 dni,
- `calendar_ical.py`, `sports.py` — scalanie po źródłach (awaria jednego źródła zostawia jego poprzednie dane) i ponowienie udawane przesunięciem znacznika czasu.

Ujednolicenie tych czterech wymaga najpierw rozdzielenia w każdym z nich „kiedy pobrano" od „kiedy ponowić".

- **Wiek danych po restarcie.** Pliki pamięci podręcznej kalendarza i sportu mają jeden znacznik czasu na cały plik. Po restarcie źródło, które wcześniej padło i było podtrzymywane starymi danymi, dostaje czas z pliku, więc znacznik nieaktualnych danych może się nie zapalić. Naprawa: znacznik czasu per źródło w pliku.

### Sport

- **NFL i MLB: brak drużyny w tabeli wygląda jak awaria.** Dla piłki nożnej literówka w nazwie drużyny daje teraz napis „nie znaleziono w tabeli"; dla NFL i MLB nadal zostaje stary wiersz. Wymaga nowego kształtu wpisu i obsługi w `renderSports`.
- **Ligi podzielone na grupy.** Tabela i podpowiedzi drużyn czytają tylko pierwszą grupę (`children[0]`), więc w ligach z konferencjami (np. MLS) widać tylko część drużyn.
- **Dopasowanie nazwy drużyny** to wyszukiwanie fragmentu tekstu — krótka nazwa („United") może trafić w zły klub.
- `_fetch_scores()` zakłada, że ESPN zwraca mecze posortowane po dacie.

### Strona konfiguracji

- Kafelków w edytorze układu nie da się przesuwać ani skalować klawiaturą (tylko mysz i dotyk).
- Górne zakładki sekcji (Tablice, Sport, Zdjęcia…) są przyciskami, ale bez ról zakładek dla czytników ekranu.

### Testy

- Testy obejmują moduły Pythona i punkty końcowe API. Frontend (tablica i strona konfiguracji) był sprawdzany skryptami Playwright poza repozytorium — nie ma ich w repo i nie uruchamiają się automatycznie.
- Brak testu samego wyświetlenia `/config-page`.

## Zrobione 2026-12-18

Dla porządku — szczegóły są w historii gałęzi.

- ESPN: terminarz piłkarski pobierany miesiącami zamiast zakresem dat (ESPN odrzuca każdy zakres); pamięć podręczna per liga, krótka tylko w oknie meczu.
- Kursy po północy: odjazdy liczone po dobach rozkładowych (wczorajsza, dzisiejsza, jutrzejsza), godziny 24:xx pokazywane jako 00:xx.
- Rozkład jako jedna migawka podmieniana jednym przypisaniem.
- Kalendarz: wydarzenia cykliczne, wyjątki i przeniesione wystąpienia (`icalendar`, `recurring-ical-events`); dokładniejsze usuwanie duplikatów.
- Odpady: rok brany z nagłówka kwartału na stronie (I kwartał 2027 trafiał pod 2026), etykiety dat bez wyjątku dla maja.
- Pogoda: dzień i noc z danych API, godziny w strefie lokalizacji.
- Zdjęcia: usunięte Synology Photos, lokalny folder z podfolderami, zmiana zdjęcia z wczytaniem w tle.
- Serwer: bieżąca tablica tylko w pamięci, tablica domyślna ustawiana w edytorze, domyślne godziny motywu w jednym miejscu.
- Tablica: rozmiary skalowane z ekranem, tylko całe wiersze w kafelkach z licznikiem „+N", znacznik nieaktualnych danych, ikony z plików lokalnych, uporządkowany arkusz stylów.
- Strona konfiguracji: kolory z tokenów, schemat jasny według ustawień urządzenia, obsługa klawiaturą.
- Przełączanie motywu i tablicy można ograniczyć do adresów kiosku (`kiosk_ips`); z innych adresów wymaga hasła.
- Spisane `PRODUCT.md` (z odpowiedzi właściciela) i `DESIGN.md` (z obecnego kodu).
- Testy automatyczne (`pytest`).
- Wygląd „więcej głębi": trzy plany (podłoże, kafelek, okno), czterostopniowa skala cieni, w motywie jasnym kafelek jaśniejszy od podłoża, pasek statusu bez własnej belki; opis w `DESIGN.md`, część „Elevation & Depth".
