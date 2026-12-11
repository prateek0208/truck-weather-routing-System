"""Hourly weather from Open-Meteo (no API key), batched across many locations."""
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamError

CHUNK = 40
HOURLY = "wind_speed_10m,rain,showers,snowfall"


@dataclass
class Series:
    start: datetime
    wind: list   # mph
    rain: list   # in/hr (rain + showers)
    snow: list   # in/hr

    def covers(self, t):
        """True when `t` falls inside the fetched forecast window (otherwise at() clamps)."""
        i = int(math.floor((t - self.start).total_seconds() / 3600 + 0.5))
        return 0 <= i < len(self.wind)

    def at(self, t):
        """Conditions for the hour nearest to `t` (clamped to the fetched window)."""
        i = int(math.floor((t - self.start).total_seconds() / 3600 + 0.5))
        i = max(0, min(i, len(self.wind) - 1))
        return self.wind[i], self.rain[i], self.snow[i]


def key(lat, lon):
    return (round(lat, 2), round(lon, 2))


def _parse(entry):
    h = entry["hourly"]
    start = datetime.strptime(h["time"][0], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    z = lambda v: float(v or 0.0)
    return Series(
        start=start,
        wind=[z(v) for v in h["wind_speed_10m"]],
        rain=[z(a) + z(b) for a, b in zip(h["rain"], h["showers"])],
        snow=[z(v) for v in h["snowfall"]],
    )


def _request(chunk, start_date, end_date):
    params = {
        "latitude": ",".join(f"{la:.2f}" for la, _ in chunk),
        "longitude": ",".join(f"{lo:.2f}" for _, lo in chunk),
        "hourly": HOURLY,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }
    for attempt in range(3):
        try:
            resp = requests.get(settings.OPEN_METEO_URL, params=params, timeout=40)
        except requests.RequestException as exc:
            raise UpstreamError(f"Weather service unavailable: {exc}") from exc
        if resp.status_code == 429:
            time.sleep(1.5 * (attempt + 1))
            continue
        if resp.status_code != 200:
            raise UpstreamError(f"Weather service error ({resp.status_code}): {resp.text[:200]}")
        data = resp.json()
        return data if isinstance(data, list) else [data]
    raise UpstreamError("Weather service is rate limiting requests; please retry shortly.")


def fetch_series(points, start_date, end_date):
    """{(lat2, lon2): Series} for every distinct (rounded) point."""
    unique = list(dict.fromkeys(key(la, lo) for la, lo in points))
    out, missing = {}, []
    for k in unique:
        hit = cache.get(f"wx:{k}:{start_date}:{end_date}")
        if hit is not None:
            out[k] = hit
        else:
            missing.append(k)
    chunks = [missing[i:i + CHUNK] for i in range(0, len(missing), CHUNK)]
    if chunks:
        with ThreadPoolExecutor(max_workers=6) as pool:
            responses = list(pool.map(lambda c: _request(c, start_date, end_date), chunks))
        for chunk, entries in zip(chunks, responses):
            for k, entry in zip(chunk, entries):
                series = _parse(entry)
                out[k] = series
                cache.set(f"wx:{k}:{start_date}:{end_date}", series, 600)
    return out
