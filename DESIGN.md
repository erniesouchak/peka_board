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
  waste-mixed: "#9aa3b5"
  waste-glass: "#2ecc71"
  waste-plastics: "#f1c40f"
  waste-paper: "#5dade2"
  waste-bio: "#c08a5a"
  waste-bulky: "#b98ad8"
  deep-ground: "#04070d"
  night-navy: "#080e1a"
  tile-navy: "#0d1526"
  row-navy: "#111a2b"
  header-navy: "#101c36"
  hairline-navy: "#1d2946"
  edge-light: "#2b3a5c"
  edge-shade: "#121b30"
  moon-white: "#e8eef8"
  evening-silver: "#a0b0cc"
  dusk-steel: "#8899bb"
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
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "clamp(1.6rem, 6cqw, 3rem)"
    fontWeight: 700
    letterSpacing: "0.125rem"
  headline:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "2rem"
    fontWeight: 700
  data:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "1.125rem"
    fontWeight: 700
    letterSpacing: "0.0625rem"
  lead:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "1rem"
    fontWeight: 700
  data-sm:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
  title:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 700
  body:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.3
  caption:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
  label:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 700
    letterSpacing: "0.03125rem"
rounded:
  badge: "0.1875rem"
  control: "0.375rem"
  panel: "0.5rem"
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
    textColor: "{colors.evening-silver}"
    typography: "{typography.label}"
    padding: "0.375rem 0.75rem"
  stale-marker:
    textColor: "{colors.stale-amber}"
    typography: "{typography.caption}"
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
    textColor: "{colors.evening-silver}"
    typography: "{typography.label}"
    padding: "0.25rem 0"
  departure-row:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.moon-white}"
    typography: "{typography.data}"
    height: "1.75rem"
  departure-row-even:
    backgroundColor: "{colors.tile-navy}"
  realtime-badge:
    backgroundColor: "{colors.hairline-navy}"
    textColor: "{colors.evening-silver}"
    typography: "{typography.label}"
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
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.3125rem 0.625rem"
  button-add-hover:
    backgroundColor: "{colors.action-blue-hover}"
  button-save:
    backgroundColor: "{colors.save-green}"
    textColor: "{colors.live-green}"
    rounded: "{rounded.control}"
    padding: "0.625rem 1.5rem"
  button-save-hover:
    backgroundColor: "{colors.save-green-hover}"
    textColor: "{colors.moon-white}"
  button-remove:
    backgroundColor: "{colors.remove-maroon}"
    textColor: "{colors.remove-rose}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.4375rem 0.75rem"
  button-remove-hover:
    backgroundColor: "{colors.remove-maroon-hover}"
  input-text:
    backgroundColor: "{colors.night-navy}"
    textColor: "{colors.moon-white}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.375rem 0.5625rem"
  settings-section:
    backgroundColor: "{colors.row-navy}"
    rounded: "{rounded.panel}"
    padding: "0.875rem 1rem"
  settings-tab:
    textColor: "{colors.dusk-steel}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.5rem 1.125rem"
  settings-tab-active:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.amber-signal}"
  board-tab:
    backgroundColor: "{colors.row-navy}"
    textColor: "{colors.dusk-steel}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.375rem 0.875rem"
  board-tab-active:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.amber-signal}"
  line-badge:
    backgroundColor: "{colors.header-navy}"
    textColor: "{colors.amber-signal}"
    typography: "{typography.data-sm}"
    rounded: "{rounded.badge}"
    padding: "0.0625rem 0.375rem"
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
- Liczby pismem o stałej szerokości, słowa pismem bezszeryfowym; oba kroje (IBM Plex) są dołączone do projektu.
- Pięć stopni pisma, trzy poziomy koloru tekstu i cztery zaokrąglenia dla całego systemu.
- Dwa pełnoprawne motywy sterowane jednym zestawem właściwości CSS.
- Trzy plany głębi: podłoże, kafelek uniesiony nad nim (jaśniejszy ton, cień w dół, jaśniejsza górna krawędź) i okno nad stroną.
- Prawie bez ruchu: jedno przenikanie zdjęć i animowane ikony pogody; oba zatrzymują się, gdy system prosi o mniej ruchu.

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
- **Czerwień etykiety „dziś”** (`today-label-red`, `--cal-today-label-fg`: #f06a5a / #a93024): etykieta „dziś” i święta na tle poświaty „dziś”. W motywie ciemnym jest jaśniejsza od czerwieni alarmowej, bo ta ma na poświacie kontrast tylko 3,9:1; w jasnym to ta sama wartość.
- **Błękit przystankowy** (`stop-blue`, `--blue`: #5dade2 / #1a5276): nazwa przystanku w nagłówku odjazdów, bieżące położenie pojazdu, etykieta „wkrótce” w kalendarzu, następny mecz.

### Tertiary

- **Błękit lodowy** (`ice-blue`, `--icon-ac-on`: #7dd3fc / #1a5276): ikona włączonej klimatyzacji w pojeździe.
- **Przygaszony bursztyn** (`stale-amber`, `--stale-fg`: #c9a24d / #7a4f00): znacznik nieaktualnych danych w nagłówku kafelka („dane z 12:26”).

Frakcje odpadów. Kolory odpowiadają kolorom pojemników i są tokenami motywu z osobną wartością dla każdego z nich. Kolor dostaje tylko ikona frakcji, nigdy podpis. Każdy ma kontrast co najmniej 3:1 na tle kafelka (najniższy: bio 6,1:1 w motywie ciemnym, szkło 3,8:1 w jasnym).

- **Szarość zmieszanych** (`waste-mixed`, `--waste-zmieszane`: #9aa3b5 / #5f6368): odpady zmieszane.
- **Zieleń szkła** (`waste-glass`, `--waste-szklo`: #2ecc71 / #1e8e3e): szkło.
- **Żółć tworzyw** (`waste-plastics`, `--waste-tworzywa`: #f1c40f / #9a7400): tworzywa.
- **Błękit papieru** (`waste-paper`, `--waste-papier`: #5dade2 / #1a73b8): papier.
- **Brąz bio** (`waste-bio`, `--waste-bio`: #c08a5a / #8a5a2b): bioodpady.
- **Fiolet gabarytów** (`waste-bulky`, `--waste-gabaryty`: #b98ad8 / #7b4fa3): odpady wielkogabarytowe.
- Frakcja bez własnego koloru (`--waste-inne`) ma ikonę w stali zmierzchu.

### Neutral

Tła, od najgłębszego:

- **Podłoże** (`deep-ground`, `--ground`: #04070d / #e3dccf, „len”): tło strony pod kafelkami, na tablicy i na stronie konfiguracji. Najgłębszy ton w obu motywach; leży na nim tylko tekst paska statusu, zakładki i podpowiedzi konfiguracji.
- **Nocny granat** (`night-navy`, `--bg`: #080e1a / #f5f0e8): tło pól formularza.
- **Granat kafelka** (`tile-navy`, `--bg2`: #0d1526 / #f8f4ec, „ciepły papier”): tło kafelka, parzystych wierszy odjazdów, okna wyboru przystanku. W obu motywach jaśniejszy od podłoża.
- **Granat wiersza** (`row-navy`, `--bg3`: #111a2b / #f1ece3): nieparzyste wiersze odjazdów, sekcje ustawień, zakładki tablic.
- **Granat nagłówka** (`header-navy`, `--bg4`: #101c36 / #ebe5da): nagłówek kafelka i nagłówek przystanku, kafelek modułu w edytorze, plakietka linii na stronie konfiguracji.
- **Granat linii** (`hairline-navy`, `--sep`: #1d2946 / #d2cbbe): linie rozdzielające wiersze, boczne krawędzie kafelka w motywie ciemnym, tło nagłówka kolumn odjazdów i plakietki danych na żywo. Linia rysowana bezpośrednio na podłożu ma osobną wartość (`--ground-line`: #1d2946 / #c6bdac).
- **Krawędzie kafelka** (`--tile-edge-top`, `--tile-edge`, `--tile-edge-bottom`): górna jaśniejsza (`edge-light`: #2b3a5c / #fffefb), boczne (#1d2946 / #d6cec0), dolna ciemniejsza (`edge-shade`: #121b30 / #c9c0b0).

Tekst ma trzy poziomy:

- **Biel księżycowa** (`moon-white`, `--text`: #e8eef8 / #1a1a1a): tekst podstawowy. Godzina rozkładowa, kierunek jazdy, tytuł wydarzenia, bieżąca temperatura i temperatura maksymalna, data pod zegarem, nazwa drużyny.
- **Srebro wieczorne** (`evening-silver`, `--text2`: #a0b0cc / #3a3020): tekst drugorzędny. Tytuł w nagłówku kafelka, nagłówki kolumn odjazdów, plakietka danych na żywo, szczegóły pogody i opis prognozy, podpis frakcji odpadów. Kontrast co najmniej 6,6:1 / 8,0:1; najniższy na granacie linii, na tle kafelka w motywie ciemnym 8,3:1.
- **Stal zmierzchu** (`dusk-steel`, `--dim`: #8899bb / #655c4e): tekst przygaszony. Etykiety dat i dni, pasek statusu, licznik „+N”, symbol słupka, minuty odjazdu znane tylko z rozkładu, położenie pojazdu i godzina rzeczywista bez danych na żywo, temperatura minimalna, nazwa ligi, bilans drużyny, etykiety i podpowiedzi w formularzach. Kontrast co najmniej 5,2:1 / 4,8:1 na tłach, na których leży.

Stal zmierzchu nie leży na granacie linii (`--sep`): w motywie jasnym miałaby tam 4,1:1, w ciemnym 5,0:1. Dlatego nagłówek kolumn odjazdów i plakietka danych na żywo, które mają to tło, używają srebra wieczornego. Osobnych kolorów tekstu dla pojedynczych komponentów nie ma.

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

**Body Font:** IBM Plex Sans, z zapasem `system-ui`, `sans-serif` (`--font-ui`).
**Mono Font:** IBM Plex Mono, z zapasem `ui-monospace`, `monospace` (`--font-mono`).

Oba kroje to wybór potwierdzony przez właściciela. Projekt ładuje je lokalnie z `static/vendor/fonts/` (`@font-face` na początku `static/style.css`, `font-display: swap`, licencja SIL OFL w `OFL.txt`), więc tablica wygląda tak samo na każdym urządzeniu, także tam, gdzie brakuje krojów systemowych. Sans jest krojem zmiennym (wagi 100–700), Mono ma wagi 400 i 700; w użyciu są wagi 400 i 700. Podział ról jest konsekwentny: liczby pismem o stałej szerokości, słowa pismem bezszeryfowym. Na tablicy cyfry mają stałą szerokość także w tekście bezszeryfowym (`font-variant-numeric: tabular-nums`). Na stronie konfiguracji przyciski i pola dziedziczą krój strony. Ikony interfejsu to osobna czcionka Font Awesome (zob. Components).

### Hierarchy

Skala ma pięć stopni: `--fs-caption` (0.75rem), `--fs-body` (0.875rem), `--fs-lead` (1rem), `--fs-data` (1.125rem), `--fs-headline` (2rem). Role niżej to połączenia stopnia, kroju i wagi.

- **Display** (mono, 700, `clamp(1.6rem, 6cqw, 3rem)`, odstęp liter 0.125rem): godzina na zegarze. Rozmiar zależy od szerokości kafelka i jest poza skalą, tak jak data pod zegarem (`clamp(0.7rem, 2.4cqw, 0.95rem)`).
- **Headline** (mono, 700, 2rem, `--fs-headline`): bieżąca temperatura.
- **Data** (mono, 700, 1.125rem, `--fs-data`, odstęp liter 0.0625rem): godzina rozkładowa odjazdu. Numer linii ma ten sam stopień bez odstępu liter.
- **Lead** (mono, 700, 1rem, `--fs-lead`): minuty do odjazdu. Ten sam stopień pismem bezszeryfowym mają przycisk zapisu i przycisk na ekranie „brak tablic”.
- **Data small** (mono, 400, 0.75rem, `--fs-caption`): numer pojazdu, opóźnienie, bilans drużyny, temperatury w prognozie, symbol słupka, plakietka linii; licznik „+N” w nagłówku w tym samym stopniu, pogrubiony. Godzina wydarzenia i godzina rzeczywista odjazdu są o stopień wyżej (mono, 400, `--fs-body`).
- **Title** (bezszeryfowe, 700, 0.875rem, `--fs-body`): nazwa przystanku w nagłówku odjazdów, etykieta dnia w wywozie odpadów, nazwa dnia w prognozie, nazwa drużyny.
- **Body** (bezszeryfowe, 400, 0.875rem, `--fs-body`, interlinia 1.3): tytuł wydarzenia, kierunek jazdy, wiersz prognozy, podpis frakcji odpadów, komunikaty pustego kafelka; pola, przyciski i zakładki na stronie konfiguracji.
- **Caption** (bezszeryfowe, 400, 0.75rem, `--fs-caption`): pasek statusu, szczegóły pogody, opis prognozy, wiersz meczu, znacznik nieaktualnych danych, nazwa ligi (wersalikami), podpowiedzi na stronie konfiguracji; położenie pojazdu w tym samym stopniu, pogrubione.
- **Label** (bezszeryfowe, 700, 0.75rem, `--fs-caption`, wersaliki, odstęp liter 0.03125rem): tytuł w nagłówku kafelka, tytuł sekcji ustawień. Etykieta daty w kalendarzu, nagłówki kolumn odjazdów i plakietka danych na żywo mają ten sam styl z odstępem liter 0.01875rem.

Rozmiary tablicy są w `rem` i skalują się z ekranem (zob. Layout): 1rem to 16px przy 1920 × 1080. Strona konfiguracji używa tej samej skali, ale się nie skaluje; tam 1rem to zwykłe 16px.

### Named Rules

**Zasada Cyfr w Mono.** Wszystko, co odczytuje się jako liczbę (godzina, numer linii, minuty, temperatura, wynik, licznik), jest zapisane pismem o stałej szerokości; słowa pismem bezszeryfowym. Dzięki temu kolumny liczb stoją równo, a zmiana wartości nie przesuwa sąsiadów.

**Zasada Pięciu Stopni.** Każdy tekst bierze rozmiar z jednego z pięciu tokenów skali: `--fs-caption`, `--fs-body`, `--fs-lead`, `--fs-data`, `--fs-headline`. Wyjątkiem jest zegar, którego godzina i data skalują się z szerokością kafelka. Test: wyszukanie `font-size` w regułach komponentów poza zegarem znajduje wyłącznie `var(--fs-…)`.

## Layout

Tablica to siatka 12 kolumn × 16 wierszy wypełniająca cały ekran (100vw × 100vh). Wiersze mają równą wysokość (po 1/16 ekranu), odstęp między kafelkami to 0.75rem, margines od krawędzi ekranu 0.75rem, a u dołu 2.25rem, żeby zmieścić pasek statusu (1.75rem). Odstęp jest na tyle szeroki, żeby cień kafelka kończył się przed sąsiadem. Kafelek zajmuje prostokąt komórek opisany przez `--x`, `--y`, `--w`, `--h`; układ ustawia się w edytorze na stronie konfiguracji.

Rytm odstępów wewnątrz kafelków opiera się na krokach 0.125 / 0.25 / 0.375 / 0.5 / 0.625 / 0.75 / 1rem. Nagłówek kafelka ma dopełnienie 0.375rem 0.75rem, wiersze list 0.3125–0.375rem w pionie i 0.625rem w poziomie.

Tabela odjazdów ma osiem kolumn: linia, godzina rozkładowa, kierunek, położenie, minuty, godzina rzeczywista, opóźnienie, pojazd z ikonami. Zapytania kontenerowe dopasowują ją do szerokości kafelka: poniżej 32.5rem znikają trzy ostatnie kolumny, poniżej 21.25rem zostają linia, kierunek i minuty. W kafelku pogody opis prognozy znika, gdy kolumna prognozy ma mniej niż 18.5rem.

Treść kafelka jest przycinana (`overflow: hidden`) i nie ma pasków przewijania; pozycje, które się nie mieszczą, ukrywa skrypt (`fitBody` w `static/app.js`).

Poniżej 768px szerokości (telefon) siatka przechodzi w jedną kolumnę, kafelki stają jeden pod drugim z minimalną wysokością `--h` × 5rem, skalowanie pisma jest wyłączone, strona się przewija, a pasek statusu przestaje być przyklejony.

Strona konfiguracji ma kolumnę o szerokości do 68.75rem (1100px) z dopełnieniem 1rem i odstępem 0.75rem między blokami; formularze mają do 43.75rem (700px), a sekcje dzieli 1.125rem. Wymiary są w `rem` (1rem to 16px, bo strona się nie skaluje). W `px` zostają tylko linie 1px i 2px oraz geometria płótna edytora układu (wysokość komórki, odstęp 4px, uchwyt 16px), powiązana ze skryptem. Poniżej 768px wiersze formularza i edytor układu łamią się do jednej kolumny.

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

Ruch: przenikanie zdjęć (przezroczystość, 0.6 s, `ease`) i animowane ikony pogody (pliki SVG amCharts z własną animacją); oba zatrzymują się przy `prefers-reduced-motion: reduce`, ikony przez regułę `@media` wewnątrz każdego pliku SVG. Zmiana tła i koloru zakładki na stronie konfiguracji trwa 0.15 s. Skali ruchu nie ma.

## Shapes

Zaokrąglenia mają cztery stopnie, każdy z własnym tokenem. Kafelki, panele strony konfiguracji i okna mają łagodnie zaokrąglone narożniki (`--radius-tile`: 0.625rem, czyli 10px), a zawartość kafelka jest przycinana do tego kształtu. Sekcje ustawień, płótno edytora i duży przycisk ekranu „brak tablic” są nieco ostrzejsze (`--radius-panel`: 0.5rem, 8px). Pola, przyciski, zakładki i pozycje list mają `--radius-control` (0.375rem, 6px), plakietki `--radius-badge` (0.1875rem, 3px). Zakładki ustawień są zaokrąglone tylko u góry i łączą się z panelem pod spodem; lista podpowiedzi pod polem tylko u dołu.

Ramki to linie włosowe 1px. Kafelek ma trzy kolory krawędzi (górna jaśniejsza, boczne, dolna ciemniejsza); pozostałe ramki są w granacie linii. W wierszach list linia jest tylko u dołu i znika w ostatnim widocznym wierszu. Jedyna grubsza krawędź to bursztynowy pasek 0.1875rem z lewej strony dzisiejszego wydarzenia oraz linia 2px pod rzędem zakładek ustawień.

## Components

### Kafelek

Podstawowa jednostka tablicy; wszystkie kafelki mają tę samą budowę.

- **Kształt:** narożniki 0.625rem, ramka 1px w trzech kolorach krawędzi (górna jaśniejsza, dolna ciemniejsza), zawartość przycięta.
- **Kolor:** tło granat kafelka, jaśniejsze od podłoża.
- **Głębia:** cień poziomu 2, taki sam dla każdego kafelka.
- **Budowa:** nagłówek u góry, pod nim treść wypełniająca resztę wysokości, przycinana bez przewijania. Zegar i zdjęcia nie mają nagłówka; zdjęcie wypełnia cały kafelek (`object-fit: cover`).

### Nagłówek kafelka

Jeden wiersz: ikona, tytuł i po prawej znaczniki stanu.

- **Styl:** tło granat nagłówka, linia 1px u dołu i cień poziomu 1 na treść pod spodem, dopełnienie 0.375rem 0.75rem, tytuł w stylu Label (wersaliki) w srebrze wieczornym, odstęp 0.375rem między ikoną a tytułem. Za długi tytuł jest skracany wielokropkiem.
- **Znacznik nieaktualnych danych:** ikona zegara i tekst „dane z 12:26” w przygaszonym bursztynie, w stylu Caption, bez wersalików. Pojawia się tylko wtedy, gdy dane są stare.
- **Licznik „+N”:** liczba ukrytych pozycji w stylu Data small, pogrubiona, w stali zmierzchu. Pojawia się tylko wtedy, gdy coś się nie zmieściło.
- **Nagłówek przystanku** (kafelek odjazdów): to samo tło, dopełnienie 0.375rem 0.875rem; nazwa przystanku w stylu Title w błękicie przystankowym, obok symbol słupka (styl Data small, stal zmierzchu) i plakietka danych na żywo (styl Label z odstępem liter 0.01875rem, srebro wieczorne na granacie linii, narożniki 0.1875rem).

### Tabela odjazdów

Komponent rozpoznawczy tablicy.

- **Nagłówek kolumn:** tło granat linii, styl Label (odstęp liter 0.01875rem) w srebrze wieczornym, cień poziomu 1 na wiersze pod spodem.
- **Wiersz:** minimalna wysokość 1.75rem, wiersze dzielą wysokość kafelka po równo; tła naprzemienne (nieparzyste granat wiersza, parzyste granat kafelka), linia 1px u dołu.
- **Komórki:** numer linii w bursztynie i godzina rozkładowa w bieli księżycowej, oba w stylu Data; kierunek w stylu Body; położenie pojazdu w stylu Caption, pogrubione, w błękicie, gdy znane na żywo, inaczej w stali zmierzchu.
- **Stany minut:** na żywo (zieleń), z rozkładu (stal zmierzchu), dojeżdża (bursztyn), na przystanku (czerwień).
- **Stany opóźnienia:** spóźniony (czerwień), przed czasem (zieleń), punktualny (stal zmierzchu).
- **Ikony pojazdu:** dostępność dla wózków (pełna zieleń, częściowa bursztyn) i klimatyzacja (błękit lodowy); stan „brak” to ta sama ikona z przezroczystością 0.25.

### Wydarzenie w kalendarzu

- **Budowa:** etykieta daty w stylu Label (odstęp liter 0.01875rem), pod nią godzina (mono, `--fs-body`, bursztyn) i tytuł w stylu Body; dopełnienie 0.375rem 0.625rem, linia 1px u dołu.
- **Stany etykiety:** dziś i święto (czerwień), jutro (bursztyn), wkrótce (błękit), pozostałe (stal zmierzchu).
- **Dziś:** tło w poświacie „dziś” i bursztynowa krawędź 0.1875rem z lewej; etykieta w czerwieni etykiety „dziś”.

### Wywóz odpadów, pogoda, sport, zegar

- **Wywóz odpadów:** wiersz z etykietą dnia (styl Title; dziś czerwień, jutro bursztyn, pozostałe stal zmierzchu) i ikonami frakcji z podpisami (styl Body, srebro wieczorne). Kolor ma tylko ikona: bierze go z tokenu frakcji (`--waste-…`), który ma osobną wartość w każdym motywie.
- **Pogoda:** po lewej animowana ikona (4.5rem) i temperatura w stylu Headline, pod nimi szczegóły (styl Caption, srebro wieczorne, interlinia 1.6); po prawej, za pionową linią 1px, prognoza godzinowa i dzienna w wierszach z ikoną 1.75rem, rozdzielone jedną linią 1px. Nazwa dnia w stylu Title w stali zmierzchu; opis (styl Caption, srebro wieczorne) znika, gdy brakuje miejsca; temperatury w stylu Data small, maksymalna pogrubiona, minimalna w stali zmierzchu.
- **Sport:** nazwa ligi (styl Caption, wersaliki, stal zmierzchu), wiersz drużyny z pogrubioną nazwą (wyróżniona drużyna w bursztynie) i bilansem w stylu Data small, pod nim wiersze meczów w stylu Caption: wygrana zieleń, przegrana czerwień, remis stal zmierzchu, mecz na żywo pogrubiony z czerwoną kropką, następny mecz błękit.
- **Zegar:** godzina w stylu Display, pod nią data (`clamp(0.7rem, 2.4cqw, 0.95rem)`) w bieli księżycowej, wyśrodkowane.

### Pasek statusu

Stały pasek u dołu ekranu (wysokość 1.75rem, styl Caption w stali zmierzchu). Nie ma własnego tła ani linii: tekst leży bezpośrednio na podłożu. Zawiera stan danych, źródła i odnośniki w bursztynie.

### Przyciski (strona konfiguracji)

Trzy warianty, wszystkie bez ramki, z wypełnieniem; kolory w części Colors.

- **Dodawanie:** granat akcji, narożniki 0.375rem, dopełnienie 0.3125rem 0.625rem, styl Body.
- **Zapis:** zieleń zapisu, narożniki 0.375rem, dopełnienie 0.625rem 1.5rem, stopień `--fs-lead` (1rem); po najechaniu jaśniejsze tło i tekst w bieli księżycowej.
- **Usuwanie:** bordo usuwania z różowym tekstem, narożniki 0.375rem, dopełnienie 0.4375rem 0.75rem, styl Body; w motywie jasnym przezroczyste tło z czerwonym obrysem 1px. Mały wariant w wierszach list: dopełnienie 0.3125rem 0.5rem.
- **Stany:** fokus z klawiatury to obrys 2px w bursztynie z odsunięciem 2px (wspólny dla całej strony); wyłączony ma przezroczystość 0.55.

### Pola formularza

Tło nocny granat, ramka 1px (granat linii / #7d7364), narożniki 0.375rem, dopełnienie 0.375rem 0.5625rem, styl Body. Po uzyskaniu fokusu ramka zmienia się na bursztyn. Tekst zastępczy w stali zmierzchu. Lista podpowiedzi pod polem ma tło granat kafelka, tę samą ramkę, cień poziomu 3, narożniki 0.375rem tylko u dołu; podświetlona pozycja ma tło granat linii.

### Nawigacja (strona konfiguracji)

- **Zakładki ustawień:** rząd nad linią 2px, dopełnienie 0.5rem 1.125rem, styl Body; nieaktywna w stali zmierzchu (po najechaniu tło granat linii i tekst podstawowy), aktywna z tłem granat wiersza, pogrubionym bursztynowym tekstem i ramką 1px, która zlewa się z panelem.
- **Zakładki tablic:** osobne przyciski z ramką 1px, narożniki 0.375rem, dopełnienie 0.375rem 0.875rem, styl Body; aktywna ma tło granat nagłówka, bursztynowy tekst i bursztynową ramkę. Tablica domyślna ma dopisek z ikoną gwiazdki.
- **Sekcja ustawień:** tło granat wiersza, ramka 1px, cień poziomu 2, narożniki 0.5rem, dopełnienie 0.875rem 1rem, tytuł w stylu Label w stali zmierzchu.

### Edytor układu

Siatka 12 × 16 z kropkami w narożnikach komórek (jaśniejszymi podczas przeciągania) i odstępem 4px, na płótnie o narożnikach 0.5rem. Kafelek modułu ma tło granat nagłówka, bursztynową ramkę 1px, narożniki 0.375rem, nagłówek z bursztynową poświatą oraz bursztynowy trójkątny uchwyt zmiany rozmiaru w prawym dolnym rogu; ma cień poziomu 1, a podczas przeciągania cień poziomu 3. Paleta modułów to lista przycisków z ikoną w bursztynie (narożniki 0.375rem, dopełnienie 0.5625rem 0.75rem); po najechaniu ramka staje się bursztynowa.

### Okno wyboru przystanku

Wyśrodkowany panel (szerokość 28.75rem, czyli 460px, narożniki 0.625rem, ramka 1px, tło granat kafelka, cień poziomu 4) na przyciemnionym tle. Wybrany słupek ma bursztynową ramkę i tło w poświacie „dziś”. Plakietka linii przy słupku: numer w bursztynie w stylu Data small, tło granat nagłówka z wewnętrznym obrysem 1px w granacie linii, narożniki 0.1875rem, dopełnienie 0.0625rem 0.375rem.

### Ikony

Ikony interfejsu to własny podzbiór Font Awesome Free 6.5.1 (styl solid), hostowany w `static/vendor/fontawesome/`. Ikony pogody to animowane pliki SVG amCharts w `static/weather-icons/`; animacja zatrzymuje się przy `prefers-reduced-motion: reduce`.

## Do's and Don'ts

### Do:

- **Do** nadawaj każdemu kafelkowi tę samą budowę: tło granat kafelka, ramka 1px, cień poziomu 2, narożniki 0.625rem, nagłówek w stylu Label.
- **Do** bierz cień z czterostopniowej skali (`--shadow-1` do `--shadow-4`) i zachowuj kolejność planów: podłoże, kafelek, okno.
- **Do** używaj koloru znaczeniowego tylko z jego znaczeniem: bursztyn (linia, godzina, jutro), zieleń (na żywo, dobrze), czerwień (dziś, spóźnione, źle), błękit (gdzie).
- **Do** definiuj każdy nowy kolor jako właściwość CSS z wartością dla obu motywów, w `:root` i `[data-theme="light"]`.
- **Do** sprawdzaj kontrast każdego tekstu na każdym jego tle w obu motywach; minimum to 4,5:1 (WCAG AA).
- **Do** podawaj rozmiary na tablicy w `rem`, a linie włosowe w `px`.
- **Do** zapisuj liczby pismem `--font-mono`, a słowa pismem `--font-ui`.
- **Do** bierz rozmiar każdego tekstu z pięciu tokenów skali (`--fs-caption`, `--fs-body`, `--fs-lead`, `--fs-data`, `--fs-headline`); poza skalą jest tylko zegar.
- **Do** dobieraj kolor tekstu z trzech poziomów: `--text`, `--text2`, `--dim`; na tle `--sep` używaj `--text2`.
- **Do** bierz zaokrąglenie z czterech tokenów: `--radius-badge`, `--radius-control`, `--radius-panel`, `--radius-tile`.
- **Do** nadawaj kolor frakcji odpadów tylko ikonie, z tokenu `--waste-…`; podpis zostaje w `--text2`.
- **Do** pokazuj w kafelku tylko całe wiersze, a liczbę ukrytych pozycji jako „+N” w nagłówku.
- **Do** oznaczaj nieaktualne dane znacznikiem „dane z GG:MM” w nagłówku kafelka, zamiast pokazywać pusty kafelek.
- **Do** wyłączaj ruch przy `prefers-reduced-motion: reduce`, tak jak robią to przenikanie zdjęć i ikony pogody.

### Don't:

- **Don't** upodabniaj tablicy do panelu sterowania smart home: ekranu pełnego przełączników, suwaków i ikon urządzeń.
- **Don't** upodabniaj tablicy do ekranu reklamowego ani telewizyjnego: dużo ruchu, jaskrawe kolory, animacje, przewijane paski.
- **Don't** wyróżniaj jednego kafelka kosztem pozostałych większą ramką, większym cieniem, jaśniejszym tłem ani kolorem; kafelki są równe.
- **Don't** używaj cienia jako ozdoby: kolorowych poświat, cieni bez przesunięcia ani cieni spoza skali.
- **Don't** wpisuj kolorów na sztywno w regułach komponentów; motywy różnią się wyłącznie wartościami właściwości CSS.
- **Don't** dodawaj przewijania na tablicy ani nie zostawiaj wiersza uciętego w połowie.
- **Don't** podawaj rozmiarów na tablicy w `px` poza liniami włosowymi 1px.
- **Don't** wpisuj rozmiaru pisma ani zaokrąglenia jako liczby w regule komponentu; oba pochodzą z tokenów.
- **Don't** kładź tekstu w `--dim` na tle `--sep`; w motywie jasnym ma tam kontrast 4,1:1.
- **Don't** dodawaj koloru tekstu dla pojedynczego komponentu; neutralny tekst ma trzy poziomy.
- **Don't** polegaj na krojach systemowych; IBM Plex Sans i IBM Plex Mono są dołączone do projektu.
- **Don't** używaj koloru znaczeniowego jako ozdoby.
