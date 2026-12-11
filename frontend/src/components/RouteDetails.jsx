import { fmtTime, levelByKey } from "../utils.js";

export default function RouteDetails({ route }) {
  return (
    <div className="card details">
      <h3>{route.name} checkpoints</h3>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => {
              const lv = levelByKey[c.risk.level];
              return (
                <tr key={c.index} title={c.risk.drivers.join("\n")}>
                  <td>{Math.round(c.mile)}</td>
                  <td>{fmtTime(c.eta)}{c.beyond_forecast && <span title="Beyond the forecast range: last available forecast hour used"> ⚠</span>}</td>
                  <td>{c.weather.wind_mph}</td>
                  <td>{c.weather.rain_in_hr}</td>
                  <td>{c.weather.snow_in_hr}</td>
                  <td><span className="pill" style={{ background: lv.color }}>{lv.label}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">Wind mph · rain/snow in/hr at the truck's estimated arrival time. Hover a row for risk drivers.</p>
    </div>
  );
}
