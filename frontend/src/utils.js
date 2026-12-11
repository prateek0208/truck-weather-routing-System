export const LEVELS = [
  { key: "low", label: "Low", color: "#22c55e", heat: 0.12 },
  { key: "moderate", label: "Moderate", color: "#eab308", heat: 0.3 },
  { key: "high", label: "High", color: "#f97316", heat: 0.5 },
  { key: "severe", label: "Severe", color: "#dc2626", heat: 0.75 },
  { key: "no_travel", label: "No Travel", color: "#7f1d1d", heat: 1.0 },
];
export const levelByKey = Object.fromEntries(LEVELS.map((l) => [l.key, l]));

export const ROUTE_COLORS = { a: "#2563eb", b: "#9333ea", c: "#0d9488" };

export function fmtDuration(hours) {
  const mins = Math.round(hours * 60);
  return `${Math.floor(mins / 60)}h ${String(mins % 60).padStart(2, "0")}m`;
}

export function fmtTime(iso, withDate = true) {
  return new Date(iso).toLocaleString([], {
    ...(withDate ? { month: "short", day: "numeric" } : {}),
    hour: "numeric",
    minute: "2-digit",
  });
}

export const fmtMiles = (m) => `${Math.round(m).toLocaleString()} mi`;

export function defaultDeparture() {
  const d = new Date(Date.now() + 3600_000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}

/**
 * leaflet.heat composites every point's circle on top of the others, so many overlapping low-risk
 * samples add up to a saturated red glow. Colour must show the risk level, not how many samples
 * overlap. Each sample's opacity is therefore chosen so that n overlapping samples of the same
 * level composite to that level's heat value: a = 1 - (1 - w)^(1/n).
 */
export function normalizeHeat(points, radiusMeters) {
  const reach = radiusMeters * 0.85;                // circles fade at the edge, so effective overlap is a bit under the full radius
  const kLat = 111320, cos = Math.cos((points[0]?.[0] ?? 0) * Math.PI / 180);
  const xy = points.map(([la, lo]) => [la * kLat, lo * kLat * cos]);
  return points.map(([la, lo, w], i) => {
    let n = 0;
    for (let j = 0; j < xy.length; j++) {
      if (Math.hypot(xy[i][0] - xy[j][0], xy[i][1] - xy[j][1]) <= reach) n++;
    }
    const target = Math.min(w, 0.995);
    return [la, lo, 1 - Math.pow(1 - target, 1 / Math.max(n, 1))];
  });
}
