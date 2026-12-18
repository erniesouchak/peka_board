# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Domownicy jednego domu — projekt jest budowany wyłącznie dla niego.

- **Domownicy przed wyjściem:** rzut oka w przelocie — kiedy odjeżdża autobus, jaka pogoda, co dziś w kalendarzu.
- **Rodzina przez cały dzień:** tablica stoi w salonie i jest w tle codziennego życia; patrzy się na nią wielokrotnie.
- **Dzieci i osoby starsze:** też z niej korzystają, więc treść musi być czytelna bez wysiłku i bez znajomości skrótów.
- **Goście:** widzą tablicę, choć nie są jej adresatami.
- **Administrator:** jedna osoba (właściciel), która ustawia układ i źródła danych ze strony konfiguracji, z komputera albo telefonu.

## Product Purpose

Przegląd dnia na jednym ekranie: odjazdy komunikacji, pogoda, kalendarz, wywóz odpadów, sport i zdjęcia. Żaden z widgetów informacyjnych nie jest ważniejszy od pozostałych — tablica spełnia swoją rolę, gdy jedno spojrzenie zastępuje sprawdzanie kilku aplikacji w telefonie.

## Positioning

Tablica złożona pod jeden konkretny dom: jego przystanki ZTM Poznań z danymi na żywo, jego harmonogram wywozu odpadów, kalendarze i zdjęcia domowników, jego drużyny. Nie jest produktem ogólnym i nie musi nim być.

## Operating Context

- Monitor 24" (1920×1080) w salonie, włączony cały czas, przeglądarka w trybie kiosku na Raspberry Pi.
- Bez myszy i dotyku: nikt nie przewija ani nie klika. Tablice i motyw przełącza keypad USB podłączony do Pi.
- Motyw jasny w dzień i ciemny w nocy, przełączany automatycznie o ustawionych godzinach.
- Serwis działa w kontenerze w sieci domowej; Pi tylko wyświetla.
- Źródła danych są zewnętrzne i bywają niedostępne (rozkłady i dane na żywo ZTM, prognoza pogody, kalendarze iCal, strona z harmonogramem odpadów, nieoficjalne API wyników sportowych).
- Konfiguracja odbywa się na osobnej stronie chronionej hasłem, otwieranej z innego urządzenia.

## Capabilities and Constraints

- Widgety: zegar, pogoda, kalendarz, zdjęcia (lokalny folder z podfolderami albo lista adresów), wywóz odpadów, odjazdy z przystanku, sport.
- Kilka tablic o własnym układzie na siatce 12 × 16; układ ustawia się w edytorze na stronie konfiguracji.
- Treść, która nie mieści się w kafelku, jest niedostępna — nie ma przewijania. Kafelek pokazuje tylko całe wiersze.
- Przy awarii źródła tablica pokazuje ostatnie dobre dane i oznacza je jako nieaktualne.
- Interfejs po polsku.
- Jedna instalacja, jeden administrator; nie ma kont użytkowników.

**Nieustalone:**

- Z jakiej odległości tablica jest zwykle czytana w salonie (od tego zależy najmniejszy dopuszczalny rozmiar tekstu).
- Czy przy gościach coś powinno być ukryte albo skrócone (np. tytuły wydarzeń z kalendarza).

## Brand Commitments

Nazwa: PEKA Board. Poza nazwą nie ma ustalonych zobowiązań co do marki.

## Evidence on Hand

- Działająca instalacja u właściciela; przykładowe pliki konfiguracji w `board_config.json.example` i `boards.json.example`.
- Brak badań z użytkownikami, opinii i statystyk użycia — nie należy ich zmyślać.

## Product Principles

1. **Jedno spojrzenie zamiast kilku aplikacji.** Każdy widget ma odpowiadać na swoje pytanie bez interakcji.
2. **Czytelne dla każdego domownika.** Dziecko i osoba starsza mają odczytać tablicę tak samo łatwo jak jej autor.
3. **Uczciwie o stanie danych.** Lepiej pokazać ostatnie dobre dane z informacją, że są stare, niż pusty kafelek albo dane udające aktualne.
4. **Tablica działa sama.** Żadnej obsługi na co dzień: bez klikania, bez przewijania, bez ręcznego odświeżania.
5. **Dla jednego domu.** Prostota i dopasowanie do tego domu są ważniejsze niż ogólność i liczba opcji.

## Accessibility & Inclusion

- Tablicę czytają dzieci i osoby starsze.
- Kontrast tekstu co najmniej WCAG AA w obu motywach (poziom przyjęty podczas audytu w grudniu 2026).
- Strona konfiguracji ma być obsługiwalna klawiaturą i z telefonu.
