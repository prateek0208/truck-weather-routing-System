import { LEVELS, fmtTime } from "../utils.js";

export default function HeatControl({ show, onShow, mode, onMode, hour, onHour, maxHour, departure }) {
  const t = new Date(new Date(departure).getTime() + hour * 3600_000).toISOString();
  const forecast = mode === "forecast";
  return (
    <div className="heat-control">
      <label className="toggle">
        <input type="checkbox" checked={show} onChange={(e) => onShow(e.target.checked)} /> Weather heatmap
      </label>
      {show && (
        <>
          <div className="modes">
            <label><input type="radio" name="hm" checked={forecast} onChange={() => onMode("forecast")} /> Forecast at a time</label>
            <label><input type="radio" name="hm" checked={!forecast} onChange={() => onMode("eta")} /> Weather at truck ETA</label>
          </div>
          <div className="slider-row">
            <input type="range" min="0" max={maxHour} step="1" value={hour} disabled={!forecast}
                   onChange={(e) => onHour(Number(e.target.value))} aria-label="Forecast hour" />
            <b>+{hour}h</b>
          </div>
          <div className="muted small">
            {forecast
              ? `Conditions across the corridor at ${fmtTime(t)} (0–${maxHour}h after departure${maxHour < 48 ? " – end of available forecast" : ""}). The 🚛 shows where the truck is then.`
              : "Conditions each part of the corridor will have when the truck actually gets there."}
          </div>
          <div className="legend">
            {LEVELS.map((l) => (
              <span key={l.key}><i style={{ background: l.color }} />{l.label}</span>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
