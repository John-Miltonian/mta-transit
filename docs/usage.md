# MTA Transit

An Omarchy shell widget for New York MTA subway, bus, LIRR, and Metro-North journeys.

The panel opens directly to the trip form. Maps load on demand, and hidden map
views skip geometry processing and rendering. Short-trip searches start with a
30-minute departure window and expand to four hours when necessary, including
when a later departure could beat an early, slow service.
If no railroad connection is found in that window, railroad searches (and
all-mode trips between railroad stations) look ahead up to 24 hours for the next
morning's service. The panel labels this later departure and separates waiting
time from journey duration. The service/favorites picker also looks ahead for
railroad departures when its initial two-hour window is empty.

Planning a trip selects its first transit leg for the bar. **Show in bar** selects
another itinerary leg, and clicking a pinned service also selects it. The bar
shows the route and next live arrival (for example, `6 · 4 min`), marks stale data,
and labels any scheduled fallback explicitly. The selection survives restarts in
private `~/.config/mta-transit/bar.json`. While a service is selected, the bar
refreshes MTA once a minute even with the panel closed. Disable this under
**Data & settings → Show selected service arrivals in bar** to stop those requests.

Click **MTA Transit** in the bar. Search a starting station or bus stop, press Enter,
and select a result. Repeat for the destination, choose a mode, and select **Plan trip**.
Search uses station names and the street intersections used in bus stop names, rather
than street addresses. Trips depart now and search the next four hours, with up to
three transfers. Swap reverses the endpoints.

Routes use published schedules. Live MTA predictions and vehicle positions, where
available, appear alongside the itinerary. They do not recalculate the scheduled
route or protect transfers against delays. Bus results are departures for the
boarding stop and route; check each bus's destination. Rail predictions prefer the
planned trip when it can be matched, otherwise clearly show other departures.
Subway feeds commonly provide arrival predictions rather than GPS positions.
Walking transfers approximate street distance within 250 metres; they do not
provide street directions, accessible routing, fares, or reliable station access
times. Check MTA service alerts before traveling.

**Refresh live** requests current information. Automatic refresh is opt-in and runs
every 30 seconds only while the panel is open. Cached rail feeds expire after 25
seconds; live data older than three minutes is marked stale. Panel refresh stops when closed; selected-service bar refresh is configured separately. An already-started request can finish after closing.

Under **Data & settings**, replace the Bus Time key or update schedules. Schedule
updates download nine official feeds and build an atomic replacement SQLite index;
the prior complete index remains usable if updating fails. Downloads and indexing
can take several minutes and about 1.3 GB. Update before travel if the schedules
are old; supplemented subway schedules include most changes for seven days only.
The update is manual, with no background download or external routing service.

The API key is saved in `~/.config/mta-transit/settings.json` (mode 0600, containing
directory 0700). It travels only to the official MTA Bus Time HTTPS endpoint and
is not placed in command arguments or plugin code. Other live feeds and schedules
need no key. Schedules and short-lived rail feed caches live in
`~/.cache/mta-transit/`. The plugin requires Python 3 with `google.protobuf`;
the generated GTFS-Realtime decoder and its upstream schema are included.

Maps open OpenStreetMap in the default browser. No location is detected automatically.
The plugin searches and routes locally; live requests send stop/route identifiers
to MTA. Source and service alert links are available in the panel.

## Transit maps and pinned routes

**Saved trips** stores complete origin/destination pairs. Choose both endpoints
and use **Save this trip**, or **Save reverse trip** for the opposite direction.
Each direction has its own favorite. Click a saved trip to restore its stations
and travel mode and plan fresh departures, including any transfers. Saved trips
do not preserve dated train assignments or an old itinerary. Use × to remove one.
They persist privately in `~/.config/mta-transit/journeys.json` and are separate
from the service/boarding-stop favorites below.

The **Favorite routes** shelf and compact destination/countdown rows take visual
inspiration from [OMTArchy](https://github.com/Solicited-Tirade/OMTArchy), the
[tirade.nyc-subway marketplace plugin](https://plugins.omarchy.org/plugin.html?id=tirade.nyc-subway).
No upstream code is installed or executed. The same service/stop model works for
buses, LIRR, and Metro-North as well as the subway.

To favorite a route without planning a trip, choose a starting stop and open
**Services & favorites at …**. Click ☆ next to a service to save it; click the
destination to open its live arrivals and select it for the bar. Click a saved
favorite for one-tap tracking. Rail destinations are resolved from the live trip's
last reported stop. Service choices cover scheduled departures in the next two
hours and load only when you expand the picker.

The in-panel **Network map** has separate Subway, Bus, and Railroads views. It draws
MTA's actual GTFS shape coordinates, including published branches and alternate
service patterns. It is inspired by transit-map typography and line styling; it
does not invent routes or reuse an outdated system map. Choose a line in the map
filter, drag to pan, and scroll or use +/− to zoom. Dots mark stations/stops;
labels thin out when crowded. Selecting a line filters both paths and station
dots/labels using the timetable's route assignments, retaining shared stops.
The map is a geographic route diagram, with no street or coastline basemap.

**Your journey** clips the selected trips' GTFS paths to the boarding and alighting
locations. Reported live GPS positions appear as theme-accent markers when available;
walking links are dashed approximations. If MTA supplies no shape, the transit
path is omitted and a warning appears. Near-duplicate shape points may be reduced
by about 20 m for the network diagram, while preserving published coordinates.
Maps and schedule routing work offline once the data is downloaded.

Use **Pin this service & stop** on an itinerary leg to add it to **Pinned routes**.
Click its chip to get live arrivals at that boarding stop. Pins survive shell
restarts and are saved privately in `~/.config/mta-transit/pins.json`. Unpin removes
the stored service. These are route/stop favorites, rather than a promise to track
a particular dated vehicle trip indefinitely.

## Development

```sh
python -m unittest discover -s . -p test_transit.py -v
omarchy plugin validate .
omarchy agent look plugin .
```

Set `MTA_TRANSIT_DATA` to use an alternate schedule/cache directory during development.

Sources: https://www.mta.info/developers and https://api.mta.info/;
Bus Time: https://bustime-classic.mta.info/wiki/Developers/SIRIStopMonitoring.
This independent plugin is not affiliated with the MTA and uses no MTA logos or maps.
