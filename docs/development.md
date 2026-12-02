# Development and release

## Structure

- `TransitWidget.qml`: controller, bar, processes, focus, and navigation.
- `TripView.qml`, `ArrivalsView.qml`, `MapsView.qml`, `SettingsView.qml`: product views.
- `TransitMap.qml`: theme-aware paths with deferred redraw during interaction.
- `transit.py`: feeds, local routing, arrivals, and private preferences.
- `geometry.py`: actual shapes and exact route-to-stop membership.
- `test_transit.py`, `test_release.py`: routing, privacy, fresh install, cache, and recovery regressions.

The minimum protobuf runtime follows the generated binding: 7.36.1. Regenerate with `protoc --python_out=. gtfs-realtime.proto`, update constraints when needed, and test the new minimum. Retain the schema's Apache header.

## Check a candidate

Run the README commands, then test on Omarchy: open each view, type in both fields, check a saved trip and reverse, filter a map line, and check a service in the bar.

`scripts/check_release.py` checks required files, manifest, translation keys, file allowlist, and credential-shaped literals. `scripts/package.py` builds deterministic archives and checksums. Private settings, schedules, keys, caches, compiled Python files, and personal favorites are never inputs.

Previews must use an isolated `MTA_TRANSIT_CONFIG` and demonstration data. Never publish desktop captures showing email, credentials, favorites, or private locations. The root `preview.png` is a plugin-only demonstration capture.

## Publish

1. Pass local checks and CI, including fresh install.
2. Include a root manifest, install/removal README, MIT license, Apache notice, and clean preview.
3. Publish the source repository and verify its exact commit.
4. Follow [the publishing guide](https://plugins.omarchy.org/publish.html) and [CLI/AI submission instructions](https://github.com/omacom/omarchy-plugin-marketplace/blob/main/SUBMISSION.md).
5. Use category **Widgets**, tags **bar, quickshell**, and preserve the required form headings and checklist. The owner must review and approve the completed submission before an agent creates the issue.

A maintainer must approve the validated commit before it appears in the catalog.
