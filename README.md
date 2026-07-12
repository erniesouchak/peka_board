# PEKA Board

Konfigurowalny dashboard domowy (à la Home Assistant) na Raspberry Pi 5, wyświetlany w przeglądarce w trybie kiosk. Składa się z wielu tablic (boardów) z widgetami rozmieszczanymi na siatce — od odjazdów komunikacji miejskiej Poznania (ZTM/PEKA), przez pogodę i kalendarz, po wyniki sportowe.

## Funkcje

- **Wiele boardów** — każdy board to siatka widgetów (pozycja i rozmiar `x/y/w/h`); przełączanie aktywnego boardu na żywo przez SSE, bez przeładowania strony
- **Edytor webowy** — układ boardów i konfiguracja integracji przez przeglądarkę na `/config-page` (HTTP Basic auth, hasło w `config_password`)
- **Motywy** — jasny (`/light`) i ciemny (`/dark`), plus automatyczne przełączanie dzień/noc wg godzin (`theme.dark_from` / `dark_until`), pushowane do klientów przez SSE

### Widgety

- **Odjazdy ZTM Poznań** (`transit`) — dane GTFS statyczne + GTFS-RT (live, opóźnienia), z fallbackiem na `peka.poznan.pl/vm`
- **Pogoda** (`weather`) — aktualna + prognoza (Open-Meteo, bez klucza API)
- **Kalendarz** (`calendar`) — iCal (Google Calendar, Apple Calendar, Synology, inne)
- **Zdjęcia** (`photos`) — trzy źródła: Synology Photos (publiczny album), folder lokalny lub lista URL-i
- **Wywóz odpadów** (`waste`) — harmonogram KOM-LUB Luboń (kom-lub.com.pl)
- **Sport** (`sports`) — wyniki NFL, MLB i lig piłkarskich (nieoficjalne API ESPN)
- **Zegar** (`clock`)

## Sprzęt

- Raspberry Pi 5 4GB w obudowie Argon ONE V3
- Monitor 24" (iiyama X2483HSU) podłączony przez HDMI
- Karta microSD 64GB
- Mysz USB (wymagana dla ukrycia kursora)

## Wymagania systemowe

```bash
sudo apt install curl wtype unclutter -y
pip install -r requirements.txt --break-system-packages
```

## Instalacja

```bash
git clone https://github.com/erniesouchak/peka_board.git
cd peka_board
pip install -r requirements.txt --break-system-packages
cp board_config.json.example board_config.json
cp boards.json.example boards.json
nano board_config.json  # uzupełnij dane
```

## Konfiguracja

Konfiguracja to dwa pliki JSON (oba gitignorowane, przykłady w `*.example`):

### board_config.json — integracje i ustawienia

```json
{
  "config_password": "zmien_to_haslo",
  "synology": {
    "url":        "http://192.168.1.100:5000",
    "passphrase": "TwojPassphrase"
  },
  "photos": {
    "source":              "synology",
    "photo_interval_min":  5,
    "local_path":          "/path/to/photos",
    "urls":                []
  },
  "weather": {
    "lat": 52.345,
    "lon": 16.875
  },
  "calendar": {
    "ical_urls": [
      "https://calendar.google.com/calendar/ical/...",
      "https://p71-caldav.icloud.com/published/2/..."
    ]
  },
  "sports": {
    "nfl_team":     "Seattle Seahawks",
    "nfl_division": "NFC West",
    "mlb_team":     "Seattle Mariners",
    "mlb_division": "West",
    "mlb_league":   "American League",
    "soccer": [
      {"league": "eng.2", "team": "Southampton", "name": "Championship"},
      {"league": "ned.2", "team": "Vitesse",     "name": "Eerste Divisie"}
    ]
  },
  "board": {
    "max_bollards": 6,
    "max_rows": 16
  },
  "theme": {
    "dark_from": 21,
    "dark_until": 7
  }
}
```

- `config_password` — hasło HTTP Basic do `/config-page` i endpointów zapisujących konfigurację
- `photos.source` — `synology`, `local_folder` lub `url_list`
- `theme` — godziny automatycznego przełączania na motyw ciemny (od 21:00 do 7:00)

### boards.json — układ boardów i widgetów

Definiuje boardy i pozycje widgetów na siatce (przykład w `boards.json.example`). Nie trzeba edytować go ręcznie — układ konfiguruje się w edytorze webowym na `http://localhost:8080/config-page` (tam też przystanki/bollardy dla widgetu `transit`).

## Uruchomienie

```bash
cd ~/peka_board
uvicorn main:app --host 0.0.0.0 --port 8080
```

- Tablica: `http://localhost:8080/` (wymuszenie motywu: `/light`, `/dark`)
- Konfiguracja: `http://localhost:8080/config-page`

## Autostart na Raspberry Pi

### 1. Serwis systemd

```bash
sudo nano /etc/systemd/system/pekaboard.service
```

```ini
[Unit]
Description=PEKA Board
After=network.target

[Service]
User=ernie
WorkingDirectory=/home/ernie/peka_board
ExecStartPre=/bin/sleep 15
ExecStart=/home/ernie/.local/bin/uvicorn main:app --host 0.0.0.0 --port 8080
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable pekaboard
sudo systemctl start pekaboard
```

### 2. Autostart Chromium

```bash
mkdir -p ~/.config/autostart
nano ~/.config/autostart/pekaboard.desktop
```

```ini
[Desktop Entry]
Type=Application
Name=PEKA Board
Exec=bash -c "until curl -sf http://localhost:8080 > /dev/null 2>&1; do sleep 3; done && chromium --kiosk --password-store=basic --disable-gpu-vsync --disable-features=Translate http://localhost:8080/light"
```

### 3. Ukrycie kursora (labwc + wtype)

```bash
nano ~/.config/labwc/rc.xml
```

```xml
<?xml version="1.0"?>
<labwc_config>
  <keyboard>
    <keybind key="A-W-h">
      <action name="HideCursor" />
      <action name="WarpCursor" x="-1" y="-1" />
    </keybind>
  </keyboard>
</labwc_config>
```

```bash
nano ~/.config/labwc/autostart
```

Dodaj:
```bash
wtype -M alt -M logo h -m alt -m logo &
```

### 4. Uprawnienia sudo dla ydotoold (opcjonalne)

```bash
sudo nano /etc/sudoers.d/ydotool
```

```
ernie ALL=(ALL) NOPASSWD: /usr/local/bin/ydotoold, /usr/local/bin/ydotool
```

### 5. Restart GTFS o północy (cron)

```bash
crontab -e
```

Dodaj:
```
5 0 * * * systemctl restart pekaboard
```

## Zrzut ekranu przez SSH

```bash
# Na RPi:
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 grim ~/screenshot.png

# Na Windows (PowerShell):
scp ernie@malinowa.local:~/screenshot.png $HOME\screenshot.png

# Na macOS:
scp ernie@malinowa.local:~/screenshot.png ~/Desktop/screenshot.png
```

## Logi

```bash
journalctl -u pekaboard -f
journalctl -u pekaboard --since today
journalctl -u pekaboard -n 100
```

## Licencje i źródła danych

- Ikony pogody: [amCharts Animated Weather Icons](https://www.amcharts.com/free-animated-svg-weather-icons/) (CC BY 4.0)
- Dane GTFS: ZTM Poznań
- Pogoda: Open-Meteo (CC BY 4.0)
- Wyniki sportowe: nieoficjalne API ESPN
