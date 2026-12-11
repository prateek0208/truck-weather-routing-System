from django.test import SimpleTestCase

from . import geo, recommend
from .risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE, assess
from .planner import sample_miles


class RiskTests(SimpleTestCase):
    def score(self, wind=0, rain=0, snow=0, load=20000):
        return assess(wind, rain, snow, load).score

    def test_wind_bands(self):
        self.assertEqual(self.score(wind=24.9), LOW)
        self.assertEqual(self.score(wind=25), MODERATE)
        self.assertEqual(self.score(wind=35), HIGH)
        self.assertEqual(self.score(wind=45), SEVERE)
        self.assertEqual(self.score(wind=55), NO_TRAVEL)

    def test_rain_bands(self):
        self.assertEqual(self.score(rain=0.09), LOW)
        self.assertEqual(self.score(rain=0.10), MODERATE)
        self.assertEqual(self.score(rain=0.25), HIGH)
        self.assertEqual(self.score(rain=0.50), SEVERE)
        self.assertEqual(self.score(rain=1.00), SEVERE)
        self.assertEqual(self.score(rain=1.01), NO_TRAVEL)

    def test_snow_bands(self):
        self.assertEqual(self.score(snow=0.49), LOW)
        self.assertEqual(self.score(snow=0.5), MODERATE)
        self.assertEqual(self.score(snow=1.0), HIGH)
        self.assertEqual(self.score(snow=2.0), SEVERE)
        self.assertEqual(self.score(snow=3.0), SEVERE)
        self.assertEqual(self.score(snow=3.01), NO_TRAVEL)

    def test_worst_condition_wins(self):
        self.assertEqual(self.score(wind=26, rain=0.3, snow=0.6), HIGH)

    def test_load_rules(self):
        self.assertEqual(self.score(wind=56, load=0), NO_TRAVEL)
        self.assertEqual(self.score(wind=50, load=30001), NO_TRAVEL)
        self.assertEqual(self.score(wind=50, load=30000), SEVERE)
        self.assertEqual(self.score(wind=40, load=40001), SEVERE)
        self.assertEqual(self.score(wind=40, load=40000), HIGH)
        self.assertTrue(assess(40, 0, 0, 50000).load_adjusted)
        self.assertEqual(self.score(wind=30, load=80000), MODERATE)  # rule only applies from 35 mph


def fake_route(name, no_travel, severe, high, avg, hours):
    return {"name": name, "duration_h": hours,
            "stats": {"miles_by_level": {"no_travel": no_travel, "severe": severe, "high": high}, "avg_risk": avg}}


class RecommendTests(SimpleTestCase):
    def names(self, routes, interval=25):
        return [r["name"] for r in recommend.rank(routes, interval)]

    def test_severe_miles_override_time(self):
        fast = fake_route("Fast", 0, 30, 0, 0.5, 5)
        safe = fake_route("Safe", 0, 0, 0, 0.0, 9)           # 4 h slower, still wins
        self.assertEqual(self.names([fast, safe])[0], "Safe")

    def test_no_travel_route_is_never_recommended_over_a_drivable_one(self):
        a = fake_route("A", 25, 0, 0, 0.0, 1)
        b = fake_route("B", 0, 50, 50, 2.0, 9)
        ordered = recommend.rank([a, b])
        self.assertEqual(ordered[0]["name"], "B")
        self.assertIn("No Travel", recommend.explain(ordered))

    def test_all_blocked_prefers_less_no_travel(self):
        a = fake_route("A", 100, 0, 0, 1.0, 5)
        b = fake_route("B", 25, 30, 0, 1.0, 9)
        ordered = recommend.rank([a, b])
        self.assertEqual(ordered[0]["name"], "B")
        self.assertIn("Every route", recommend.explain(ordered))

    def test_no_travel_counts_as_severe_or_worse(self):
        a = fake_route("A", 50, 0, 0, 1.0, 5)       # equal blocked status, fewer NT miles wins
        b = fake_route("B", 50, 30, 0, 1.0, 5)
        self.assertEqual(self.names([a, b])[0], "A")

    def test_high_miles_win_when_delay_is_small(self):
        fast = fake_route("Fast", 0, 0, 60, 0.9, 10)
        safe = fake_route("Safe", 0, 0, 0, 0.3, 10.5)        # +30 min <= 72 min allowance
        ordered = recommend.rank([fast, safe], 25)
        self.assertEqual(ordered[0]["name"], "Safe")
        self.assertEqual(ordered[0]["extra_minutes"], 30)

    def test_high_miles_lose_when_delay_is_large(self):
        fast = fake_route("Fast", 0, 0, 60, 0.9, 10)
        safe = fake_route("Safe", 0, 0, 0, 0.3, 13)          # +3 h > allowance
        ordered = recommend.rank([fast, safe], 25)
        self.assertEqual(ordered[0]["name"], "Fast")
        self.assertIn("slower", recommend.explain(ordered, 25))

    def test_avg_risk_edge_respects_allowance(self):
        fast = fake_route("Fast", 0, 0, 0, 1.0, 10)
        safe = fake_route("Safe", 0, 0, 0, 0.5, 10.4)
        self.assertEqual(self.names([fast, safe])[0], "Safe")
        safe["duration_h"] = 12
        self.assertEqual(self.names([fast, safe])[0], "Fast")

    def test_noise_below_tolerance_is_ignored(self):
        a = fake_route("A", 0, 3, 0, 0.1, 5)                 # 3 mi < 6.25 mi (a quarter spacing) at 25-mi spacing
        b = fake_route("B", 0, 0, 0, 0.1, 6)
        self.assertEqual(self.names([a, b])[0], "A")

    def test_one_extra_severe_checkpoint_is_never_ignored(self):
        a = fake_route("A", 0, 12.5, 0, 0.1, 5)              # an end checkpoint owns interval/2 = 12.5 mi
        b = fake_route("B", 0, 0, 0, 0.1, 6)
        self.assertEqual(self.names([a, b])[0], "B")

    def test_time_breaks_ties(self):
        a = fake_route("A", 0, 0, 0, 0.0, 8)
        b = fake_route("B", 0, 0, 0, 0.0, 6)
        self.assertEqual(self.names([a, b])[0], "B")

    def test_segments_sum_to_total(self):
        miles = sample_miles(103.0, 25)
        self.assertEqual(miles, [0.0, 25.0, 50.0, 75.0, 100.0, 103.0])
        self.assertAlmostEqual(sum(recommend.segment_lengths(miles)), 103.0)


