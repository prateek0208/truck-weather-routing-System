"""Optional, clearly-labelled synthetic storm for demos/walkthroughs.

It is layered on top of the real forecast (per-variable maximum) so every risk level
-- Moderate, High, Severe, No Travel -- and the load rules can be shown even on a calm day.
The storm is centred on the midpoint of the fastest route and peaks when the truck gets there,
so the fastest route is hit hardest and detours are hit less.
"""
import math
from datetime import timedelta

from . import geo


class DemoStorm:
    HALF_WIDTH_H = 10.0

    def __init__(self, center, radius_mi, peak_time):
        self.center, self.radius_mi, self.peak_time = center, radius_mi, peak_time

    @classmethod
    def for_route(cls, points, cum, distance_mi, departure, duration_h):
        radius = min(max(0.12 * distance_mi, 40.0), 120.0)
        return cls(geo.point_at(points, cum, distance_mi / 2), radius, departure + timedelta(hours=duration_h / 2))

    def intensity(self, lat, lon, t):
        space = math.exp(-((geo.haversine_mi((lat, lon), self.center) / self.radius_mi) ** 2))
        hours = (t - self.peak_time).total_seconds() / 3600
        return space * math.exp(-((hours / self.HALF_WIDTH_H) ** 2))

    def at(self, lat, lon, t):
        """(wind mph, rain in/hr, snow in/hr). Core of the storm reaches No Travel."""
        i = self.intensity(lat, lon, t)
        return 62.0 * i, 0.6 * i, 3.4 * i ** 3
