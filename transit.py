#!/usr/bin/env python3
"""MTA Transit: bounded official-feed downloads, local schedule routing, live details."""

import argparse
import concurrent.futures
import csv
import datetime as dt
import fcntl
import hashlib
import heapq
import io
import json
import math
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/New_York")
DATA = Path(
    os.environ.get(
        "MTA_TRANSIT_DATA",
        Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "mta-transit",
    )
)
CONFIG = Path(
    os.environ.get(
        "MTA_TRANSIT_CONFIG",
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "mta-transit/settings.json",
    )
)
FEEDS = {
    "subway": ("gtfs_supplemented.zip", "Subway"),
    "lirr": ("gtfslirr.zip", "LIRR"),
    "mnr": ("gtfsmnr.zip", "Metro-North"),
    "bx": ("gtfs_bx.zip", "Bus"),
    "b": ("gtfs_b.zip", "Bus"),
    "m": ("gtfs_m.zip", "Bus"),
    "q": ("gtfs_q.zip", "Bus"),
    "si": ("gtfs_si.zip", "Bus"),
    "busco": ("gtfs_busco.zip", "Bus"),
}
RAIL = {
    "lirr": "lirr/gtfs-lirr",
    "mnr": "mnr/gtfs-mnr",
    "123456": "nyct/gtfs",
    "7": "nyct/gtfs-7",
    "ACE": "nyct/gtfs-ace",
    "BDFM": "nyct/gtfs-bdfm",
    "G": "nyct/gtfs-g",
    "JZ": "nyct/gtfs-jz",
    "L": "nyct/gtfs-l",
    "NQRW": "nyct/gtfs-nqrw",
    "SI": "nyct/gtfs-si",
}


def clean(value, limit=180):
    return "".join(c for c in str(value or "") if c.isprintable())[:limit]


def get(url, limit=20_000_000, timeout=25):
    # All callers use fixed HTTPS hosts; no arbitrary URL is accepted over IPC.
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MTA-Transit/1.1.0 (+https://github.com/John-Miltonian/mta-transit)"
        },
    )

    class SameHostRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            before, after = urllib.parse.urlsplit(url), urllib.parse.urlsplit(newurl)
            if after.scheme != "https" or after.hostname != before.hostname:
                raise ValueError("Unexpected redirect")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    with urllib.request.build_opener(SameHostRedirect()).open(request, timeout=timeout) as response:
        if response.geturl().split("/")[2] != url.split("/")[2]:
            raise ValueError("Unexpected redirect")
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Feed exceeds size limit")
    return content


def rows(archive, name):
    if name not in archive.namelist():
        return []
    info = archive.getinfo(name)
    if info.file_size > 1_500_000_000:
        raise ValueError("GTFS member exceeds size limit")
    return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", newline=""))


def seconds(text):
    h, m, s = map(int, text.split(":"))
    if not (0 <= h <= 71 and 0 <= m < 60 and 0 <= s < 60):
        raise ValueError("Invalid GTFS time")
    return h * 3600 + m * 60 + s


def setup():
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "update.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A schedule update is already running.")
        return build_schedule()


