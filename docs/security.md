# Data and security notes

Omarchy plugins run in the desktop shell. This plugin starts its Python helper with argument arrays and sends user input over stdin. It does not build commands from station names, responses, or credentials.

Fixed HTTPS hosts: `rrgtfsfeeds.s3.amazonaws.com` for schedules, `api-endpoint.mta.info` for rail feeds, and `bustime-classic.mta.info` for buses. Cross-host redirects are rejected before following them. Requests have timeouts and response-size limits. ZIP members are read through `zipfile`; nothing downloaded is extracted or executed.

Data appears in explicit plain-text QML components or Canvas text. No downloaded QML, JavaScript, shell commands, installation hooks, or privileged helpers are used. Administrator access is not needed. Keys travel over stdin rather than process arguments. HTTP exceptions containing key-bearing URLs are not returned to the UI.

Private files:

| File | Contents |
| --- | --- |
| `settings.json` | Your Bus Time key |
| `journeys.json` | Saved origin/destination trips |
| `pins.json` | Favorite services and boarding stops |
| `bar.json` | Chosen bar service and refresh preference |
| `plan-*.json` in cache | Short-lived route results |

These files are excluded from release archives. Keys and private route/preference files use mode 0600. Schedule and geometry caches contain public MTA data. No personal preferences are seeded on a new installation.

Both databases finish building before current files are replaced. A failed download or failed geometry build retains the prior databases. Plan caches are tied to the schedule file generation and reused only while the first vehicle remains catchable.

The planner does not implement fares, accessible journeys, every GTFS transfer restriction, or live rerouting. Public reports should omit keys, precise home/work locations, and private settings. Marketplace automated checks are not a security audit.
