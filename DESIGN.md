---
name: PEKA Board
description: Domowy pulpit dnia — tablica kafelków na monitor w salonie, w motywie ciemnym i jasnym.
colors:
  amber-signal: "#f5a623"
  live-green: "#2ecc71"
  early-green: "#27ae60"
  alert-red: "#e74c3c"
  stop-blue: "#5dade2"
  ice-blue: "#7dd3fc"
  stale-amber: "#c9a24d"
  today-wash: "rgba(245,166,35,0.12)"
  today-label-red: "#f06a5a"
  deep-ground: "#04070d"
  night-navy: "#080e1a"
  tile-navy: "#0b1220"
  row-navy: "#0f1724"
  header-navy: "#0d1830"
  hairline-navy: "#1a2540"
  edge-light: "#2b3a5c"
  edge-shade: "#121b30"
  moon-white: "#e8eef8"
  dusk-steel: "#8899bb"
  header-ink: "#a0b0cc"
  weather-ink: "#a0b4cc"
  schedule-white: "#d0e4ff"
  direction-ink: "#c8d8ee"
  column-head-ink: "#8fa1c0"
  scheduled-steel: "#8292b2"
  quiet-steel: "#7090aa"
  symbol-steel: "#7f9bc4"
  action-blue: "#1a3a6a"
  action-blue-hover: "#2a4a8a"
  save-green: "#1a4a1a"
  save-green-hover: "#2a5a2a"
  remove-maroon: "#2a1010"
  remove-maroon-hover: "#3a1818"
  remove-rose: "#ee8888"
  grid-dot: "#2e3d63"
  grid-dot-drag: "#5f78b0"
typography:
  display:
    fontFamily: "Consolas, Courier New, monospace"
    fontSize: "clamp(1.6rem, 6cqw, 3rem)"
    fontWeight: 700
    letterSpacing: "0.125rem"
  headline:
    fontFamily: "Consolas, Courier New, monospace"
    fontSize: "2rem"
    fontWeight: 700
  data:
    fontFamily: "Consolas, Courier New, monospace"
    fontSize: "1.15rem"
    fontWeight: 700
    letterSpacing: "0.0625rem"
  data-sm:
    fontFamily: "Consolas, Courier New, monospace"
    fontSize: "0.78rem"
    fontWeight: 400
  title:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 700
  body:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.85rem"
    fontWeight: 400
    lineHeight: 1.3
  body-sm:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 400
  caption:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.72rem"
    fontWeight: 400
  label:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 700
    letterSpacing: "0.03125rem"
  label-sm:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.7rem"
    fontWeight: 700
    letterSpacing: "0.01875rem"
  form:
    fontFamily: "Segoe UI, system-ui, sans-serif"
    fontSize: "0.88rem"
    fontWeight: 400
rounded:
  badge: "0.1875rem"
  field: "5px"
  control: "6px"
  section: "8px"
  tile: "0.625rem"
spacing:
  "2xs": "0.125rem"
  xs: "0.25rem"
  sm: "0.375rem"
  md: "0.5rem"
  lg: "0.625rem"
  xl: "0.75rem"
  "2xl": "1rem"
components:
  tile:
    backgroundColor: "{colors.tile-navy}"
    textColor: "{colors.moon-white}"
    rounded: "{rounded.tile}"
  tile-header:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.header-ink}"
    typography: "{typography.label}"
    padding: "0.375rem 0.75rem"
  stale-marker:
    textColor: "{colors.stale-amber}"
    typography: "{typography.body-sm}"
  hidden-count:
    textColor: "{colors.dusk-steel}"
    typography: "{typography.data-sm}"
  stop-header:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.stop-blue}"
    typography: "{typography.title}"
    padding: "0.375rem 0.875rem"
  departures-head:
    backgroundColor: "{colors.hairline-navy}"
    textColor: "{colors.column-head-ink}"
    typography: "{typography.label-sm}"
    padding: "0.25rem 0"
  departure-row:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.schedule-white}"
    typography: "{typography.data}"
    height: "1.75rem"
  departure-row-even:
    backgroundColor: "{colors.tile-navy}"
  realtime-badge:
    backgroundColor: "{colors.hairline-navy}"
    textColor: "{colors.dusk-steel}"
    rounded: "{rounded.badge}"
    padding: "0.125rem 0.3125rem"
  calendar-event:
    textColor: "{colors.moon-white}"
    typography: "{typography.body}"
    padding: "0.375rem 0.625rem"
  calendar-event-today:
    backgroundColor: "{colors.today-wash}"
  status-bar:
    backgroundColor: "{colors.deep-ground}"
    textColor: "{colors.dusk-steel}"
    typography: "{typography.caption}"
    height: "1.75rem"
    padding: "0 0.875rem"
  button-add:
    backgroundColor: "{colors.action-blue}"
    textColor: "{colors.moon-white}"
    rounded: "{rounded.field}"
    padding: "5px 10px"
  button-add-hover:
    backgroundColor: "{colors.action-blue-hover}"
  button-save:
    backgroundColor: "{colors.save-green}"
    textColor: "{colors.live-green}"
    rounded: "{rounded.control}"
    padding: "10px 24px"
  button-save-hover:
    backgroundColor: "{colors.save-green-hover}"
    textColor: "{colors.moon-white}"
  button-remove:
    backgroundColor: "{colors.remove-maroon}"
    textColor: "{colors.remove-rose}"
    rounded: "{rounded.control}"
    padding: "7px 12px"
  button-remove-hover:
    backgroundColor: "{colors.remove-maroon-hover}"
  input-text:
    backgroundColor: "{colors.night-navy}"
    textColor: "{colors.moon-white}"
    typography: "{typography.form}"
    rounded: "{rounded.field}"
    padding: "6px 9px"
  settings-section:
    backgroundColor: "{colors.row-navy}"
    rounded: "{rounded.section}"
    padding: "14px 16px"
  settings-tab:
    textColor: "{colors.dusk-steel}"
    rounded: "{rounded.control}"
    padding: "8px 18px"
  settings-tab-active:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.amber-signal}"
  board-tab:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.dusk-steel}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
  board-tab-active:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.amber-signal}"
  editor-widget:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.moon-white}"
    rounded: "{rounded.control}"
