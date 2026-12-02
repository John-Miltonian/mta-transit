"""Build compact, offline MTA route geometry from official GTFS shapes."""

import json
import sqlite3
import sys
import zipfile
from collections import defaultdict

import transit


def build(selected=None, publish=True):
    tmp = transit.DATA / "geometry.build.sqlite"
    if not selected:
        tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(
        "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE IF NOT EXISTS trips(id TEXT PRIMARY KEY, shape TEXT); CREATE TABLE IF NOT EXISTS shapes(feed TEXT,id TEXT,points TEXT,PRIMARY KEY(feed,id));"
    )
    for feed in transit.FEEDS:
        if selected and feed not in selected:
            continue
        if db.execute("SELECT 1 FROM shapes WHERE feed=? LIMIT 1", (feed,)).fetchone():
            continue
        with zipfile.ZipFile(transit.DATA / (feed + ".zip")) as z:
            db.executemany(
                "INSERT OR REPLACE INTO trips VALUES(?,?)",
                (
                    (feed + ":" + r["trip_id"], r.get("shape_id", ""))
                    for r in transit.rows(z, "trips.txt")
                ),
            )
            shapes = defaultdict(list)
            for r in transit.rows(z, "shapes.txt"):
                lat, lon = float(r["shape_pt_lat"]), float(r["shape_pt_lon"])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    continue
                shapes[r["shape_id"]].append((int(r["shape_pt_sequence"]), lat, lon))
            for sid, pts in shapes.items():
                pts.sort()
                points = [[round(a, 6), round(b, 6)] for _, a, b in pts]
                db.execute(
                    "INSERT INTO shapes VALUES(?,?,?)",
                    (feed, sid, json.dumps(points, separators=(",", ":"))),
                )
            db.commit()
        print("Mapped " + feed, file=sys.stderr, flush=True)
    complete = db.execute("SELECT count(distinct feed) FROM shapes").fetchone()[0] == len(
        transit.FEEDS
    )
    db.close()
    if complete:
        if publish:
            tmp.replace(transit.DATA / "geometry.sqlite")
        return transit.DATA / "geometry.sqlite" if publish else tmp
    return None


def segment(leg):
    if leg["mode"] == "walk":
        return [[leg["fromLat"], leg["fromLon"]], [leg["toLat"], leg["toLon"]]], False
    file = transit.DATA / "geometry.sqlite"
    if not file.exists():
        return [], False
    db = sqlite3.connect("file:" + str(file) + "?mode=ro", uri=True)
    row = db.execute(
        "SELECT s.points FROM shapes s JOIN trips t ON s.id=t.shape WHERE s.feed=? AND t.id=?",
        (leg["feed"], leg["trip"]),
    ).fetchone()
    db.close()
    if not row:
        return [], False
    pts = json.loads(row[0])
    if not pts:
        return [], False

    def squared(point, lat, lon):
        return (point[0] - lat) ** 2 + ((point[1] - lon) * 0.76) ** 2

    start = min(range(len(pts)), key=lambda i: squared(pts[i], leg["fromLat"], leg["fromLon"]))
    # Preserve travel order, including loops. Match the alighting stop downstream.
    finish = min(range(start, len(pts)), key=lambda i: squared(pts[i], leg["toLat"], leg["toLon"]))
    points = pts[start : finish + 1]
    if len(points) < 2:
        return [], False

    # Ramer-Douglas-Peucker at roughly 12 m, preserving real bends and endpoints.
    def simplify(points):
        if len(points) < 3:
            return points
        a, b = points[0], points[-1]
        dx, dy = (b[0] - a[0]), (b[1] - a[1]) * 0.76
        den = dx * dx + dy * dy
        maxdist, index = 0, 0
        for i, p in enumerate(points[1:-1], 1):
            x, y = p[0] - a[0], (p[1] - a[1]) * 0.76
            t = max(0, min(1, (x * dx + y * dy) / den)) if den else 0
            dist = (x - t * dx) ** 2 + (y - t * dy) ** 2
            if dist > maxdist:
                maxdist, index = dist, i
        if maxdist > 0.00011**2:
            return simplify(points[: index + 1])[:-1] + simplify(points[index:])
        return [a, b]

    return simplify(points), True


