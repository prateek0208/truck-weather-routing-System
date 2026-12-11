"""Orchestration: routes -> checkpoints -> weather at ETA -> risk -> ranking, plus the heatmap corridor."""
from datetime import datetime, time, timedelta, timezone

from django.conf import settings

from . import geo, recommend
from .demo import DemoStorm
from .risk import LEVELS, assess
from .services import routing, weather

HEAT_HOURS = 48
MAX_FORECAST_DAYS_AHEAD = 15       # Open-Meteo serves 16 days including today
HEAT_TARGET_SPACING_MI = 12.0      # along-route spacing of heatmap samples (independent of checkpoint spacing)
HEAT_ALONG_MIN, HEAT_ALONG_MAX = 6, 40
HEAT_HALF_WIDTH_MI = 15.0          # corridor half-width: samples on the route and 15 mi either side
HEAT_CELL_DEG = 0.05               # ~3.5 mi grid used to merge overlapping routes


def sample_miles(total, interval):
    miles, m = [0.0], float(interval)
    while m < total - 1:
        miles.append(m)
        m += interval
    miles.append(total)
    return miles


def heat_samples(points, cum, total_mi):
    """Corridor samples for one route: [(mile, lat, lon)] on the centre line and both sides."""
    n = min(max(round(total_mi / HEAT_TARGET_SPACING_MI) + 1, HEAT_ALONG_MIN), HEAT_ALONG_MAX)
    spacing = total_mi / (n - 1)
    half = min(HEAT_HALF_WIDTH_MI, max(4.0, total_mi * 0.08))
    out = []
    for i in range(n):
        m = spacing * i
        for off in (-half, 0.0, half):
            lat, lon = geo.point_at(points, cum, m) if off == 0 else geo.offset_point(points, cum, m, off)
            out.append((m, lat, lon))
    return out, spacing, half