class GeoTests(SimpleTestCase):
    def test_offset_point_is_perpendicular(self):
        pts = [(0.0, 0.0), (0.0, 1.0)]                      # heading east along the equator
        cum = geo.cumulative_miles(pts)
        lat, lon = geo.offset_point(pts, cum, cum[-1] / 2, 10)
        self.assertAlmostEqual(lat, 10 / 69.0, places=3)    # left of east = north
        self.assertAlmostEqual(lon, 0.5, places=3)
        self.assertLess(geo.offset_point(pts, cum, 10, -10)[0], 0)

    def test_point_at_and_simplify(self):
        pts = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0)]
        cum = geo.cumulative_miles(pts)
        mid = geo.point_at(pts, cum, cum[-1] / 2)
        self.assertAlmostEqual(mid[1], 0.5, places=3)
        self.assertEqual(len(geo.simplify(pts)), 2)


# ---- End-to-end with the external APIs mocked --------------------------------
import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import Client

from .services import weather as wx


def _line(lat0, lon0, lat1, lon1, n=200):
    return [(lat0 + (lat1 - lat0) * i / n, lon0 + (lon1 - lon0) * i / n) for i in range(n + 1)]


def _fake_routes(origin, dest):
    out = []
    for k, bulge in enumerate((0.0, 1.0, -1.0)):
        pts = [(la + bulge * (0.5 - abs(i / 200 - 0.5)), lo) for i, (la, lo) in
               enumerate(_line(origin["lat"], origin["lon"], dest["lat"], dest["lon"]))]
        out.append({"points": pts, "distance_mi": geo.cumulative_miles(pts)[-1], "duration_s": (8 + k) * 3600, "via": f"I-{k}"})
    return out


def _fake_series(points, start_date, end_date):
    start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
    n = ((end_date - start_date).days + 1) * 24
    return {wx.key(*p): wx.Series(start, [40.0] * n, [0.0] * n, [0.0] * n) for p in points}


class PlanApiTests(SimpleTestCase):
    def post(self, **over):
        body = {"origin": {"lat": 41.0, "lon": -87.0}, "destination": {"lat": 36.0, "lon": -87.0},
                "departure": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
                "load_lb": 42000, "interval_miles": 25}
        body.update(over)
        return Client().post("/api/plan/", json.dumps(body), content_type="application/json")

    @mock.patch("routing.planner.weather.fetch_series", side_effect=_fake_series)
    @mock.patch("routing.planner.routing.fetch_routes", side_effect=_fake_routes)
    def test_plan(self, *_):
        resp = self.post()
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        r = data["routes"][0]
        self.assertEqual(r["checkpoints"][0]["mile"], 0)
        self.assertAlmostEqual(r["checkpoints"][-1]["mile"], r["distance_mi"], places=0)
        self.assertEqual(len(r["truck_by_hour"]), 49)
        heat = data["heat"]["points"]
        self.assertGreater(len(heat), 30)
        self.assertEqual(len(heat[0]["risk_by_hour"]), 49)
        self.assertEqual(heat[0]["eta_risk"], 3)  # 40 mph + 42,000 lb => Severe at the truck's ETA
        lons = {p["lat"] for p in heat}
        self.assertGreater(len({round(p["lon"], 1) for p in heat}), 1)  # samples spread sideways, not only along the route
        self.assertEqual(r["checkpoints"][0]["risk"]["level"], "severe")  # 40 mph + 42,000 lb
        self.assertTrue(r["checkpoints"][0]["risk"]["load_adjusted"])
        self.assertAlmostEqual(sum(r["stats"]["miles_by_level"].values()), r["distance_mi"], delta=1)
        self.assertEqual(data["recommended_route_id"], data["routes"][0]["id"])

    def test_validation(self):
        self.assertEqual(self.post(interval_miles=7).status_code, 400)
        self.assertEqual(self.post(load_lb="abc").status_code, 400)
        self.assertEqual(self.post(departure="2000-01-01T00:00:00Z").status_code, 400)
        self.assertEqual(self.post(origin={"lat": 1}).status_code, 400)


