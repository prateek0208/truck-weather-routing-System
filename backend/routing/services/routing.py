"""Route generation via OSRM (swap OSRM_BASE_URL for your own server / truck-aware router)."""
import requests
from django.conf import settings

from .. import geo
from .errors import UpstreamError

MAX_ROUTES = 3
M_PER_MI = 1609.344


def _osrm(coords, alternatives):
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}"
    params = {"overview": "full", "geometries": "geojson", "steps": "true", "alternatives": alternatives}
    try:
        resp = requests.get(url, params=params, timeout=40, headers={"User-Agent": settings.HTTP_USER_AGENT})
        if resp.status_code == 400 and alternatives not in ("true", "false"):
            params["alternatives"] = "true"  # older OSRM builds reject a numeric value
            resp = requests.get(url, params=params, timeout=40, headers={"User-Agent": settings.HTTP_USER_AGENT})
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise UpstreamError(f"Routing service unavailable: {exc}") from exc
    if data.get("code") == "NoRoute":
        raise UpstreamError("No drivable route found between those locations.")
    if data.get("code") != "Ok":
        raise UpstreamError(f"Routing service error: {data.get('message') or data.get('code')}")
    return [_parse(r) for r in data["routes"]]


def _parse(route):
    points = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
    tally = {}
    for leg in route["legs"]:
        for step in leg.get("steps", []):
            name = (step.get("ref") or step.get("name") or "").split(";")[0].strip()
            if name:
                tally[name] = tally.get(name, 0.0) + step.get("distance", 0.0)
    top = [n for n, _ in sorted(tally.items(), key=lambda kv: -kv[1])[:2]]
    return {
        "points": points,
        "distance_mi": route["distance"] / M_PER_MI,
        "duration_s": route["duration"],
        "via": ", ".join(top),
    }


def _similar(a, b, tol_mi=2.0, share=0.95):
    """True when `a` runs (almost entirely) along `b`."""
    step_a = max(len(a["points"]) // 40, 1)
    step_b = max(len(b["points"]) // 400, 1)
    sample_a, sample_b = a["points"][::step_a], b["points"][::step_b]
    close = sum(1 for p in sample_a if min(geo.haversine_mi(p, q) for q in sample_b) <= tol_mi)
    return close / len(sample_a) >= share


def _add_if_new(selected, cand):
    if not any(_similar(cand, s) and _similar(s, cand) for s in selected):
        selected.append(cand)


def fetch_routes(origin, destination):
    """Up to 3 distinct routes, fastest first. Each: points, distance_mi, duration_s, via."""
    o, d = (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])
    candidates = sorted(_osrm([o, d], "3"), key=lambda r: r["duration_s"])
    selected = []
    for c in candidates:
        _add_if_new(selected, c)

    # OSRM often returns <3 alternatives. Force diversity with perpendicular via-points.
    if len(selected) < MAX_ROUTES:
        base = selected[0]
        cum = geo.cumulative_miles(base["points"])
        offset = min(max(cum[-1] * 0.15, 5.0), 80.0)
        for side in (1, -1):
            if len(selected) >= MAX_ROUTES:
                break
            via = geo.offset_midpoint(base["points"], cum, offset, side)
            try:
                alts = _osrm([o, via, d], "false")
            except UpstreamError:
                continue
            for cand in alts:
                if cand["duration_s"] <= base["duration_s"] * 1.6:
                    _add_if_new(selected, cand)

    selected.sort(key=lambda r: r["duration_s"])
    return selected[:MAX_ROUTES]