def plan_trip(origin, destination, departure, load_lb, interval_miles, demo_storm=False):
    raw = routing.fetch_routes(origin, destination)
    factor = settings.TRUCK_TIME_FACTOR
    for r in raw:
        r["duration_h"] = r["duration_s"] / 3600 * factor

    today = datetime.now(timezone.utc).date()
    start_date = departure.date()
    end_date = min(
        (departure + timedelta(hours=max(r["duration_h"] for r in raw) + HEAT_HOURS + 1)).date(),
        today + timedelta(days=MAX_FORECAST_DAYS_AHEAD),
    )
    window_end = datetime.combine(end_date, time(23), tzinfo=timezone.utc)
    # never promise forecast hours we do not have
    heat_hours = max(0, min(HEAT_HOURS, int((window_end - departure).total_seconds() // 3600)))

    # 1. checkpoints + heatmap corridor samples per route
    prepared, cells, spacings, halves = [], {}, [], []
    for r in raw:
        cum = geo.cumulative_miles(r["points"])
        scale = r["distance_mi"] / cum[-1] if cum[-1] > 0 else 1.0
        cum = [c * scale for c in cum]
        miles = sample_miles(r["distance_mi"], interval_miles)
        coords = [geo.point_at(r["points"], cum, m) for m in miles]
        prepared.append({"miles": miles, "coords": coords, "cum": cum})

        samples, spacing, half = heat_samples(r["points"], cum, r["distance_mi"])
        spacings.append(spacing)
        halves.append(half)
        for m, lat, lon in samples:
            eta = departure + timedelta(hours=r["duration_h"] * (m / r["distance_mi"] if r["distance_mi"] else 0))
            cell = (round(lat / HEAT_CELL_DEG), round(lon / HEAT_CELL_DEG))
            cells.setdefault(cell, {"lat": lat, "lon": lon, "etas": []})["etas"].append(eta)

    # 2. one batched weather fetch for every distinct checkpoint and heat sample
    all_points = [c for p in prepared for c in p["coords"]] + [(c["lat"], c["lon"]) for c in cells.values()]
    series = weather.fetch_series(all_points, start_date, end_date)
    storm = (DemoStorm.for_route(raw[0]["points"], prepared[0]["cum"], raw[0]["distance_mi"],
                                 departure, raw[0]["duration_h"]) if demo_storm else None)

    def conditions(lat, lon, t):
        wind, rain, snow = series[weather.key(lat, lon)].at(t)
        if storm:  # synthetic storm layered on the real forecast
            sw, sr, ss = storm.at(lat, lon, t)
            wind, rain, snow = max(wind, sw), max(rain, sr), max(snow, ss)
        return wind, rain, snow

    # 3. routes
    routes = []
    for idx, (r, p) in enumerate(zip(raw, prepared)):
        miles, coords = p["miles"], p["coords"]
        segs = recommend.segment_lengths(miles)
        checkpoints, scores = [], []
        for i, (m, (lat, lon)) in enumerate(zip(miles, coords)):
            eta = departure + timedelta(hours=r["duration_h"] * (m / r["distance_mi"] if r["distance_mi"] else 0))
            wind, rain, snow = conditions(lat, lon, eta)
            beyond = not series[weather.key(lat, lon)].covers(eta)
            risk = assess(wind, rain, snow, load_lb)
            scores.append(risk.score)
            checkpoints.append({
                "index": i,
                "mile": round(m, 1),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "eta": eta.isoformat(),
                "beyond_forecast": beyond,
                "segment_miles": round(segs[i], 1),
                "weather": {"wind_mph": round(wind, 1), "rain_in_hr": round(rain, 2), "snow_in_hr": round(snow, 2)},
                "risk": {"level": risk.level, "score": risk.score,
                         "drivers": list(risk.drivers), "load_adjusted": risk.load_adjusted},
            })
        # where the truck is at +0h, +1h, ... (links the heatmap slider to the ETA model)
        truck = []
        for h in range(heat_hours + 1):
            frac = min(h / r["duration_h"], 1.0) if r["duration_h"] else 1.0
            lat, lon = geo.point_at(r["points"], p["cum"], frac * r["distance_mi"])
            truck.append([round(lat, 5), round(lon, 5)])
        routes.append({
            "id": chr(97 + idx),
            "name": f"Route {chr(65 + idx)}",
            "via": r["via"],
            "distance_mi": round(r["distance_mi"], 1),
            "duration_h": round(r["duration_h"], 3),
            "eta": (departure + timedelta(hours=r["duration_h"])).isoformat(),
            "stats": recommend.route_stats(scores, segs),
            "beyond_forecast": any(c["beyond_forecast"] for c in checkpoints),
            "checkpoints": checkpoints,
            "truck_by_hour": truck,
            "geometry": [[round(la, 5), round(lo, 5)] for la, lo in geo.simplify(r["points"])],
        })

    # 4. heatmap points: forecast per clock hour after departure, and risk at the truck's ETA
    heat_points = []
    for c in cells.values():
        heat_points.append({
            "lat": round(c["lat"], 4),
            "lon": round(c["lon"], 4),
            "risk_by_hour": [assess(*conditions(c["lat"], c["lon"], departure + timedelta(hours=h)), load_lb).score
                             for h in range(heat_hours + 1)],
            "eta_risk": max(assess(*conditions(c["lat"], c["lon"], e), load_lb).score for e in c["etas"]),
        })

    ordered = recommend.rank(routes, interval_miles)
    best = ordered[0]
    reason = recommend.explain(ordered, interval_miles)
    blocked = best["stats"]["miles_by_level"]["no_travel"] > 0
    if blocked:
        reason = ("Every route has No Travel conditions at the chosen time. " + reason +
                  " Consider delaying departure.")
    warnings = []
    if heat_hours < HEAT_HOURS:
        warnings.append(f"Forecast data ends {heat_hours} h after departure (the weather provider's ~16-day limit), "
                        f"so the heatmap slider stops at +{heat_hours} h.")
    late = [r["name"] for r in routes if r["beyond_forecast"]]
    if late:
        warnings.append(f"{', '.join(late)} reach checkpoints after the end of the available forecast; those "
                        "checkpoints (marked ⚠) use the last available forecast hour, so their risk is unreliable.")
    if demo_storm:
        warnings.append("SIMULATED STORM: a synthetic storm was added on top of the real forecast for demonstration. "
                        "Do not use these results for real routing decisions.")
    return {
        "params": {
            "origin": origin, "destination": destination,
            "departure": departure.isoformat(), "load_lb": load_lb, "interval_miles": interval_miles,
            "demo_storm": demo_storm,
        },
        "warnings": warnings,
        "heat_hours": heat_hours,
        "heat": {
            "points": heat_points,
            "radius_miles": round(0.75 * max(max(spacings), max(halves)), 1),
            "corridor_half_width_miles": round(max(halves), 1),
        },
        "levels": list(LEVELS),
        "recommended_route_id": best["id"],
        "recommendation_reason": reason,
        "all_routes_blocked": blocked,
        "routes": ordered,
    }
