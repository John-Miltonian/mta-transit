# MTA Transit

Live arrivals, saved trips, and real route maps for the Omarchy bar.

![MTA Transit using demonstration data](preview.png)

## What it does

- **Trips:** plan subway, bus, LIRR, and Metro-North journeys, including transfers and next-morning railroad service.
- **Arrivals:** compact route badges, reported destinations, and live countdowns. Favorite a service at its boarding stop.
- **Maps:** pan and zoom through MTA's actual GTFS paths. Selecting a line filters its stops and labels too.
- **Bar:** track a chosen service with a countdown such as `6 · 4 min`, or an explicitly labeled scheduled departure.
- **Saved trips:** save each origin/destination direction separately. Selecting one calculates current departures.
- **Your theme:** native typography, colors, keyboard focus, and reduced-motion behavior.

The plugin ships **without API keys, favorites, saved trips, location history, or downloaded schedules**. Preview images use demonstration data.

## Install

Requires Omarchy's Quickshell plugin shell and native `qs.Ui.KeyboardPanel` toolkit, Python 3.11+, and `python-protobuf` 7.36.1 or newer (before version 8).

On Omarchy/Arch, install the Python dependency in your terminal:

```sh
sudo pacman -S --needed python python-protobuf
omarchy plugin add https://github.com/John-Miltonian/mta-transit.git --enable
```

Open **MTA Transit → Settings → Update schedules** once. This explicitly downloads and indexes nine official feeds. Allow several minutes and approximately 1.3 GB for local data. Later opens use that index; there is no automatic schedule download.

Subway, LIRR, and Metro-North live feeds need no key. For live buses, obtain your own [MTA Bus Time key](https://bustime-classic.mta.info/wiki/Developers/Index) and enter it in Settings. A missing bus key does not disable train planning or maps.

## Use

1. In **Trips**, search each station or bus stop, press Enter, and select a result.
2. Choose the mode and **Plan trip**.
3. Use **Save this trip** or **Save reverse trip** for your regular journeys.
4. In **Arrivals**, open **Services & favorites** for the starting stop and use ☆ to favorite a service.
5. Select a service or choose **Show in bar** to track its next arrival.

Search accepts station names and the street intersections used in bus-stop names. It does not geocode arbitrary addresses. Keyboard input, Tab navigation, Enter search, and Escape dismissal use Omarchy's native panel.

## Performance and data

Routing runs in a separate process. It streams timetable connections, reuses context during fallback searches, and caches still-catchable itineraries for up to five minutes. Maps load on demand and skip hidden geometry. Pan/zoom moves the existing image immediately, then redraws at rest.

**Schedules and live information are distinct.** Trip selection uses schedules; live predictions do not recalculate transfers or account for every disruption. Walking links are approximate, within 250 m, and are not street directions or accessible routing. Missing shape geometry is omitted rather than invented. Check service alerts before traveling.

Short searches start with 30 minutes of departures and widen as needed. Trips involving railroads can look ahead 24 hours across overnight service gaps. Waiting and journey duration are shown separately. Complex overnight, multimodal searches can still take several seconds on the first request.

## Privacy and refresh

Preferences use `$XDG_CONFIG_HOME/mta-transit` (default `~/.config/mta-transit`); schedules and caches use `$XDG_CACHE_HOME/mta-transit` (default `~/.cache/mta-transit`). Keys and private trip data use mode 0600.

- No automatic location detection, telemetry, or third-party routing service.
- Panel refresh is opt-in, every 30 seconds only while the panel/map window is open.
- A selected bar service refreshes MTA once a minute even with the panel closed. Disable **Show selected service arrivals in bar** to stop it.
- Live requests use fixed official MTA HTTPS hosts. Bus Time receives your key and selected stop/route identifiers. OpenStreetMap links open only when clicked.

See [the full usage guide](docs/usage.md), [data and security notes](docs/security.md), and [release checks](docs/development.md).

## Remove

```sh
omarchy plugin remove johnmiltonian.mta-transit
```

Preferences and downloaded data are retained. To erase them too, delete the `mta-transit` directories inside your own configuration and cache directories. The plugin does not change other plugins, keyboard bindings, or system services.

## Development

```sh
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -v
.venv/bin/ruff check .
.venv/bin/ruff format --check .
omarchy plugin validate .
omarchy agent look plugin .
.venv/bin/python scripts/check_release.py
.venv/bin/python scripts/package.py
```

Tests use synthetic GTFS archives and isolated settings; they require neither an API key nor network access. `MTA_TRANSIT_DATA` and `MTA_TRANSIT_CONFIG` override data/settings locations for testing. Release packaging uses an explicit file allowlist and never reads personal preferences.

## Credits and license

[Official MTA data and terms](https://www.mta.info/developers). Independent software; not affiliated with or endorsed by MTA. No MTA logos or official map artwork are bundled.

Arrival-board design inspiration: [OMTArchy](https://github.com/Solicited-Tirade/OMTArchy). Its code is not included.

[MIT](LICENSE), with the GTFS-Realtime schema and generated binding under [Apache-2.0](LICENSES/Apache-2.0.txt). See [NOTICE](NOTICE).