def network(mode="subway"):
    file = transit.DATA / "geometry.sqlite"
    if not file.exists():
        raise ValueError("Route geometry needs downloading with Update schedules.")
    cached = transit.DATA / ("network-" + mode + ".json")
    latest = max(file.stat().st_mtime, (transit.DATA / "schedule.sqlite").stat().st_mtime)
    if cached.exists() and cached.stat().st_mtime >= latest:
        result = json.loads(cached.read_text())
        if result.get("stationRouteVersion") == 1:
            return result
    allowed = (
        {"subway"}
        if mode == "subway"
        else {"lirr", "mnr"}
        if mode == "rail"
        else set(transit.FEEDS) - {"subway", "lirr", "mnr"}
    )
    db = sqlite3.connect(file)
    db.execute("ATTACH DATABASE ? AS schedule", (str(transit.DATA / "schedule.sqlite"),))
    placeholders = ",".join("?" for _ in allowed)
    rows = db.execute(
        "SELECT DISTINCT t.feed,t.route,t.label,g.shape FROM schedule.trips t JOIN main.trips g ON g.id=t.id WHERE t.feed IN ("
        + placeholders
        + ")",
        tuple(allowed),
    ).fetchall()
    lines = []
    seen = set()
    # Keep every distinct published shape, including alternate branches and directions.
    for feed, route, label, shape in rows:
        key = (feed, route, shape)
        if key in seen:
            continue
        seen.add(key)
        row = db.execute(
            "SELECT points FROM shapes WHERE feed=? AND id=?", (feed, shape)
        ).fetchone()
        if not row:
            continue
        points = json.loads(row[0])
        # Drop points less than ~20 m apart, keeping endpoints and all actual coordinates.
        reduced = []
        for pt in points:
            if (
                not reduced
                or ((pt[0] - reduced[-1][0]) ** 2 + ((pt[1] - reduced[-1][1]) * 0.76) ** 2)
                > 0.00018**2
            ):
                reduced.append(pt)
        if points and reduced[-1] != points[-1]:
            reduced.append(points[-1])
        if len(reduced) > 1:
            lines.append(
                {
                    "feed": feed,
                    "route": route,
                    "label": label,
                    "mode": transit.FEEDS[feed][1],
                    "geometry": reduced,
                    "actualGeometry": True,
                }
            )
    # Timetable membership, not geometric proximity: nearby parallel lines may
    # have different stops. Include both edge endpoints so termini are retained.
    membership = defaultdict(set)
    route_file = transit.DATA / "route-stops.json"
    route_index = None
    if (
        route_file.exists()
        and route_file.stat().st_mtime >= (transit.DATA / "schedule.sqlite").stat().st_mtime
    ):
        candidate = json.loads(route_file.read_text())
        if allowed.issubset(set(candidate.get("feeds", []))):
            route_index = candidate["stops"]
    if route_index is not None:
        membership.update({sid: set(routes) for sid, routes in route_index.items()})
    else:
        for src, dst, feed, route in db.execute(
            "SELECT c.src,c.dst,c.feed,t.route FROM schedule.connections c NOT INDEXED JOIN schedule.trips t ON t.id=c.trip WHERE c.feed IN ("
            + placeholders
            + ")",
            tuple(allowed),
        ):
            route_key = feed + ":" + route
            membership[src].add(route_key)
            membership[dst].add(route_key)
    station_rows = db.execute(
        "SELECT id,name,lat,lon,parent FROM schedule.stops WHERE feed IN (" + placeholders + ")",
        tuple(allowed),
    ).fetchall()
    for sid, _, _, _, parent in station_rows:
        if parent:
            membership[parent].update(membership.get(sid, ()))
    nodes = []
    names = {}
    for sid, name, lat, lon, parent in station_rows:
        if parent:
            continue
        key = (name, round(lat, 4), round(lon, 4))
        if key in names:
            existing = nodes[names[key]]
            existing["routes"] = sorted(set(existing["routes"]) | membership.get(sid, set()))
            continue
        names[key] = len(nodes)
        nodes.append(
            {
                "id": sid,
                "name": name,
                "lat": lat,
                "lon": lon,
                "routes": sorted(membership.get(sid, ())),
            }
        )
    db.close()
    result = {"lines": lines, "stations": nodes, "mode": mode, "stationRouteVersion": 1}
    tmp = cached.with_suffix("." + str(transit.os.getpid()) + ".tmp")
    try:
        tmp.write_text(json.dumps(result, separators=(",", ":")))
        tmp.replace(cached)
    except OSError:
        pass  # Cache failure must not prevent a readable map from opening.
    return result


if __name__ == "__main__":
    build(sys.argv[1:] or None)
