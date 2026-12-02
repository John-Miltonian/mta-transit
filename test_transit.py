import datetime as dt
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import geometry
import transit


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.change = patch.object(transit, "DATA", self.data)
        self.change.start()
        self.now = int(dt.datetime(2026, 11, 28, 12, tzinfo=transit.TZ).timestamp())
        self.con = sqlite3.connect(self.data / "schedule.sqlite")
        self.con.executescript("""
            CREATE TABLE stops(id TEXT,feed TEXT,name TEXT,lat REAL,lon REAL,parent TEXT);
            CREATE TABLE trips(id TEXT,feed TEXT,service TEXT,route TEXT,label TEXT,headsign TEXT);
            CREATE TABLE calendar(feed TEXT,service TEXT,start TEXT,end TEXT,days TEXT);
            CREATE TABLE dates(feed TEXT,service TEXT,date TEXT,type INTEGER);
            CREATE TABLE connections(trip TEXT,feed TEXT,service TEXT,src TEXT,dst TEXT,dep INTEGER,arr INTEGER);
            CREATE TABLE meta(key TEXT,value TEXT);
        """)
        self.con.executemany(
            "INSERT INTO stops VALUES(?,?,?,?,?,?)",
            [(sid, "subway", sid, 40 + i * 0.02, -74, "") for i, sid in enumerate(["A", "B", "C"])],
        )
        self.con.execute(
            'INSERT INTO calendar VALUES("subway","daily","20260101","20261231","1111111")'
        )
        self.con.execute('INSERT INTO meta VALUES("updated",?)', (str(self.now),))
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.change.stop()
        self.tmp.cleanup()

    def connection(self, trip, src, dst, dep, arr):
        self.con.execute('INSERT INTO trips VALUES(?,"subway","daily","1","1","C")', (trip,))
        self.con.execute(
            'INSERT INTO connections VALUES(?,"subway","daily",?,?,?,?)',
            (trip, src, dst, 43200 + dep, 43200 + arr),
        )
        self.con.commit()

    def test_transfer_beats_later_direct_train(self):
        self.connection("first", "A", "B", 60, 300)
        self.connection("second", "B", "C", 420, 600)
        self.connection("direct", "A", "C", 120, 900)
        result = transit.plan("A", "C", now=self.now)
        self.assertEqual([leg["trip"] for leg in result["legs"]], ["first", "second"])
        self.assertEqual(result["transfers"], 1)
        self.assertEqual(result["arrival"], self.now + 600)

    def test_cannot_make_transfer_without_buffer(self):
        self.connection("first", "A", "B", 60, 300)
        self.connection("missed", "B", "C", 330, 500)
        self.connection("direct", "A", "C", 120, 900)
        self.assertEqual(transit.plan("A", "C", now=self.now)["legs"][0]["trip"], "direct")

    def test_same_vehicle_is_one_leg(self):
        self.connection("through", "A", "B", 60, 300)
        self.con.execute(
            'INSERT INTO connections VALUES("through","subway","daily","B","C",43520,43800)'
        )
        self.con.commit()
        result = transit.plan("A", "C", now=self.now)
        self.assertEqual(len(result["legs"]), 1)
        self.assertEqual(result["legs"][0]["to"], "C")
        self.assertEqual(result["transfers"], 0)

    def test_service_exception_and_mode_restriction(self):
        self.connection("train", "A", "C", 60, 300)
        with self.assertRaises(ValueError):
            transit.plan("A", "C", mode="bus", now=self.now)
        self.con.execute('INSERT INTO dates VALUES("subway","daily","20261128",2)')
        self.con.commit()
        with self.assertRaises(ValueError):
            transit.plan("A", "C", now=self.now)

    def test_walk_to_nearby_platform(self):
        self.con.execute('INSERT INTO stops VALUES("P","subway","Platform",40.00001,-74,"A")')
        self.con.commit()
        self.connection("train", "P", "C", 120, 600)
        result = transit.plan("A", "C", now=self.now)
        self.assertEqual([leg["mode"] for leg in result["legs"]], ["walk", "Subway"])

    def test_widens_search_for_later_departure(self):
        self.connection("later", "A", "C", 2000, 2500)
        self.assertEqual(transit.plan("A", "C", now=self.now)["legs"][0]["trip"], "later")

    def test_service_picker_finds_child_platforms(self):
        self.con.execute('INSERT INTO stops VALUES("P","subway","Platform",40,-74,"A")')
        self.con.commit()
        self.connection("train", "P", "C", 60, 300)
        services = transit.services_at("A", now=self.now)["services"]
        self.assertEqual(len(services), 1)
        self.assertEqual(services[0]["fromId"], "P")
        self.assertEqual(services[0]["label"], "1")

    def test_network_stop_membership_uses_routes_not_nearby_geometry(self):
        self.con.execute('INSERT INTO stops VALUES("P","subway","Platform",40,-74,"A")')
        self.con.execute('INSERT INTO stops VALUES("U","subway","Other line only",40,-74,"")')
        self.con.commit()
        self.connection("first", "P", "C", 60, 300)
        self.connection("other", "U", "B", 60, 300)
        self.con.execute('UPDATE trips SET route="2",label="2" WHERE id="other"')
        self.con.commit()
        geo = sqlite3.connect(self.data / "geometry.sqlite")
        geo.executescript(
            "CREATE TABLE trips(id TEXT,shape TEXT);CREATE TABLE shapes(feed TEXT,id TEXT,points TEXT);"
        )
        geo.executemany("INSERT INTO trips VALUES(?,?)", [("first", "one"), ("other", "two")])
        geo.executemany(
            'INSERT INTO shapes VALUES("subway",?,?)',
            [
                ("one", json.dumps([[40, -74], [40.04, -74]])),
                ("two", json.dumps([[40, -74], [40.02, -74]])),
            ],
        )
        geo.commit()
        geo.close()
        (self.data / "network-subway.json").write_text(json.dumps({"stations": [], "lines": []}))
        network = geometry.network("subway")
        stations = {s["id"]: s for s in network["stations"]}
        self.assertEqual(stations["A"]["routes"], ["subway:1"])
        self.assertEqual(stations["U"]["routes"], ["subway:2"])
        self.assertEqual(stations["C"]["routes"], ["subway:1"])
        self.assertNotIn("P", stations)
        self.assertEqual(network["stationRouteVersion"], 1)
        (self.data / "route-stops.json").write_text(
            json.dumps(
                {
                    "feeds": ["subway"],
                    "stops": {
                        "P": ["subway:1"],
                        "C": ["subway:1"],
                        "U": ["subway:2"],
                        "B": ["subway:2"],
                    },
                }
            )
        )
        (self.data / "network-subway.json").unlink()
        indexed = {s["id"]: s["routes"] for s in geometry.network("subway")["stations"]}
        self.assertEqual(indexed, {sid: station["routes"] for sid, station in stations.items()})

    def test_widens_before_accepting_slow_connection(self):
        self.connection("slow", "A", "C", 60, 10000)
        self.connection("express", "A", "C", 2200, 2800)
        self.assertEqual(transit.plan("A", "C", now=self.now)["legs"][0]["trip"], "express")

    def test_overnight_rail_branch_finds_morning_transfer(self):
        self.connection("branch", "A", "B", 6 * 3600, 7 * 3600)
        self.connection("mainline", "B", "C", 7 * 3600 + 600, 9 * 3600)
        for table in ["stops", "calendar", "trips", "connections"]:
            self.con.execute("UPDATE " + table + ' SET feed="mnr"')
        self.con.commit()
        for mode in ["rail", "all"]:
            result = transit.plan("A", "C", mode=mode, now=self.now)
            self.assertTrue(result["overnightSearch"])
            self.assertEqual(result["transfers"], 1)
            self.assertEqual([leg["trip"] for leg in result["legs"]], ["branch", "mainline"])
        services = transit.services_at("A", now=self.now)["services"]
        self.assertEqual(services[0]["departure"], self.now + 6 * 3600)

    def test_overnight_mixed_trip_keeps_bus_connection(self):
        self.con.execute('INSERT INTO stops VALUES("P","m","Bus boarding",40.02,-74,"")')
        self.con.execute('UPDATE stops SET feed="mnr" WHERE id IN ("A","B")')
        self.con.execute('UPDATE stops SET feed="m" WHERE id="C"')
        self.con.commit()
        self.connection("rail", "A", "B", 6 * 3600, 7 * 3600)
        self.connection("bus", "P", "C", 7 * 3600 + 600, 7 * 3600 + 1200)
        for trip, feed in [("rail", "mnr"), ("bus", "m")]:
            self.con.execute("UPDATE trips SET feed=? WHERE id=?", (feed, trip))
            self.con.execute("UPDATE connections SET feed=? WHERE trip=?", (feed, trip))
            self.con.execute(
                'INSERT INTO calendar VALUES(?,"daily","20260101","20261231","1111111")', (feed,)
            )
        self.con.commit()
        result = transit.plan("A", "C", mode="all", now=self.now)
        self.assertEqual([leg["mode"] for leg in result["legs"]], ["Metro-North", "walk", "Bus"])
        self.assertTrue(result["overnightSearch"])

    def test_trip_instance_cannot_continue_on_next_days_vehicle(self):
        self.con.execute('INSERT INTO stops VALUES("D","subway","Upstream",40.06,-74,"")')
        self.con.commit()
        self.connection("through", "A", "D", 0, 180)
        self.con.executemany(
            'INSERT INTO connections VALUES("through","subway","daily",?,?,?,?)',
            [("D", "B", 43440, 43560), ("B", "C", 43620, 43800)],
        )
        self.con.commit()
        with self.assertRaises(ValueError):
            transit.plan("B", "D", "subway", now=self.now + 300, horizon=86400)

    def test_search_treats_markup_as_data(self):
        self.con.execute(
            'INSERT INTO stops VALUES(?,"subway",?,41,-74,"")',
            ("malicious", '<img src="https://example.invalid/tracker">'),
        )
        self.con.commit()
        self.assertIn("<img", transit.search("<img")["results"][0]["name"])
        qml = (Path(__file__).parent / "PlainText.qml").read_text()
        self.assertIn("textFormat: Text.PlainText", qml)
        widget = (Path(__file__).parent / "TransitWidget.qml").read_text()
        self.assertNotIn("tooltipText: modelData", widget)