def build_schedule():
    stop_routes = {}

    def download(item):
        feed, (filename, _) = item
        payload = get("https://rrgtfsfeeds.s3.amazonaws.com/" + filename, 100_000_000, 60)
        path = DATA / (feed + ".zip")
        temp = path.with_suffix(".download")
        temp.write_bytes(payload)
        temp.replace(path)
        return feed

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for feed in pool.map(download, FEEDS.items()):
            print("Downloaded " + feed, file=sys.stderr, flush=True)
    tmp = DATA / "schedule.build.sqlite"
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript("""
        PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        PRAGMA temp_store=MEMORY; PRAGMA cache_size=-262144;
        CREATE TABLE stops(id TEXT PRIMARY KEY,feed TEXT,name TEXT,lat REAL,lon REAL,parent TEXT);
        CREATE TABLE trips(id TEXT PRIMARY KEY,feed TEXT,service TEXT,route TEXT,label TEXT,headsign TEXT);
        CREATE TABLE calendar(feed TEXT,service TEXT,start TEXT,end TEXT,days TEXT);
        CREATE TABLE dates(feed TEXT,service TEXT,date TEXT,type INTEGER);
        CREATE TABLE connections(trip TEXT,feed TEXT,service TEXT,src TEXT,dst TEXT,dep INTEGER,arr INTEGER);
        CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
    """)
    for feed, (_, mode) in FEEDS.items():
        with zipfile.ZipFile(DATA / (feed + ".zip")) as archive:
            prefix = feed + ":"
            route_map = {
                r["route_id"]: clean(r.get("route_short_name") or r.get("route_long_name"))
                for r in rows(archive, "routes.txt")
            }
            con.executemany(
                "INSERT INTO stops VALUES(?,?,?,?,?,?)",
                (
                    (
                        prefix + r["stop_id"],
                        feed,
                        clean(r["stop_name"]),
                        float(r["stop_lat"]),
                        float(r["stop_lon"]),
                        prefix + r["parent_station"] if r.get("parent_station") else "",
                    )
                    for r in rows(archive, "stops.txt")
                    if r.get("stop_lat") and r.get("stop_lon")
                ),
            )
            trips = {}
            for r in rows(archive, "trips.txt"):
                trips[r["trip_id"]] = (r["service_id"], r["route_id"])
                con.execute(
                    "INSERT INTO trips VALUES(?,?,?,?,?,?)",
                    (
                        prefix + r["trip_id"],
                        feed,
                        r["service_id"],
                        r["route_id"],
                        route_map.get(r["route_id"], ""),
                        clean(r.get("trip_headsign")),
                    ),
                )
            con.executemany(
                "INSERT INTO calendar VALUES(?,?,?,?,?)",
                (
                    (
                        feed,
                        r["service_id"],
                        r["start_date"],
                        r["end_date"],
                        "".join(
                            r[d]
                            for d in (
                                "monday",
                                "tuesday",
                                "wednesday",
                                "thursday",
                                "friday",
                                "saturday",
                                "sunday",
                            )
                        ),
                    )
                    for r in rows(archive, "calendar.txt")
                ),
            )
            con.executemany(
                "INSERT INTO dates VALUES(?,?,?,?)",
                (
                    (feed, r["service_id"], r["date"], int(r["exception_type"]))
                    for r in rows(archive, "calendar_dates.txt")
                ),
            )
            previous = {}
            batch = []
            for r in rows(archive, "stop_times.txt"):
                trip = r["trip_id"]
                if trip not in trips or not r.get("departure_time") or not r.get("arrival_time"):
                    continue
                stop_routes.setdefault(prefix + r["stop_id"], set()).add(
                    feed + ":" + trips[trip][1]
                )
                seq = int(r["stop_sequence"])
                src = previous.get(trip)
                dep, arr = seconds(r["departure_time"]), seconds(r["arrival_time"])
                if src:
                    if seq <= src[2] or arr < src[1]:
                        raise ValueError("Unordered stop times in " + feed)
                    batch.append(
                        (
                            prefix + trip,
                            feed,
                            trips[trip][0],
                            prefix + src[0],
                            prefix + r["stop_id"],
                            src[1],
                            arr,
                        )
                    )
                previous[trip] = (r["stop_id"], dep, seq)
                if len(batch) >= 20000:
                    con.executemany("INSERT INTO connections VALUES(?,?,?,?,?,?,?)", batch)
                    batch.clear()
            con.executemany("INSERT INTO connections VALUES(?,?,?,?,?,?,?)", batch)
            con.commit()
        print("Indexed " + feed, file=sys.stderr, flush=True)
    con.executescript(
        "CREATE INDEX departures ON connections(feed,service,dep); CREATE INDEX names ON stops(name COLLATE NOCASE);"
    )
    con.execute("INSERT INTO meta VALUES(?,?)", ("updated", str(int(time.time()))))
    con.commit()
    con.close()
    import geometry

    geometry_file = geometry.build(publish=False)
    if geometry_file is None:
        raise ValueError(
            "Route geometry did not finish indexing. Previous schedules were retained."
        )
    tmp.replace(DATA / "schedule.sqlite")
    geometry_file.replace(DATA / "geometry.sqlite")
    route_file = DATA / "route-stops.build.json"
    route_file.write_text(
        json.dumps(
            {
                "feeds": list(FEEDS),
                "stops": {sid: sorted(routes) for sid, routes in stop_routes.items()},
            },
            separators=(",", ":"),
        )
    )
    route_file.replace(DATA / "route-stops.json")
    return {"ok": True, "feeds": len(FEEDS)}