---

# Design System: PEKA Board

## Overview

**Creative North Star: „Domowy pulpit dnia”**

Tablica jest spokojnym przeglądem dnia. Wszystkie kafelki są sobie równe: mają tę samą ramkę, ten sam nagłówek i tę samą skalę pisma, a żaden nie jest większy ani jaśniejszy tylko po to, żeby zwrócić uwagę. Nic nie krzyczy. Kolor pojawia się wyłącznie tam, gdzie niesie informację: numer linii, minuty do odjazdu, „dziś” w kalendarzu, wynik meczu. Cała reszta to stonowane warstwy jednego tła, ułożone w trzy plany: podłoże, kafelki uniesione nad nim i okna nad stroną.

System ma dwa równorzędne motywy. Ciemny (granat z bursztynowymi cyframi) jest domyślny w arkuszu stylów i służy na noc; jasny (ciepłe, papierowe tło z ciemnym tuszem) służy w dzień. Oba mają ten sam układ, te same komponenty i ten sam poziom kontrastu. Strona konfiguracji używa tych samych tokenów i wybiera motyw według ustawień urządzenia.

Tablica nie ma przypominać panelu sterowania smart home, czyli ekranu pełnego przełączników, suwaków i ikon urządzeń. Nie ma też przypominać ekranu reklamowego ani telewizyjnego: dużo ruchu, jaskrawe kolory, animacje, przewijane paski.

**Key Characteristics:**

- Kafelki równej rangi na siatce 12 × 16, bez kafelka „głównego”.
- Kolor tylko jako nośnik informacji; tło i ramki w jednej, stonowanej rodzinie barw.
- Liczby pismem o stałej szerokości, słowa pismem bezszeryfowym.
- Dwa pełnoprawne motywy sterowane jednym zestawem właściwości CSS.
- Trzy plany głębi: podłoże, kafelek uniesiony nad nim (jaśniejszy ton, cień w dół, jaśniejsza górna krawędź) i okno nad stroną.
- Prawie bez ruchu: jedno przenikanie zdjęć i animowane ikony pogody.

## Colors

Paleta to stonowany granat (w motywie jasnym ciepły papier) z czterema kolorami znaczeniowymi: bursztynem, zielenią, czerwienią i błękitem.

**Konwencja zapisu:** frontmatter zawiera wartości motywu ciemnego, bo to on jest domyślny w `static/style.css` (`:root`). Odpowiedniki motywu jasnego (`[data-theme="light"]`) podano niżej przy każdym kolorze, w kolejności „ciemny / jasny”, oraz w pliku `.impeccable/design.json` (`colorMeta`). Oba zestawy są równorzędne.

### Primary