class GeometryTests(unittest.TestCase):
    def test_trip_map_preserves_real_bend_and_clips_to_boarding_stops(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(transit, "DATA", Path(folder)):
            db = sqlite3.connect(Path(folder) / "geometry.sqlite")
            db.executescript(
                "CREATE TABLE trips(id TEXT,shape TEXT);CREATE TABLE shapes(feed TEXT,id TEXT,points TEXT);"
            )
            points = [[40, -74], [40.01, -74], [40.01, -73.99], [40.02, -73.99], [40.03, -73.99]]
            db.execute('INSERT INTO trips VALUES("subway:t","shape")')
            db.execute('INSERT INTO shapes VALUES("subway","shape",?)', (json.dumps(points),))
            db.commit()
            db.close()
            leg = {
                "mode": "Subway",
                "feed": "subway",
                "trip": "subway:t",
                "fromLat": 40.01,
                "fromLon": -74,
                "toLat": 40.02,
                "toLon": -73.99,
            }
            actual, known = geometry.segment(leg)
            self.assertTrue(known)
            self.assertEqual(actual, points[1:4])

    def test_missing_vehicle_path_is_omitted(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(transit, "DATA", Path(folder)):
            self.assertEqual(geometry.segment({"mode": "Subway"}), ([], False))


class PinsTests(unittest.TestCase):
    def test_saved_trips_keep_directions_separate_and_replan_from_ids(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(transit, "DATA", Path(folder)),
            patch.object(transit, "CONFIG", Path(folder) / "settings.json"),
        ):
            con = sqlite3.connect(Path(folder) / "schedule.sqlite")
            con.execute("CREATE TABLE stops(id TEXT,name TEXT,feed TEXT,lat REAL,lon REAL)")
            con.executemany(
                "INSERT INTO stops VALUES(?,?,?,?,?)",
                [
                    ("mnr:A", "Origin", "mnr", 40.8, -73.9),
                    ("mnr:B", "Destination", "mnr", 41.5, -73.1),
                ],
            )
            con.commit()
            con.close()
            request = {
                "operation": "add",
                "origin": "mnr:A",
                "destination": "mnr:B",
                "mode": "rail",
            }
            first = transit.saved_journeys(request)["journeys"]
            reverse = transit.saved_journeys(dict(request, origin="mnr:B", destination="mnr:A"))[
                "journeys"
            ]
            self.assertEqual(len(reverse), 2)
            self.assertNotEqual(reverse[0]["id"], reverse[1]["id"])
            self.assertEqual(transit.saved_journeys({})["journeys"], reverse)
            self.assertNotIn("departure", reverse[0])
            self.assertEqual(len(transit.saved_journeys(request)["journeys"]), 2)
            self.assertEqual(len(transit.saved_journeys(dict(request, mode="all"))["journeys"]), 2)
            remaining = transit.saved_journeys({"operation": "remove", "id": first[0]["id"]})[
                "journeys"
            ]
            self.assertEqual(remaining[0]["origin"]["id"], "mnr:B")
            self.assertEqual((Path(folder) / "journeys.json").stat().st_mode & 0o777, 0o600)

    def test_pins_persist_and_can_be_removed_without_saving_geometry(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(transit, "CONFIG", Path(folder) / "settings.json"),
        ):

            def request(payload):
                output = io.StringIO()
                with (
                    patch.object(sys, "argv", ["transit.py", "pins"]),
                    patch.object(sys, "stdin", io.StringIO(json.dumps(payload))),
                    patch.object(sys, "stdout", output),
                ):
                    transit.main()
                return json.loads(output.getvalue())

            pin = {
                "feed": "subway",
                "route": "1",
                "label": "1",
                "mode": "Subway",
                "fromId": "subway:127S",
                "from": "Times Sq",
                "geometry": [[40, -74]],
            }
            added = request({"operation": "add", "leg": pin})["pins"]
            self.assertEqual(len(added), 1)
            self.assertNotIn("geometry", added[0])
            self.assertEqual(request({})["pins"], added)
            self.assertEqual(request({"operation": "remove", "id": added[0]["id"]})["pins"], [])

    def test_bar_selection_survives_restart_without_disclosing_key(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(transit, "CONFIG", Path(folder) / "settings.json"),
        ):
            transit.CONFIG.write_text(json.dumps({"busTimeKey": "private-example"}))

            def request(action, payload):
                output = io.StringIO()
                with (
                    patch.object(sys, "argv", ["transit.py", action]),
                    patch.object(sys, "stdin", io.StringIO(json.dumps(payload))),
                    patch.object(sys, "stdout", output),
                ):
                    transit.main()
                return json.loads(output.getvalue())

            service = {
                "mode": "Subway",
                "feed": "subway",
                "route": "6",
                "label": "6",
                "fromId": "subway:631S",
            }
            request("bar", {"barService": service, "showBarTimes": True})
            saved = request("status", {})
            self.assertEqual(saved["barService"]["label"], "6")
            self.assertTrue(saved["showBarTimes"])
            self.assertNotIn("private-example", json.dumps(saved))
            self.assertEqual(
                json.loads(transit.CONFIG.read_text())["busTimeKey"], "private-example"
            )


if __name__ == "__main__":
    unittest.main()