def db():
    path = DATA / "schedule.sqlite"
    if not path.exists():
        raise ValueError("Schedules need downloading. Choose Update schedules in Settings.")
    con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def search(query):
    query = clean(query, 100).strip()
    if len(query) < 2:
        return {"results": []}
    con = db()
    # Literal substring search, including characters significant in LIKE.
    found = con.execute(
        'SELECT * FROM stops WHERE instr(lower(name),lower(?))>0 AND parent="" ORDER BY CASE WHEN lower(name)=lower(?) THEN 0 ELSE 1 END, CASE feed WHEN "subway" THEN 0 WHEN "lirr" THEN 1 WHEN "mnr" THEN 2 ELSE 3 END,length(name) LIMIT 20',
        (query, query),
    ).fetchall()
    con.close()
    return {
        "results": [
            dict(id=r["id"], name=r["name"], mode=FEEDS[r["feed"]][1], lat=r["lat"], lon=r["lon"])
            for r in found
        ]
    }


def distance(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111_195, (a["lon"] - b["lon"]) * 84_000)


def active(con, day):
    stamp = day.strftime("%Y%m%d")
    services = {
        (r["feed"], r["service"])
        for r in con.execute("SELECT * FROM calendar WHERE start<=? AND end>=?", (stamp, stamp))
        if r["days"][day.weekday()] == "1"
    }
    for r in con.execute("SELECT * FROM dates WHERE date=?", (stamp,)):
        key = (r["feed"], r["service"])
        if r["type"] == 1:
            services.add(key)
        else:
            services.discard(key)
    return services


def services_at(stop_id, now=None, horizon=7200):
    now = int(now or time.time())
    con = db()
    stop = con.execute("SELECT * FROM stops WHERE id=?", (stop_id,)).fetchone()
    if not stop:
        con.close()
        raise ValueError("Choose a starting station or bus stop first.")
    ids = [stop_id] + [
        r["id"] for r in con.execute("SELECT id FROM stops WHERE parent=?", (stop_id,))
    ]
    placeholders = ",".join("?" for _ in ids)
    local = dt.datetime.fromtimestamp(now, TZ)
    found = {}
    for offset in (-1, 0, 1):
        day = local.date() + dt.timedelta(days=offset)
        midnight = int(dt.datetime.combine(day, dt.time(12), TZ).timestamp()) - 43200
        low, high = max(0, now - midnight), now + horizon - midnight
        if high < 0:
            continue
        for feed, service in active(con, day):
            if feed != stop["feed"]:
                continue
            query = (
                "SELECT c.trip,c.src,t.route,t.label,t.headsign,min(c.dep) departure FROM connections c JOIN trips t ON t.id=c.trip WHERE c.feed=? AND c.service=? AND c.dep>=? AND c.dep<=? AND c.src IN ("
                + placeholders
                + ") GROUP BY t.route,t.headsign,c.src LIMIT 40"
            )
            for r in con.execute(query, [feed, service, low, high] + ids):
                key = (r["route"], r["headsign"], r["src"])
                record = {
                    "mode": FEEDS[feed][1],
                    "feed": feed,
                    "route": r["route"],
                    "label": r["label"],
                    "headsign": r["headsign"],
                    "from": stop["name"],
                    "fromId": r["src"],
                    "to": r["headsign"],
                    "toId": "",
                    "trip": r["trip"],
                    "departure": r["departure"] + midnight,
                }
                if key not in found or record["departure"] < found[key]["departure"]:
                    found[key] = record
    con.close()
    if not found and stop["feed"] in ("mnr", "lirr") and horizon < 86400:
        return services_at(stop_id, now, horizon=86400)
    return {"services": sorted(found.values(), key=lambda r: (r["departure"], r["label"]))[:30]}