- **Bursztyn sygnałowy** (`amber-signal`, `--gold`: #f5a623 / #7a5900): kolor rozpoznawczy tablicy. Numer linii, godzina wydarzenia, etykieta „jutro”, minuty pojazdu dojeżdżającego, nazwa wyróżnionej drużyny, nazwa bieżącej tablicy i odnośniki w pasku statusu, aktywna zakładka i obrys fokusu na stronie konfiguracji. Zegar w motywie ciemnym ma ten sam bursztyn, w jasnym ciemniejszy brąz (#5a3e00).
- **Poświata „dziś”** (`today-wash`: rgba(245,166,35,0.12) / rgba(184,134,11,0.10)): tło dzisiejszego wydarzenia w kalendarzu, razem z bursztynową krawędzią z lewej (0.1875rem). Tę samą wartość ma zaznaczony słupek w oknie wyboru przystanku (w jasnym rgba(122,89,0,0.12)).

### Secondary

- **Zieleń „na żywo”** (`live-green`, `--green`: #2ecc71 / #156a31): dane potwierdzone na żywo. Minuty i godzina rzeczywista odjazdu, numer pojazdu z pozycją, pełna dostępność dla wózków, wygrany mecz, gol naszej drużyny, komunikat „brak wywozów”.
- **Zieleń „przed czasem”** (`early-green`, `--early`: #27ae60 / #156a31): odjazd wcześniejszy od rozkładu. W motywie jasnym ma tę samą wartość co zieleń „na żywo”.
- **Czerwień alarmowa** (`alert-red`, `--red` i `--late`: #e74c3c / #a93024): to, co wymaga uwagi teraz. Etykieta „dziś” w kalendarzu i wywozie odpadów, święto, opóźnienie, pojazd na przystanku, przegrany mecz, kropka meczu na żywo, usuwanie na stronie konfiguracji.
- **Czerwień etykiety „dziś”** (`today-label-red`, `--cal-today-label-fg`: #f06a5a / #a93024): etykieta „dziś” i święta na tle poświaty „dziś”. W motywie ciemnym jest jaśniejsza od czerwieni alarmowej, bo ta ma na poświacie kontrast tylko 4,0:1; w jasnym to ta sama wartość.
- **Błękit przystankowy** (`stop-blue`, `--blue`: #5dade2 / #1a5276): nazwa przystanku w nagłówku odjazdów, bieżące położenie pojazdu, etykieta „wkrótce” w kalendarzu, następny mecz.

### Tertiary

- **Błękit lodowy** (`ice-blue`, `--icon-ac-on`: #7dd3fc / #1a5276): ikona włączonej klimatyzacji w pojeździe.
- **Przygaszony bursztyn** (`stale-amber`, `--stale-fg`: #c9a24d / #7a4f00): znacznik nieaktualnych danych w nagłówku kafelka („dane z 12:26”).

### Neutral

Tła, od najgłębszego:

- **Podłoże** (`deep-ground`, `--ground`: #04070d / #e3dccf, „len”): tło strony pod kafelkami, na tablicy i na stronie konfiguracji. Najgłębszy ton w obu motywach; leży na nim tylko tekst paska statusu, zakładki i podpowiedzi konfiguracji.
- **Nocny granat** (`night-navy`, `--bg`: #080e1a / #f5f0e8): tło pól formularza.
- **Granat kafelka** (`tile-navy`, `--bg2`: #0b1220 / #f8f4ec, „ciepły papier”): tło kafelka, parzystych wierszy odjazdów, okna wyboru przystanku. W obu motywach jaśniejszy od podłoża.
- **Granat wiersza** (`row-navy`, `--bg3`: #0f1724 / #f1ece3): nieparzyste wiersze odjazdów, sekcje ustawień, zakładki tablic.
- **Granat nagłówka** (`header-navy`, `--bg4`: #0d1830 / #ebe5da): nagłówek kafelka i nagłówek przystanku, kafelek modułu w edytorze.
- **Granat linii** (`hairline-navy`, `--sep`: #1a2540 / #d2cbbe): linie rozdzielające wiersze, boczne krawędzie kafelka w motywie ciemnym, tło nagłówka kolumn odjazdów i plakietek. Linia rysowana bezpośrednio na podłożu ma osobną wartość (`--ground-line`: #1a2540 / #c6bdac).
- **Krawędzie kafelka** (`--tile-edge-top`, `--tile-edge`, `--tile-edge-bottom`): górna jaśniejsza (`edge-light`: #2b3a5c / #fffefb), boczne (#1a2540 / #d6cec0), dolna ciemniejsza (`edge-shade`: #121b30 / #c9c0b0).

Tekst:

- **Biel księżycowa** (`moon-white`, `--text`: #e8eef8 / #1a1a1a): tekst podstawowy.
- **Stal zmierzchu** (`dusk-steel`, `--dim`: #8899bb / #655c4e): tekst drugorzędny, etykiety dat, pasek statusu, licznik „+N”, podpowiedzi w formularzach.
- **Tusz nagłówka** (`header-ink`: #a0b0cc / #3a2e00): tytuł w nagłówku kafelka.
- **Tusz pogody** (`weather-ink`: #a0b4cc / #3a3020): opis pogody i prognozy.
- **Biel rozkładowa** (`schedule-white`: #d0e4ff / #1a1a1a): godzina rozkładowa odjazdu.
- **Tusz kierunku** (`direction-ink`: #c8d8ee / #1a1a1a): kierunek jazdy.
- **Tusz kolumn** (`column-head-ink`: #8fa1c0 / #4f4320): nagłówki kolumn tabeli odjazdów.
- **Stal rozkładowa** (`scheduled-steel`: #8292b2 / #5a5040): minuty odjazdu znane tylko z rozkładu.
- **Stal cicha** (`quiet-steel`: #7090aa / #6a5a30): temperatura minimalna; w motywie ciemnym także położenie pojazdu bez danych na żywo (w jasnym #4a3a10).
- **Stal symbolu** (`symbol-steel`: #7f9bc4 / #5a4a00): symbol słupka w nagłówku przystanku.

Strona konfiguracji (wartości zdefiniowane w `templates/config.html`):

- **Granat akcji** (`action-blue`: #1a3a6a, po najechaniu #2a4a8a / #1a5276, po najechaniu #154360): przycisk dodawania; tekst biel księżycowa / #ffffff.
- **Zieleń zapisu** (`save-green`: #1a4a1a, po najechaniu #2a5a2a / #156a31, po najechaniu #0f4f24): przycisk zapisu; tekst zieleń „na żywo” / #ffffff.
- **Bordo usuwania** (`remove-maroon`: #2a1010, po najechaniu #3a1818 / przezroczyste z czerwonym obrysem 1px, po najechaniu #e0d4ca): przycisk usuwania; tekst **róż usuwania** (`remove-rose`: #ee8888) / #a93024.
- **Punkt siatki** (`grid-dot`: #2e3d63 / #b5ad9d; podczas przeciągania `grid-dot-drag`: #5f78b0 / #6b6354): kropki w narożnikach komórek edytora układu.
- Obramowanie pól i przycisków: granat linii / #7d7364. Przyciemnienie pod oknem (`--scrim`, wspólne z tablicą): rgba(4,7,13,0.86) / rgba(58,46,24,0.45). Nagłówek kafelka modułu w edytorze: rgba(245,166,35,0.15) / rgba(122,89,0,0.14).

### Named Rules

**Zasada Koloru z Powodem.** Kolor pojawia się tylko tam, gdzie niesie informację. Bursztyn znaczy „to jest ta linia, ta godzina, jutro”; zieleń „dane na żywo, dobrze”; czerwień „dziś, spóźnione, źle”; błękit „gdzie”. Element bez takiego znaczenia dostaje kolor tekstu albo tła, nigdy kolor znaczeniowy.

**Zasada Jednego Źródła Motywu.** Motywy różnią się wyłącznie wartościami właściwości CSS, zdefiniowanymi raz na motyw (`:root` i `[data-theme="light"]`). Reguły komponentów nie zawierają kolorów wpisanych na sztywno. Test: wyszukanie `#` w regule komponentu nie powinno nic znaleźć.

**Zasada Kontrastu AA.** Każdy tekst w obu motywach ma kontrast co najmniej 4,5:1 względem swojego tła. Nowy kolor tekstu sprawdza się osobno na każdym tle, na którym występuje, w obu motywach.

## Typography

**Body Font:** „Segoe UI”, z zapasem `system-ui`, `sans-serif` (`--font-ui`).
**Mono Font:** „Consolas”, z zapasem „Courier New”, `monospace` (`--font-mono`).

Projekt nie ładuje żadnego kroju pisma tekstu; oba stosy opierają się na krojach systemowych i są stanem zastanym, a nie potwierdzonym wyborem. Podział ról jest natomiast konsekwentny: liczby pismem o stałej szerokości, słowa pismem bezszeryfowym. Jedyna ładowana czcionka to ikony Font Awesome (zob. Components).

### Hierarchy

- **Display** (mono, 700, `clamp(1.6rem, 6cqw, 3rem)`, odstęp liter 0.125rem): godzina na zegarze. Rozmiar zależy od szerokości kafelka.
- **Headline** (mono, 700, 2rem): bieżąca temperatura.
- **Data** (mono, 700, 1.15rem, odstęp liter 0.0625rem): godzina rozkładowa odjazdu. W tym samym wierszu numer linii ma 1.1rem, a minuty 1rem, oba mono 700.
- **Data small** (mono, 400, 0.78rem): numer pojazdu, opóźnienie, bilans drużyny; licznik „+N” w nagłówku w tej samej wielkości, pogrubiony. Godzina wydarzenia ma 0.8rem, godzina rzeczywista odjazdu 0.88rem.
- **Title** (bezszeryfowe, 700, 0.9rem): nazwa przystanku w nagłówku odjazdów.
- **Body** (bezszeryfowe, 400, 0.85rem, interlinia 1.3): tytuł wydarzenia, kierunek jazdy.
- **Body small** (bezszeryfowe, 400, 0.78rem): wiersz prognozy, wiersz drużyny, położenie pojazdu (pogrubione), znacznik nieaktualnych danych.
- **Caption** (bezszeryfowe, 400, 0.72rem): pasek statusu, opis prognozy, wiersz meczu.
- **Label** (bezszeryfowe, 700, 0.78rem, wersaliki, odstęp liter 0.03125rem): tytuł w nagłówku kafelka.
- **Label small** (bezszeryfowe, 700, 0.7rem, wersaliki, odstęp liter 0.01875rem): etykieta daty w kalendarzu, nagłówki kolumn odjazdów.
- **Form** (bezszeryfowe, 400, 0.88rem): pola na stronie konfiguracji. Zakładki mają 0.9rem, małe przyciski 0.82rem, podpowiedzi 0.75rem, przycisk zapisu 1rem.

Rozmiary tablicy są w `rem` i skalują się z ekranem (zob. Layout): 1rem to 16px przy 1920 × 1080. Strona konfiguracji nie skaluje się; tam 1rem to zwykłe 16px.

### Named Rules

**Zasada Cyfr w Mono.** Wszystko, co odczytuje się jako liczbę (godzina, numer linii, minuty, temperatura, wynik, licznik), jest zapisane pismem o stałej szerokości; słowa pismem bezszeryfowym. Dzięki temu kolumny liczb stoją równo, a zmiana wartości nie przesuwa sąsiadów.

## Layout

Tablica to siatka 12 kolumn × 16 wierszy wypełniająca cały ekran (100vw × 100vh). Wiersze mają równą wysokość (po 1/16 ekranu), odstęp między kafelkami to 0.75rem, margines od krawędzi ekranu 0.75rem, a u dołu 2.25rem, żeby zmieścić pasek statusu (1.75rem). Odstęp jest na tyle szeroki, żeby cień kafelka kończył się przed sąsiadem. Kafelek zajmuje prostokąt komórek opisany przez `--x`, `--y`, `--w`, `--h`; układ ustawia się w edytorze na stronie konfiguracji.

Rytm odstępów wewnątrz kafelków opiera się na krokach 0.125 / 0.25 / 0.375 / 0.5 / 0.625 / 0.75 / 1rem. Nagłówek kafelka ma dopełnienie 0.375rem 0.75rem, wiersze list 0.3125–0.375rem w pionie i 0.625rem w poziomie.

Tabela odjazdów ma osiem kolumn: linia, godzina rozkładowa, kierunek, położenie, minuty, godzina rzeczywista, opóźnienie, pojazd z ikonami. Zapytania kontenerowe dopasowują ją do szerokości kafelka: poniżej 32.5rem znikają trzy ostatnie kolumny, poniżej 21.25rem zostają linia, kierunek i minuty.

Poniżej 768px szerokości (telefon) siatka przechodzi w jedną kolumnę, kafelki stają jeden pod drugim z minimalną wysokością `--h` × 5rem, skalowanie pisma jest wyłączone, strona się przewija, a pasek statusu przestaje być przyklejony.

Strona konfiguracji ma kolumnę o szerokości do 1100px z dopełnieniem 16px i odstępem 12px między blokami; formularze mają do 700px, a sekcje dzieli 18px. Tu wymiary są w `px`. Poniżej 768px wiersze formularza i edytor układu łamią się do jednej kolumny.

### Named Rules

**Zasada Całych Wierszy.** Kafelek pokazuje tylko całe wiersze, nigdy wiersz ucięty. Pozycje, które się nie mieszczą, są ukrywane, a nagłówek kafelka podaje ich liczbę jako „+N”. Tablica się nie przewija.

**Zasada Skali Ekranu.** Każdy rozmiar na tablicy jest w `rem`, a rozmiar bazowy wynika z ekranu: `clamp(8px, min(100vh / 67.5, 100vw / 120), 48px)`. Wyjątkiem są linie włosowe (ramki i separatory), które zostają w `px`, żeby miały 1px na każdej rozdzielczości.

## Elevation & Depth

Głębia ma trzy plany, a światło pada z góry.

1. **Podłoże.** Najgłębszy ton strony (`--ground`). Tekst paska statusu leży bezpośrednio na nim, bez własnego tła.
2. **Kafelek.** Arkusz uniesiony nad podłożem: jaśniejszy ton, cień w dół, górna krawędź jaśniejsza, dolna ciemniejsza. Wewnątrz kafelka zostaje warstwowanie tonalne (nagłówek, naprzemienne wiersze, linie 1px); pasek nagłówka rzuca na treść krótki cień.
3. **Okno i element uniesiony.** Okno wyboru przystanku i ekran „brak tablic” leżą nad przyciemnioną stroną; lista podpowiedzi i przeciągany moduł unoszą się nad swoim otoczeniem.

W motywie jasnym głębię niosą głównie cienie w ciepłym odcieniu papieru. W motywie ciemnym cień na granacie jest prawie niewidoczny, więc głębię niosą różnica tonu między podłożem a kafelkiem i jaśniejsza górna krawędź.

### Shadow Vocabulary

Wartości „ciemny / jasny”; tokeny są zdefiniowane w `static/style.css` i używane także na stronie konfiguracji.

- **Poziom 1, pasek na kafelku** (`--shadow-1`: `0 0.125rem 0.375rem -0.0625rem rgba(0,0,0,0.5)` / `0 0.125rem 0.3125rem -0.0625rem rgba(72,54,22,0.14)`): nagłówek kafelka, nagłówek kolumn odjazdów, kafelek modułu w edytorze układu.
- **Poziom 2, kafelek** (`--shadow-2`: `0 0.0625rem 0.125rem rgba(0,0,0,0.55), 0 0.375rem 0.875rem -0.1875rem rgba(0,0,0,0.7)` / `0 0.0625rem 0.125rem rgba(72,54,22,0.10), 0 0.3125rem 0.75rem -0.1875rem rgba(72,54,22,0.20)`): każdy kafelek tablicy; nagłówek, sekcje ustawień i stopka strony konfiguracji.
- **Poziom 3, element uniesiony** (`--shadow-3`: `0 0.125rem 0.25rem rgba(0,0,0,0.5), 0 0.625rem 1.5rem -0.25rem rgba(0,0,0,0.75)` / `0 0.125rem 0.25rem rgba(72,54,22,0.12), 0 0.5rem 1.25rem -0.25rem rgba(72,54,22,0.26)`): lista podpowiedzi pod polem, moduł w trakcie przeciągania.
- **Poziom 4, okno** (`--shadow-4`: `0 0.25rem 0.5rem rgba(0,0,0,0.5), 0 1.5rem 3.5rem -0.5rem rgba(0,0,0,0.85)` / `0 0.25rem 0.5rem rgba(72,54,22,0.12), 0 1.25rem 3rem -0.5rem rgba(72,54,22,0.34)`): okno wyboru przystanku, ekran „brak tablic”.

Osobnym użyciem `box-shadow` jest wewnętrzny obrys 1px przycisku usuwania na stronie konfiguracji (`inset 0 0 0 1px`), który pełni rolę ramki, a nie cienia.

### Named Rules

**Zasada Trzech Planów.** Każdy element należy do jednego z trzech planów: podłoża, kafelka albo okna. Wyższy plan jest jaśniejszy od niższego i rzuca cień w dół. Kafelki są zawsze na tym samym planie; żaden nie dostaje większego cienia ani jaśniejszego tła niż pozostałe.

**Zasada Cienia ze Skali.** Cień pochodzi z jednego z czterech poziomów skali i zawsze ma przesunięcie w dół oraz miękkie rozmycie. Kolorowe poświaty bez przesunięcia i cienie wymyślane dla pojedynczego elementu są zabronione.

Ruch: przenikanie zdjęć (przezroczystość, 0.6 s, `ease`), wyłączone przy `prefers-reduced-motion: reduce`; zmiana tła i koloru zakładki na stronie konfiguracji (0.15 s); animowane ikony pogody (pliki SVG amCharts z własną animacją). Skali ruchu nie ma.

## Shapes

Kafelki i duże panele mają łagodnie zaokrąglone narożniki (0.625rem, czyli 10px), a zawartość jest przycinana do tego kształtu. Elementy strony konfiguracji są nieco ostrzejsze: sekcje 8px, przyciski i zakładki 6px, pola formularza i małe przyciski 5px. Plakietki mają 0.1875rem (3px). Zakładki ustawień są zaokrąglone tylko u góry (6px 6px 0 0) i łączą się z panelem pod spodem.

Ramki to linie włosowe 1px. Kafelek ma trzy kolory krawędzi (górna jaśniejsza, boczne, dolna ciemniejsza); pozostałe ramki są w granacie linii. W wierszach list linia jest tylko u dołu i znika w ostatnim widocznym wierszu. Jedyna grubsza krawędź to bursztynowy pasek 0.1875rem z lewej strony dzisiejszego wydarzenia oraz linia 2px pod rzędem zakładek ustawień.

## Components

### Kafelek

Podstawowa jednostka tablicy; wszystkie kafelki mają tę samą budowę.

- **Kształt:** narożniki 0.625rem, ramka 1px w trzech kolorach krawędzi (górna jaśniejsza, dolna ciemniejsza), zawartość przycięta.
- **Kolor:** tło granat kafelka, jaśniejsze od podłoża.
- **Głębia:** cień poziomu 2, taki sam dla każdego kafelka.
- **Budowa:** nagłówek u góry, pod nim treść wypełniająca resztę wysokości. Zegar i zdjęcia nie mają nagłówka; zdjęcie wypełnia cały kafelek (`object-fit: cover`).

### Nagłówek kafelka

Jeden wiersz: ikona, tytuł i po prawej znaczniki stanu.

- **Styl:** tło granat nagłówka, linia 1px u dołu i cień poziomu 1 na treść pod spodem, dopełnienie 0.375rem 0.75rem, tytuł w stylu Label (wersaliki), odstęp 0.375rem między ikoną a tytułem. Za długi tytuł jest skracany wielokropkiem.
- **Znacznik nieaktualnych danych:** ikona zegara i tekst „dane z 12:26” w przygaszonym bursztynie, 0.78rem, bez wersalików. Pojawia się tylko wtedy, gdy dane są stare.
- **Licznik „+N”:** liczba ukrytych pozycji, mono, pogrubiona, w stali zmierzchu. Pojawia się tylko wtedy, gdy coś się nie zmieściło.
- **Nagłówek przystanku** (kafelek odjazdów): to samo tło, dopełnienie 0.375rem 0.875rem; nazwa przystanku w stylu Title w błękicie przystankowym, obok symbol słupka (mono, 0.72rem) i plakietka danych na żywo (wersaliki, 0.6rem, tło granat linii, narożniki 0.1875rem).

### Tabela odjazdów

Komponent rozpoznawczy tablicy.

- **Nagłówek kolumn:** tło granat linii, styl Label small, cień poziomu 1 na wiersze pod spodem.
- **Wiersz:** minimalna wysokość 1.75rem, wiersze dzielą wysokość kafelka po równo; tła naprzemienne (nieparzyste granat wiersza, parzyste granat kafelka), linia 1px u dołu.
- **Komórki:** numer linii w bursztynie; godzina rozkładowa w bieli rozkładowej; kierunek w stylu Body; położenie pojazdu pogrubione, w błękicie, gdy znane na żywo.
- **Stany minut:** na żywo (zieleń), z rozkładu (stal rozkładowa), dojeżdża (bursztyn), na przystanku (czerwień).
- **Stany opóźnienia:** spóźniony (czerwień), przed czasem (zieleń), punktualny (stal zmierzchu).
- **Ikony pojazdu:** dostępność dla wózków (pełna zieleń, częściowa bursztyn) i klimatyzacja (błękit lodowy); stan „brak” to ta sama ikona z przezroczystością 0.25.

### Wydarzenie w kalendarzu

- **Budowa:** etykieta daty w stylu Label small, pod nią godzina (mono, bursztyn) i tytuł w stylu Body; dopełnienie 0.375rem 0.625rem, linia 1px u dołu.
- **Stany etykiety:** dziś i święto (czerwień), jutro (bursztyn), wkrótce (błękit), pozostałe (stal zmierzchu).
- **Dziś:** tło w poświacie „dziś” i bursztynowa krawędź 0.1875rem z lewej; etykieta w czerwieni etykiety „dziś”.

### Wywóz odpadów, pogoda, sport, zegar

- **Wywóz odpadów:** wiersz z etykietą dnia (0.8rem, pogrubiona; dziś czerwień, jutro bursztyn) i ikonami frakcji z podpisami (0.75rem). Kolor ikony frakcji przychodzi z danych, nie z tokenów motywu.
- **Pogoda:** po lewej animowana ikona (4.5rem) i temperatura w stylu Headline, pod nimi szczegóły (0.75rem, interlinia 1.6); po prawej, za pionową linią 1px, prognoza godzinowa i dzienna w wierszach z ikoną 1.75rem; temperatura maksymalna pogrubiona, minimalna w stali cichej.
- **Sport:** nazwa ligi (0.65rem, wersaliki, stal zmierzchu), wiersz drużyny z nazwą w bursztynie i bilansem mono, pod nim wiersze meczów w stylu Caption: wygrana zieleń, przegrana czerwień, remis stal zmierzchu, mecz na żywo pogrubiony z czerwoną kropką, następny mecz błękit.
- **Zegar:** godzina w stylu Display, pod nią data (`clamp(0.7rem, 2.4cqw, 0.95rem)`), wyśrodkowane.

### Pasek statusu

Stały pasek u dołu ekranu (wysokość 1.75rem, styl Caption w stali zmierzchu). Nie ma własnego tła ani linii: tekst leży bezpośrednio na podłożu. Zawiera stan danych, źródła i odnośniki w bursztynie.

### Przyciski (strona konfiguracji)

Trzy warianty, wszystkie bez ramki, z wypełnieniem; kolory w części Colors.

- **Dodawanie:** granat akcji, narożniki 5px, dopełnienie 5px 10px, 0.82rem.
- **Zapis:** zieleń zapisu, narożniki 6px, dopełnienie 10px 24px, 1rem; po najechaniu jaśniejsze tło i tekst w bieli księżycowej.
- **Usuwanie:** bordo usuwania z różowym tekstem, narożniki 6px, dopełnienie 7px 12px, 0.9rem; w motywie jasnym przezroczyste tło z czerwonym obrysem 1px. Mały wariant w wierszach list: narożniki 5px, dopełnienie 5px 8px.
- **Stany:** fokus z klawiatury to obrys 2px w bursztynie z odsunięciem 2px (wspólny dla całej strony); wyłączony ma przezroczystość 0.55.

### Pola formularza

Tło w kolorze strony, ramka 1px (granat linii / #7d7364), narożniki 5px, dopełnienie 6px 9px, styl Form. Po uzyskaniu fokusu ramka zmienia się na bursztyn. Tekst zastępczy w stali zmierzchu. Lista podpowiedzi pod polem ma tło granat kafelka, tę samą ramkę, cień poziomu 3, narożniki 5px tylko u dołu; podświetlona pozycja ma tło granat linii.

### Nawigacja (strona konfiguracji)

- **Zakładki ustawień:** rząd nad linią 2px; nieaktywna w stali zmierzchu (po najechaniu tło granat linii i tekst podstawowy), aktywna z tłem granat wiersza, pogrubionym bursztynowym tekstem i ramką 1px, która zlewa się z panelem.
- **Zakładki tablic:** osobne przyciski z ramką 1px, narożniki 6px, dopełnienie 6px 14px; aktywna ma tło granat nagłówka, bursztynowy tekst i bursztynową ramkę. Tablica domyślna ma dopisek z ikoną gwiazdki.
- **Sekcja ustawień:** tło granat wiersza, ramka 1px, cień poziomu 2, narożniki 8px, dopełnienie 14px 16px, tytuł 0.72rem wersalikami w stali zmierzchu.

### Edytor układu

Siatka 12 × 16 z kropkami w narożnikach komórek (jaśniejszymi podczas przeciągania) i odstępem 4px. Kafelek modułu ma tło granat nagłówka, bursztynową ramkę 1px, narożniki 6px, nagłówek z bursztynową poświatą oraz bursztynowy trójkątny uchwyt zmiany rozmiaru w prawym dolnym rogu; ma cień poziomu 1, a podczas przeciągania cień poziomu 3. Paleta modułów to lista przycisków z ikoną w bursztynie (narożniki 7px, dopełnienie 9px 12px); po najechaniu ramka staje się bursztynowa.

### Okno wyboru przystanku

Wyśrodkowany panel (szerokość 460px, narożniki 10px, ramka 1px, tło granat kafelka, cień poziomu 4) na przyciemnionym tle. Wybrany słupek ma bursztynową ramkę i tło w poświacie „dziś”.

### Ikony

Ikony interfejsu to własny podzbiór Font Awesome Free 6.5.1 (styl solid), hostowany w `static/vendor/fontawesome/`. Ikony pogody to animowane pliki SVG amCharts w `static/weather-icons/`.

## Do's and Don'ts

### Do:

- **Do** nadawaj każdemu kafelkowi tę samą budowę: tło granat kafelka, ramka 1px, cień poziomu 2, narożniki 0.625rem, nagłówek w stylu Label.
- **Do** bierz cień z czterostopniowej skali (`--shadow-1` do `--shadow-4`) i zachowuj kolejność planów: podłoże, kafelek, okno.
- **Do** używaj koloru znaczeniowego tylko z jego znaczeniem: bursztyn (linia, godzina, jutro), zieleń (na żywo, dobrze), czerwień (dziś, spóźnione, źle), błękit (gdzie).
- **Do** definiuj każdy nowy kolor jako właściwość CSS z wartością dla obu motywów, w `:root` i `[data-theme="light"]`.
- **Do** sprawdzaj kontrast każdego tekstu na każdym jego tle w obu motywach; minimum to 4,5:1 (WCAG AA).
- **Do** podawaj rozmiary na tablicy w `rem`, a linie włosowe w `px`.
- **Do** zapisuj liczby pismem `--font-mono`, a słowa pismem `--font-ui`.
- **Do** pokazuj w kafelku tylko całe wiersze, a liczbę ukrytych pozycji jako „+N” w nagłówku.
- **Do** oznaczaj nieaktualne dane znacznikiem „dane z GG:MM” w nagłówku kafelka, zamiast pokazywać pusty kafelek.
- **Do** wyłączaj ruch przy `prefers-reduced-motion: reduce`, tak jak robi to przenikanie zdjęć.

### Don't:

- **Don't** upodabniaj tablicy do panelu sterowania smart home: ekranu pełnego przełączników, suwaków i ikon urządzeń.
- **Don't** upodabniaj tablicy do ekranu reklamowego ani telewizyjnego: dużo ruchu, jaskrawe kolory, animacje, przewijane paski.
- **Don't** wyróżniaj jednego kafelka kosztem pozostałych większą ramką, większym cieniem, jaśniejszym tłem ani kolorem; kafelki są równe.
- **Don't** używaj cienia jako ozdoby: kolorowych poświat, cieni bez przesunięcia ani cieni spoza skali.
- **Don't** wpisuj kolorów na sztywno w regułach komponentów; motywy różnią się wyłącznie wartościami właściwości CSS.
- **Don't** dodawaj przewijania na tablicy ani nie zostawiaj wiersza uciętego w połowie.
- **Don't** podawaj rozmiarów na tablicy w `px` poza liniami włosowymi 1px.
- **Don't** używaj koloru znaczeniowego jako ozdoby.
