"""Small geometry helpers (points are (lat, lon) tuples)."""
import math
from bisect import bisect_right

EARTH_RADIUS_MI = 3958.7613


def haversine_mi(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def cumulative_miles(points):
    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + haversine_mi(points[i - 1], points[i]))
    return cum


def point_at(points, cum, mile):
    """Interpolate the point `mile` miles along the polyline."""
    if mile <= 0:
        return points[0]
    if mile >= cum[-1]:
        return points[-1]
    i = bisect_right(cum, mile)
    seg = cum[i] - cum[i - 1]
    t = (mile - cum[i - 1]) / seg if seg > 0 else 0.0
    (la1, lo1), (la2, lo2) = points[i - 1], points[i]
    return (la1 + (la2 - la1) * t, lo1 + (lo2 - lo1) * t)


def simplify(points, tol=0.0004):
    """Iterative Ramer-Douglas-Peucker (tol in degrees, ~40 m) to shrink payloads."""
    n = len(points)
    if n < 3:
        return list(points)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        s, e = stack.pop()
        if e <= s + 1:
            continue
        (x1, y1), (x2, y2) = points[s], points[e]
        dx, dy = x2 - x1, y2 - y1
        denom = math.hypot(dx, dy)
        dmax, idx = 0.0, -1
        for i in range(s + 1, e):
            x0, y0 = points[i]
            d = math.hypot(x0 - x1, y0 - y1) if denom == 0 else abs(dy * (x0 - x1) - dx * (y0 - y1)) / denom
            if d > dmax:
                dmax, idx = d, i
        if dmax > tol:
            keep[idx] = True
            stack.append((s, idx))
            stack.append((idx, e))
    return [p for p, k in zip(points, keep) if k]


def offset_midpoint(points, cum, miles, side):
    """A point perpendicular to the origin->destination line at the route's midpoint."""
    mid = point_at(points, cum, cum[-1] / 2)
    (la1, lo1), (la2, lo2) = points[0], points[-1]
    cos_lat = max(math.cos(math.radians(mid[0])), 0.01)
    east, north = (lo2 - lo1) * cos_lat, (la2 - la1)
    norm = math.hypot(east, north) or 1.0
    pe, pn = -north / norm * side, east / norm * side  # perpendicular unit vector
    return (mid[0] + pn * miles / 69.0, mid[1] + pe * miles / (69.0 * cos_lat))


def offset_point(points, cum, mile, offset_mi):
    """Point `offset_mi` miles to the LEFT of the route at `mile` (negative = right)."""
    d = max(min(cum[-1] * 0.01, 2.0), 0.05)
    p0 = point_at(points, cum, max(mile - d, 0.0))
    p1 = point_at(points, cum, min(mile + d, cum[-1]))
    base = point_at(points, cum, mile)
    cos_lat = max(math.cos(math.radians(base[0])), 0.01)
    east, north = (p1[1] - p0[1]) * cos_lat, p1[0] - p0[0]
    norm = math.hypot(east, north) or 1.0
    pe, pn = -north / norm, east / norm
    lat = max(-89.9, min(89.9, base[0] + pn * offset_mi / 69.0))
    return (lat, base[1] + pe * offset_mi / (69.0 * cos_lat))