def _lateral_routes(origin, dest):
    """Three N-S routes separated sideways (longitude), fastest = straight."""
    out = []
    for k, bulge in enumerate((0.0, 2.0, -2.0)):
        pts = [(la, lo + bulge * (0.5 - abs(i / 200 - 0.5))) for i, (la, lo) in
               enumerate(_line(origin["lat"], origin["lon"], dest["lat"], dest["lon"]))]
        out.append({"points": pts, "distance_mi": geo.cumulative_miles(pts)[-1], "duration_s": (8 + k) * 3600, "via": f"I-{k}"})
    return out


def _calm_series(points, start_date, end_date):
    start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
    n = ((end_date - start_date).days + 1) * 24
    return {wx.key(*p): wx.Series(start, [5.0] * n, [0.0] * n, [0.0] * n) for p in points}


class DemoStormAndForecastLimitTests(SimpleTestCase):
    def post(self, **over):
        body = {"origin": {"lat": 41.0, "lon": -87.0}, "destination": {"lat": 36.0, "lon": -87.0},
                "departure": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
                "load_lb": 20000, "interval_miles": 25}
        body.update(over)
        return Client().post("/api/plan/", json.dumps(body), content_type="application/json")

    @mock.patch("routing.planner.weather.fetch_series", side_effect=_calm_series)
    @mock.patch("routing.planner.routing.fetch_routes", side_effect=_lateral_routes)
    def test_demo_storm_shows_every_level_and_load_rules(self, *_):
        data = self.post(demo_storm=True).json()
        levels = {c["risk"]["level"] for r in data["routes"] for c in r["checkpoints"]}
        self.assertTrue({"low", "moderate", "high", "no_travel"} <= levels, levels)
        self.assertNotEqual(data["recommended_route_id"], "a")      # fastest route is in the storm core
        self.assertTrue(any("SIMULATED" in w for w in data["warnings"]))
        self.assertEqual(max(p["eta_risk"] for p in data["heat"]["points"]), 4)
        light = sum(c["risk"]["load_adjusted"] for r in data["routes"] for c in r["checkpoints"])
        heavy_data = self.post(demo_storm=True, load_lb=45000).json()
        heavy = sum(c["risk"]["load_adjusted"] for r in heavy_data["routes"] for c in r["checkpoints"])
        self.assertEqual(light, 0)
        self.assertGreater(heavy, 0)

    @mock.patch("routing.planner.weather.fetch_series", side_effect=_calm_series)
    @mock.patch("routing.planner.routing.fetch_routes", side_effect=_lateral_routes)
    def test_no_storm_by_default(self, *_):
        data = self.post().json()
        self.assertEqual({c["risk"]["level"] for r in data["routes"] for c in r["checkpoints"]}, {"low"})
        self.assertEqual(data["warnings"], [])

    @mock.patch("routing.planner.weather.fetch_series", side_effect=_calm_series)
    @mock.patch("routing.planner.routing.fetch_routes")
    def test_forecast_limit_is_reported_not_hidden(self, fake_routes, *_):
        fake_routes.side_effect = lambda o, d: [dict(r, duration_s=60 * 3600) for r in _lateral_routes(o, d)]
        data = self.post(departure=(datetime.now(timezone.utc) + timedelta(days=14)).isoformat()).json()
        self.assertLess(data["heat_hours"], 48)
        self.assertEqual(len(data["heat"]["points"][0]["risk_by_hour"]), data["heat_hours"] + 1)
        self.assertTrue(any("slider stops" in w for w in data["warnings"]))
        self.assertTrue(any("end of the available forecast" in w for w in data["warnings"]))
        route = data["routes"][0]
        self.assertTrue(route["beyond_forecast"])
        self.assertTrue(route["checkpoints"][-1]["beyond_forecast"])
        self.assertFalse(route["checkpoints"][0]["beyond_forecast"])

    def test_series_covers(self):
        start = datetime(2026, 12, 11, tzinfo=timezone.utc)
        s = wx.Series(start, [0.0] * 24, [0.0] * 24, [0.0] * 24)
        self.assertTrue(s.covers(start + timedelta(hours=23)))
        self.assertFalse(s.covers(start + timedelta(hours=25)))
        self.assertFalse(s.covers(start - timedelta(hours=2)))