def plan(origin, destination, mode="all", now=None, horizon=1800, _context=None):
    con = db()
    now = int(now or time.time())
    stops = (
        _context["stops"]
        if _context is not None
        else {r["id"]: dict(r) for r in con.execute("SELECT * FROM stops")}
    )
    if origin not in stops or destination not in stops:
        con.close()
        raise ValueError("Choose a starting station or stop and a destination from search results.")
    if origin == destination:
        con.close()
        raise ValueError("Choose two different locations.")
    allowed = (
        set(FEEDS)
        if mode == "all"
        else (
            {"subway"}
            if mode == "subway"
            else {"lirr", "mnr"}
            if mode == "rail"
            else set(FEEDS) - {"subway", "lirr", "mnr"}
        )
    )
    if _context is None:
        grid = {}
        for sid, stop in stops.items():
            cell = (int(stop["lat"] * 400), int(stop["lon"] * 300))
            grid.setdefault(cell, []).append(sid)
        context = {"stops": stops, "grid": grid, "neighbors": {}, "services": {}}
    else:
        context = _context
    grid, neighbors = context["grid"], context["neighbors"]

    def nearby(sid):
        if sid not in neighbors:
            a = stops[sid]
            x, y = int(a["lat"] * 400), int(a["lon"] * 300)
            found = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for other in grid.get((x + dx, y + dy), []):
                        if other == sid:
                            continue
                        d = distance(a, stops[other])
                        if d <= 250:
                            found.append((other, max(60, math.ceil(d * 1.3 / 1.2))))
            neighbors[sid] = found
        return neighbors[sid]

    streams = []

    def departures(feed, service, midnight, low, high):
        cursor = con.execute(
            "SELECT trip,src,dst,dep,arr FROM connections WHERE feed=? AND service=? AND dep>=? AND dep<=? ORDER BY dep,arr,trip,src,dst",
            (feed, service, low, high),
        )
        for row in cursor:
            if row["src"] in stops and row["dst"] in stops:
                yield (
                    row["dep"] + midnight,
                    row["arr"] + midnight,
                    row["trip"],
                    row["src"],
                    row["dst"],
                    midnight,
                )

    local = dt.datetime.fromtimestamp(now, TZ)
    # Start with nearby departures; widen only if an optimal result needs it.
    for offset in (-1, 0, 1):
        day = local.date() + dt.timedelta(days=offset)
        # GTFS service time is elapsed seconds from local noon minus 12h (DST safe).
        midnight = int(dt.datetime.combine(day, dt.time(12), TZ).timestamp()) - 43200
        low, high = max(0, now - midnight), now + horizon - midnight
        if high < 0:
            continue
        if day not in context["services"]:
            context["services"][day] = active(con, day)
        for feed, service in context["services"][day]:
            if feed in allowed:
                streams.append(departures(feed, service, midnight, low, high))
    connections = heapq.merge(*streams)
    # Earliest-arrival connection scan with bounded boardings and walk transfers.
    best = {(origin, 0): (now, None)}
    onboard = {}
    reachable = {origin}
    aboard = set()
    best_destination = float("inf")

    def relax(sid, n, arrival, path, walk=True):
        nonlocal best_destination
        key = (sid, n)
        if any(best.get((sid, k), (float("inf"), None))[0] <= arrival for k in range(n)):
            return
        if key in best and best[key][0] <= arrival:
            return
        best[key] = (arrival, path)
        reachable.add(sid)
        if sid == destination and n > 0:
            best_destination = min(best_destination, arrival)
        if walk:
            for other, duration in nearby(sid):
                relax(
                    other,
                    n,
                    arrival + duration,
                    (
                        {
                            "mode": "walk",
                            "from": sid,
                            "to": other,
                            "departure": arrival,
                            "arrival": arrival + duration,
                        },
                        path,
                    ),
                    False,
                )

    relax(origin, 0, now, None)
    # Seed walking even though origin already has a label.
    for other, duration in nearby(origin):
        relax(
            other,
            0,
            now + duration,
            (
                {
                    "mode": "walk",
                    "from": origin,
                    "to": other,
                    "departure": now,
                    "arrival": now + duration,
                },
                None,
            ),
            False,
        )
    for departure, arrival, trip, src, dst, service_day in connections:
        if departure > best_destination:
            break
        instance = (trip, service_day)
        if src not in reachable and instance not in aboard:
            continue
        for n in range(1, 5):
            previous = onboard.get((instance, n))
            label = best.get((src, n - 1))
            if label and label[0] + (90 if n > 1 else 0) <= departure:
                # Keep a newly-boarded path only if this vehicle is not already reachable.
                if previous is None:
                    previous = label[1]
                    onboard[(instance, n)] = previous
                    aboard.add(instance)
            if (instance, n) not in onboard:
                continue
            previous = onboard[(instance, n)]
            leg = {
                "mode": "transit",
                "trip": trip,
                "from": src,
                "to": dst,
                "departure": departure,
                "arrival": arrival,
            }
            path = (leg, previous)
            relax(dst, n, arrival, path)
            onboard[(instance, n)] = path
            # Once aboard this vehicle, extra boardings cannot improve arrival.
            break
    choices = [
        (value[0], n, value[1]) for (sid, n), value in best.items() if sid == destination and n > 0
    ]
    if horizon < 14400 and (not choices or min(c[0] for c in choices) > now + horizon):
        con.close()
        rail_endpoint = stops[origin]["feed"] in ("mnr", "lirr") or stops[destination]["feed"] in (
            "mnr",
            "lirr",
        )
        next_horizon = 86400 if rail_endpoint and mode in ("rail", "all") else 14400
        result = plan(origin, destination, mode, now, horizon=next_horizon, _context=context)
        if next_horizon == 86400 and result["arrival"] - now > 14400:
            result["overnightSearch"] = True
        return result
    if not choices:
        con.close()
        # Commuter branches may shut down overnight. Keep the quick urban search
        # bounded, but find next-morning rail service instead of reporting failure.
        origin_rail = stops[origin]["feed"] in ("mnr", "lirr")
        destination_rail = stops[destination]["feed"] in ("mnr", "lirr")
        if horizon < 86400 and (
            mode == "rail" or (mode == "all" and (origin_rail or destination_rail))
        ):
            fallback_mode = "rail" if origin_rail and destination_rail else mode
            result = plan(origin, destination, fallback_mode, now, horizon=86400, _context=context)
            result["overnightSearch"] = True
            return result
        if mode == "rail":
            raise ValueError(
                "No scheduled railroad connection found in the next 24 hours. Try another station or refresh schedules."
            )
        raise ValueError(
            "No scheduled connection found in the next four hours. Try All modes, another nearby stop, or refresh schedules."
        )
    _, boards, path = min(choices, key=lambda x: (x[0], x[1]))
    legs = []
    while path:
        leg, path = path
        legs.append(dict(leg))
    legs.reverse()
    merged = []
    for leg in legs:
        if merged and leg.get("trip") and merged[-1].get("trip") == leg["trip"]:
            merged[-1]["to"] = leg["to"]
            merged[-1]["arrival"] = leg["arrival"]
        else:
            merged.append(leg)
    for leg in merged:
        for field in ("from", "to"):
            sid = leg[field]
            leg[field + "Id"] = sid
            leg[field] = stops[sid]["name"]
            leg[field + "Lat"] = stops[sid]["lat"]
            leg[field + "Lon"] = stops[sid]["lon"]
        if leg["mode"] == "transit":
            trip = dict(con.execute("SELECT * FROM trips WHERE id=?", (leg["trip"],)).fetchone())
            leg.update(
                feed=trip["feed"],
                route=trip["route"],
                label=trip["label"],
                headsign=trip["headsign"],
                mode=FEEDS[trip["feed"]][1],
            )
        import geometry

        leg["geometry"], leg["actualGeometry"] = geometry.segment(leg)
    updated = int(con.execute('SELECT value FROM meta WHERE key="updated"').fetchone()[0])
    con.close()
    return {
        "ok": True,
        "legs": merged,
        "departure": merged[0]["departure"],
        "arrival": merged[-1]["arrival"],
        "transfers": boards - 1,
        "updated": now,
        "scheduleUpdated": updated,
        "origin": origin,
        "destination": destination,
        "mode": mode,
    }


