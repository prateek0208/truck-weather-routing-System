import RiskBar from "./RiskBar.jsx";
import { ROUTE_COLORS, fmtDuration, fmtMiles, fmtTime, levelByKey } from "../utils.js";

export default function RouteList({ result, selectedId, onSelect }) {
  return (
    <div className="routes">
      <div className={`card banner ${result.all_routes_blocked ? "blocked" : ""}`}>
        <strong>{result.all_routes_blocked ? "⚠ No safe route at this time" : "★ Recommended"}</strong>
        <p>{result.recommendation_reason}</p>
      </div>
      {result.routes.map((r) => {
        const m = r.stats.miles_by_level;
        return (
          <button key={r.id} className={`card route ${r.id === selectedId ? "selected" : ""}`}
                  onClick={() => onSelect(r.id)}>
            <div className="route-head">
              <span className="dot" style={{ background: ROUTE_COLORS[r.id] }} />
              <strong>{r.name}</strong>
              {r.recommended && <span className="badge">Recommended</span>}
              {m.no_travel > 0 && <span className="badge danger">No Travel zone</span>}
              <span className="rank">#{r.rank}</span>
            </div>
            <div className="muted">{r.via ? `via ${r.via}` : "—"}</div>
            <div className="stats">
              <span>{fmtMiles(r.distance_mi)}</span>
              <span>{fmtDuration(r.duration_h)}</span>
              <span>ETA {fmtTime(r.eta)}</span>
              {r.extra_minutes > 0 && <span className="muted">+{fmtDuration(r.extra_minutes / 60)} vs fastest</span>}
            </div>
            <RiskBar milesByLevel={m} />
            <div className="muted small">
              Worst: <b style={{ color: levelByKey[r.stats.max_level].color }}>{levelByKey[r.stats.max_level].label}</b>
              {" · "}Severe {Math.round(m.severe + m.no_travel)} mi · High {Math.round(m.high)} mi · Avg risk {r.stats.avg_risk.toFixed(2)}/4
            </div>
          </button>
        );
      })}
    </div>
  );
}
