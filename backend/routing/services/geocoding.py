import requests
from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamError


def search(query):
    q = (query or "").strip()
    if len(q) < 3:
        return []
    key = f"geo:{q.lower()}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        resp = requests.get(
            settings.PHOTON_URL,
            params={"q": q, "limit": 6, "lang": "en"},
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=10,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError) as exc:
        raise UpstreamError(f"Geocoding service unavailable: {exc}") from exc

    results = []
    for f in features:
        p, (lon, lat) = f.get("properties", {}), f["geometry"]["coordinates"]
        parts = []
        for part in (p.get("name"), p.get("city") or p.get("county"), p.get("state"), p.get("country")):
            if part and (not parts or parts[-1] != part):
                parts.append(part)
        results.append({"label": ", ".join(parts), "lat": lat, "lon": lon})
    cache.set(key, results, 3600)
    return results
