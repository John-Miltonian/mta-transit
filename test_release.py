"""Fresh-install, cache correctness, and publication privacy regressions."""

import contextlib
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import geometry
import transit


def sample_gtfs():
    files = {
        "stops.txt": "stop_id,stop_name,stop_lat,stop_lon,parent_station\n1,Origin,40,-74,\n2,Middle,40.02,-73.99,\n3,Terminal,40.04,-74,\n",
        "routes.txt": "route_id,route_short_name,route_long_name\nR,R,Sample line\n",
        "trips.txt": "route_id,service_id,trip_id,trip_headsign,shape_id\nR,daily,train,Terminal,shape\n",
        "calendar_dates.txt": "service_id,date,exception_type\ndaily,20261129,1\n",
        "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\ntrain,12:05:00,12:05:00,1,1\ntrain,12:10:00,12:10:00,2,2\ntrain,12:15:00,12:15:00,3,3\n",
        "shapes.txt": "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\nshape,40,-74,1\nshape,40.02,-73.99,2\nshape,40.04,-74,3\n",
    }
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return payload.getvalue()


class FreshInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.config = self.root / "config/settings.json"
        self.patches = [
            patch.object(transit, "DATA", self.data),
            patch.object(transit, "CONFIG", self.config),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def setup_data(self):
        with (
            patch.object(transit, "get", return_value=sample_gtfs()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return transit.setup()

    def test_empty_home_has_no_favorites_keys_or_automatic_downloads(self):
        env = dict(os.environ, MTA_TRANSIT_DATA=str(self.data), MTA_TRANSIT_CONFIG=str(self.config))
        output = subprocess.check_output(
            [sys.executable, str(Path(transit.__file__)), "status"], env=env, text=True
        )
        result = json.loads(output)
        self.assertFalse(result["ready"])
        self.assertFalse(result["hasKey"])
        self.assertEqual(result["pins"], [])
        self.assertEqual(result["journeys"], [])
        self.assertIsNone(result.get("barService"))
        self.assertFalse(self.data.exists())
        self.assertFalse(self.config.exists())

    def test_fresh_setup_routes_maps_and_filters_all_nine_feeds(self):
        self.assertEqual(self.setup_data(), {"ok": True, "feeds": 9})
        now = int(transit.dt.datetime(2026, 11, 29, 12, tzinfo=transit.TZ).timestamp())
        result = transit.plan("subway:1", "subway:3", "subway", now=now)
        self.assertEqual(result["legs"][0]["to"], "Terminal")
        self.assertTrue(result["legs"][0]["actualGeometry"])
        network = geometry.network("subway")
        self.assertEqual(len(network["stations"]), 3)
        self.assertTrue(all("subway:R" in station["routes"] for station in network["stations"]))
        self.assertTrue((self.data / "route-stops.json").exists())
        with contextlib.closing(sqlite3.connect(self.data / "schedule.sqlite")) as db:
            self.assertEqual(db.execute("SELECT count(distinct feed) FROM trips").fetchone()[0], 9)

    def test_failed_download_retains_previous_complete_databases(self):
        self.setup_data()
        before = {
            name: hashlib.sha256((self.data / name).read_bytes()).digest()
            for name in ("schedule.sqlite", "geometry.sqlite")
        }
        with patch.object(transit, "get", side_effect=ValueError("Download failed")):
            with self.assertRaises(ValueError):
                transit.setup()
        for name, digest in before.items():
            self.assertEqual(hashlib.sha256((self.data / name).read_bytes()).digest(), digest)

    def test_failed_geometry_build_retains_previous_complete_databases(self):
        self.setup_data()
        before = (self.data / "schedule.sqlite").read_bytes()
        with (
            patch.object(transit, "get", return_value=sample_gtfs()),
            patch.object(geometry, "build", side_effect=ValueError("Bad shape")),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(ValueError):
                transit.setup()
        self.assertEqual((self.data / "schedule.sqlite").read_bytes(), before)

    def test_cached_plan_expires_when_first_train_is_missed(self):
        self.setup_data()
        now = int(transit.dt.datetime(2026, 11, 29, 12, tzinfo=transit.TZ).timestamp())
        with patch.object(transit.time, "time", return_value=now):
            cold = transit.cached_plan("subway:1", "subway:3", "subway")
        for file in self.data.glob("plan-*.json"):
            os.utime(file, (now, now))
        with patch.object(transit.time, "time", return_value=now + 30):
            warm = transit.cached_plan("subway:1", "subway:3", "subway")
        self.assertTrue(warm["cached"])
        self.assertEqual(warm["arrival"], cold["arrival"])
        with patch.object(transit.time, "time", return_value=now + 301):
            with self.assertRaises(ValueError):
                transit.cached_plan("subway:1", "subway:3", "subway")
        for file in self.data.glob("plan-*.json"):
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)

    def test_immediate_repeat_uses_cache_despite_fractional_file_timestamp(self):
        self.setup_data()
        now = int(transit.time.time())
        result = {
            "legs": [{"mode": "Subway", "departure": now + 600, "arrival": now + 900}],
            "departure": now + 600,
            "arrival": now + 900,
            "updated": now,
        }
        with patch.object(transit, "plan", return_value=result) as planner:
            transit.cached_plan("subway:1", "subway:3", "subway")
            cached = transit.cached_plan("subway:1", "subway:3", "subway")
        self.assertTrue(cached["cached"])
        self.assertEqual(planner.call_count, 1)


if __name__ == "__main__":
    unittest.main()