def cached_plan(origin, destination, mode="all"):
    """Reuse a static itinerary only while its first vehicle remains catchable."""
    schedule = DATA / "schedule.sqlite"
    if not schedule.exists():
        return plan(origin, destination, mode)
    stamp = schedule.stat()
    identity = json.dumps(
        [origin, destination, mode, stamp.st_mtime_ns, stamp.st_size], separators=(",", ":")
    )
    file = DATA / ("plan-" + hashlib.sha256(identity.encode()).hexdigest() + ".json")
    clock = time.time()
    now = int(clock)
    try:
        if (
            file.exists()
            and 0 <= clock - file.stat().st_mtime <= 300
            and file.stat().st_size <= 2_000_000
        ):
            result = json.loads(file.read_text())
            first = next((i for i, leg in enumerate(result["legs"]) if leg["mode"] != "walk"), None)
            if first is not None:
                walk = sum(leg["arrival"] - leg["departure"] for leg in result["legs"][:first])
                if now + walk <= result["legs"][first]["departure"]:
                    clock = now
                    for leg in result["legs"][:first]:
                        duration = leg["arrival"] - leg["departure"]
                        leg["departure"] = clock
                        leg["arrival"] = clock + duration
                        clock += duration
                    result["departure"] = result["legs"][0]["departure"]
                    result["updated"] = now
                    result["cached"] = True
                    return result
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        pass
    result = plan(origin, destination, mode, now=now)
    temporary = file.with_suffix("." + str(os.getpid()) + ".tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as handle:
            json.dump(result, handle, separators=(",", ":"))
        temporary.replace(file)
    except OSError:
        pass
    return result


def cached_feed(key, url, ttl=25, limit=20_000_000):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / ("live-" + key)
    if path.exists() and time.time() - path.stat().st_mtime < ttl:
        return path.read_bytes()
    content = get(url, limit)
    temporary = path.with_name(path.name + "." + str(os.getpid()) + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
    return content


def rail_live(leg):
    import gtfs_realtime_pb2 as gtfs

    feed = leg["feed"]
    label = leg["label"]
    route = leg["route"]
    special = {"GS": "123456", "FS": "BDFM", "H": "ACE", "SI": "SI"}
    key = (
        feed
        if feed in ("lirr", "mnr")
        else special.get(route)
        or next((k for k in RAIL if k not in ("lirr", "mnr") and route.rstrip("X") in k), None)
    )
    if not key:
        return {"status": "unavailable"}
    message = gtfs.FeedMessage()
    message.ParseFromString(
        cached_feed(
            key,
            "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/"
            + RAIL[key].replace("/", "%2F"),
        )
    )
    stamp = int(message.header.timestamp)
    if stamp < time.time() - 180 or stamp > time.time() + 120:
        return {"status": "stale", "timestamp": stamp}
    sid = leg["fromId"].split(":", 1)[1]
    tid = leg["trip"].split(":", 1)[1]
    arrivals = []
    location = None
    for entity in message.entity:
        if entity.HasField("trip_update"):
            update = entity.trip_update
            if update.trip.trip_id != tid and update.trip.route_id not in (leg["route"], label):
                continue
            for stop in update.stop_time_update:
                if stop.stop_id != sid and stop.stop_id.rstrip("NS") != sid:
                    continue
                event = stop.departure if stop.HasField("departure") else stop.arrival
                if not event.HasField("time") or event.time < time.time() - 30:
                    continue
                destination = update.stop_time_update[-1].stop_id if update.stop_time_update else ""
                arrivals.append(
                    {
                        "time": int(event.time),
                        "exactTrip": update.trip.trip_id == tid,
                        "cancelled": update.trip.schedule_relationship == 3
                        or stop.schedule_relationship == 1,
                        "stopId": stop.stop_id,
                        "destinationId": clean(destination),
                    }
                )
        if entity.HasField("vehicle") and entity.vehicle.trip.trip_id == tid:
            vehicle = entity.vehicle
            location = {
                "stopId": clean(vehicle.stop_id),
                "status": int(vehicle.current_status),
                "timestamp": int(vehicle.timestamp or stamp),
            }
            if vehicle.HasField("position"):
                location.update(lat=vehicle.position.latitude, lon=vehicle.position.longitude)
    exact = [a for a in arrivals if a["exactTrip"]]
    con = db()
    for item in arrivals:
        dest = item.get("destinationId", "")
        found = con.execute("SELECT name FROM stops WHERE id=?", (feed + ":" + dest,)).fetchone()
        item["destination"] = found["name"] if found else dest
    if location and location.get("stopId"):
        found = con.execute(
            "SELECT name FROM stops WHERE id=?", (feed + ":" + location["stopId"],)
        ).fetchone()
        if found:
            location["stopName"] = found["name"]
    con.close()
    return {
        "status": "live",
        "timestamp": stamp,
        "arrivals": sorted(exact or arrivals, key=lambda a: a["time"])[:4],
        "location": location,
        "exactTrip": bool(exact),
    }


def bus_live(leg):
    settings = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    key = settings.get("busTimeKey", "")
    if not key:
        return {"status": "keyRequired"}
    stop = leg["fromId"].split(":", 1)[1]
    route = leg["route"]
    if "_" not in route:
        route = ("MTABC" if leg["feed"] == "busco" else "MTA NYCT") + "_" + route
    params = urllib.parse.urlencode(
        {"key": key, "MonitoringRef": stop, "MaximumStopVisits": 6, "LineRef": route}
    )
    try:
        payload = json.loads(
            get(
                "https://bustime-classic.mta.info/api/siri/stop-monitoring.json?" + params,
                2_000_000,
            )
        )
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            return {"status": "keyRejected"}
        raise
    deliveries = (
        payload.get("Siri", {}).get("ServiceDelivery", {}).get("StopMonitoringDelivery", [])
    )
    arrivals = []
    timestamps = []
    for delivery in deliveries[:5]:
        if delivery.get("ErrorCondition"):
            return {"status": "unavailable"}
        for visit in delivery.get("MonitoredStopVisit", [])[:12]:
            journey = visit.get("MonitoredVehicleJourney", {})
            call = journey.get("MonitoredCall", {})
            observed = visit.get("RecordedAtTime")
            observed_ts = (
                int(dt.datetime.fromisoformat(observed.replace("Z", "+00:00")).timestamp())
                if observed
                else 0
            )
            if observed_ts < time.time() - 180:
                continue
            timestamps.append(observed_ts)
            expected = call.get("ExpectedArrivalTime") or call.get("ExpectedDepartureTime")
            arrival = (
                int(dt.datetime.fromisoformat(expected.replace("Z", "+00:00")).timestamp())
                if expected
                else None
            )
            location = journey.get("VehicleLocation", {})
            distances = call.get("Extensions", {}).get("Distances", {})
            destination = journey.get("DestinationName", "")
            if isinstance(destination, list):
                destination = destination[0] if destination else ""
            arrivals.append(
                {
                    "time": arrival,
                    "vehicle": clean(journey.get("VehicleRef")),
                    "destination": clean(destination),
                    "distance": clean(distances.get("PresentableDistance")),
                    "lat": location.get("Latitude"),
                    "lon": location.get("Longitude"),
                    "timestamp": observed_ts,
                }
            )
    return {
        "status": "live" if timestamps else "noVehicles",
        "timestamp": max(timestamps) if timestamps else int(time.time()),
        "arrivals": arrivals[:6],
        "exactTrip": False,
    }


def live(legs):
    if not isinstance(legs, list) or len(legs) > 30:
        raise ValueError("Invalid itinerary")

    def one(leg):
        if leg.get("mode") == "walk":
            return {"status": "walk"}
        if leg.get("feed") not in FEEDS:
            return {"status": "unavailable"}
        try:
            return rail_live(leg) if leg["feed"] in ("subway", "lirr", "mnr") else bus_live(leg)
        except Exception:
            # Never emit exception URLs: Bus Time URLs contain credentials.
            return {"status": "unavailable"}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return {"live": list(pool.map(one, legs)), "updated": int(time.time())}


def saved_journeys(request):
    file = CONFIG.parent / "journeys.json"
    entries = json.loads(file.read_text()) if file.exists() else []
    operation = request.get("operation", "read")
    if operation == "add":
        origin, destination, mode = (
            request.get("origin"),
            request.get("destination"),
            request.get("mode", "all"),
        )
        if origin == destination or mode not in ("all", "rail", "bus", "subway"):
            raise ValueError("Choose different starting and destination stops and a valid mode.")
        con = db()
        places = []
        try:
            for sid in (origin, destination):
                row = con.execute(
                    "SELECT id,name,feed,lat,lon FROM stops WHERE id=?", (sid,)
                ).fetchone()
                if not row:
                    raise ValueError(
                        "Choose both locations from the station or stop search results."
                    )
                places.append(
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "mode": FEEDS[row["feed"]][1],
                        "lat": row["lat"],
                        "lon": row["lon"],
                    }
                )
        finally:
            con.close()
        ident = json.dumps([origin, destination], separators=(",", ":"))
        entry = {"id": ident, "origin": places[0], "destination": places[1], "mode": mode}
        entries = [e for e in entries if e.get("id") != ident] + [entry]
        if len(entries) > 50:
            raise ValueError("Remove a saved trip before adding more than 50 favorites.")
    elif operation == "remove":
        entries = [e for e in entries if e.get("id") != request.get("id")]
    elif operation != "read":
        raise ValueError("Unknown saved-trip operation.")
    if operation != "read":
        CONFIG.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        temporary = file.with_suffix("." + str(os.getpid()) + ".tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            json.dump(entries, handle)
        temporary.replace(file)
    return {"journeys": entries}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "setup",
            "search",
            "plan",
            "live",
            "status",
            "configure",
            "pins",
            "network",
            "bar",
            "services",
            "journeys",
        ],
    )
    args = parser.parse_args()
    try:
        request = (
            json.loads(sys.stdin.read(100_001) or "{}")
            if args.action not in ("setup", "status")
            else {}
        )
        if args.action == "setup":
            result = setup()
        elif args.action == "status":
            settings = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
            result = {
                "ready": (DATA / "schedule.sqlite").exists(),
                "hasKey": bool(settings.get("busTimeKey")),
            }
            try:
                import gtfs_realtime_pb2  # noqa: F401 - validates the protobuf runtime

                result["realtimeReady"] = True
            except (ImportError, RuntimeError):
                result["realtimeReady"] = False
            bar_file = CONFIG.parent / "bar.json"
            if bar_file.exists():
                result.update(json.loads(bar_file.read_text()))
            result["pins"] = (
                json.loads((CONFIG.parent / "pins.json").read_text())
                if (CONFIG.parent / "pins.json").exists()
                else []
            )
            result["journeys"] = saved_journeys({})["journeys"]
        elif args.action == "bar":
            service = request.get("barService")
            if service is not None:
                if service.get("feed") not in FEEDS or service.get("mode") == "walk":
                    raise ValueError("Choose a transit service for the bar.")
                fields = (
                    "mode",
                    "feed",
                    "route",
                    "label",
                    "headsign",
                    "from",
                    "to",
                    "fromId",
                    "toId",
                    "trip",
                    "departure",
                )
                service = {
                    k: clean(service[k], 200) if isinstance(service.get(k), str) else service.get(k)
                    for k in fields
                }
            result = {"barService": service, "showBarTimes": request.get("showBarTimes") is True}
            CONFIG.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            file = CONFIG.parent / "bar.json"
            temporary = file.with_suffix(".tmp")
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump(result, handle)
            temporary.replace(file)
        elif args.action == "network":
            import geometry

            mode = request.get("mode", "subway")
            if mode not in ("subway", "bus", "rail"):
                raise ValueError("Choose a map mode.")
            result = geometry.network(mode)
        elif args.action == "pins":
            file = CONFIG.parent / "pins.json"
            pins = json.loads(file.read_text()) if file.exists() else []
            operation = request.get("operation", "read")
            if operation == "add":
                leg = request.get("leg", {})
                if leg.get("feed") not in FEEDS or leg.get("mode") == "walk":
                    raise ValueError("Choose a transit service to pin.")
                ident = clean(
                    leg.get("feed", "") + ":" + leg.get("route", "") + ":" + leg.get("fromId", ""),
                    300,
                )
                # Store only the bounded data needed for route/stop monitoring.
                fields = (
                    "mode",
                    "feed",
                    "route",
                    "label",
                    "headsign",
                    "from",
                    "to",
                    "fromId",
                    "toId",
                    "trip",
                    "fromLat",
                    "fromLon",
                    "toLat",
                    "toLon",
                )
                pin = {
                    k: clean(leg[k], 200) if isinstance(leg.get(k), str) else leg.get(k)
                    for k in fields
                }
                pin["id"] = ident
                pins = [p for p in pins if p.get("id") != ident] + [pin]
                pins = pins[-30:]
            elif operation == "remove":
                pins = [p for p in pins if p.get("id") != request.get("id")]
            if operation != "read":
                CONFIG.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                tmp = file.with_suffix(".tmp")
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as handle:
                    json.dump(pins, handle)
                tmp.replace(file)
            result = {"pins": pins}
        elif args.action == "configure":
            key = request.get("busTimeKey", "").strip()
            if not key or len(key) > 160 or not all(c.isalnum() or c == "-" for c in key):
                raise ValueError("Enter the API key exactly as supplied by MTA Bus Time.")
            CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(CONFIG.parent, 0o700)
            fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump({"busTimeKey": key}, handle)
            os.chmod(CONFIG, 0o600)
            result = {"hasKey": True}
        elif args.action == "journeys":
            result = saved_journeys(request)
        elif args.action == "services":
            result = services_at(request.get("stop"))
        elif args.action == "search":
            result = search(request.get("query", ""))
        elif args.action == "plan":
            result = cached_plan(
                request.get("origin"), request.get("destination"), request.get("mode", "all")
            )
        else:
            result = live(request.get("legs", []))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        # Only known local validation messages are safe to return.
        message = (
            str(error)
            if isinstance(error, ValueError)
            else "MTA data could not be loaded. Check your connection and try again."
        )
        print(json.dumps({"error": clean(message, 300)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
