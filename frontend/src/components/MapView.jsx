import { useEffect, useMemo } from "react";
import L from "leaflet";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import HeatLayer from "./HeatLayer.jsx";
import { LEVELS, ROUTE_COLORS, fmtDuration, fmtMiles, fmtTime, levelByKey, normalizeHeat } from "../utils.js";

function FitBounds({ result }) {
  const map = useMap();
  useEffect(() => {
    if (!result) return;
    const all = result.routes.flatMap((r) => r.geometry);
    if (all.length) map.fitBounds(L.latLngBounds(all), { padding: [40, 40] });
  }, [map, result]);
  return null;
}

const endpointIcon = (txt, color) =>
  L.divIcon({ className: "endpoint", html: `<span style="background:${color}">${txt}</span>`, iconSize: [26, 26], iconAnchor: [13, 13] });

const truckIcon = L.divIcon({ className: "truck", html: "<span>🚛</span>", iconSize: [30, 30], iconAnchor: [15, 15] });

export default function MapView({ result, selectedId, onSelect, showHeat, heatMode, hour }) {
  // Heat samples cover the whole corridor (centre line + both sides), independent of checkpoint spacing.
  const heatPoints = useMemo(() => {
    if (!result) return [];
    const raw = result.heat.points.map((p) => {
      const score = heatMode === "eta" ? p.eta_risk : p.risk_by_hour[Math.min(hour, p.risk_by_hour.length - 1)];
      return [p.lat, p.lon, LEVELS[score].heat];
    });
    return normalizeHeat(raw, result.heat.radius_miles * 1609.34);  // colour = risk level, not sample density
  }, [result, hour, heatMode]);

  const selected = result?.routes.find((r) => r.id === selectedId);
  // Where the truck is at +hour, and the (ETA-based) risk of the nearest checkpoint in time.
  const truck = useMemo(() => {
    if (!selected || !result) return null;
    const t = new Date(result.params.departure).getTime() + hour * 3600_000;
    const cp = selected.checkpoints.reduce((best, c) =>
      Math.abs(new Date(c.eta) - t) < Math.abs(new Date(best.eta) - t) ? c : best);
    return {
      pos: selected.truck_by_hour[Math.min(hour, selected.truck_by_hour.length - 1)],
      arrived: t >= new Date(selected.eta).getTime(),
      cp,
    };
  }, [selected, result, hour]);

  // draw the selected route last so it sits on top
  const ordered = result ? [...result.routes].sort((a, b) => (a.id === selectedId) - (b.id === selectedId)) : [];
  const first = result?.routes[0];

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} preferCanvas className="map">
      <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <FitBounds result={result} />
      {result && showHeat && (
        <HeatLayer points={heatPoints} radiusMeters={result.heat.radius_miles * 1609.34} />
      )}
      {ordered.map((r) => {
        const sel = r.id === selectedId;
        return (
          <Polyline key={r.id} positions={r.geometry}
                    pathOptions={{ color: ROUTE_COLORS[r.id], weight: sel ? 6 : 4, opacity: sel ? 0.9 : 0.5 }}
                    eventHandlers={{ click: () => onSelect(r.id) }}>
            <Tooltip sticky>
              <b>{r.name}</b>{r.recommended ? " ★" : ""} · {fmtMiles(r.distance_mi)} · {fmtDuration(r.duration_h)}
              <br />Severe {Math.round(r.stats.miles_by_level.severe + r.stats.miles_by_level.no_travel)} mi · High {Math.round(r.stats.miles_by_level.high)} mi
            </Tooltip>
          </Polyline>
        );
      })}
      {ordered.map((r) =>
        r.checkpoints.map((c) => {
          const lv = levelByKey[c.risk.level];
          const sel = r.id === selectedId;
          return (
            <CircleMarker key={`${r.id}-${c.index}`} center={[c.lat, c.lon]} radius={sel ? 6 : 3.5}
                          pathOptions={{ color: "#fff", weight: sel ? 1.5 : 1, fillColor: lv.color, fillOpacity: 0.95 }}
                          eventHandlers={{ click: () => onSelect(r.id) }}>
              <Popup>
                <b>{r.name} · mile {Math.round(c.mile)}</b><br />
                ETA {fmtTime(c.eta)}<br />
                {c.beyond_forecast && <><span>⚠ Beyond forecast range (last forecast hour used)</span><br /></>}
                Wind {c.weather.wind_mph} mph · Rain {c.weather.rain_in_hr} in/hr · Snow {c.weather.snow_in_hr} in/hr<br />
                <b style={{ color: lv.color }}>{lv.label}</b>
                {c.risk.drivers.map((d) => <div key={d}>• {d}</div>)}
              </Popup>
            </CircleMarker>
          );
        })
      )}
      {truck && showHeat && heatMode === "forecast" && (
        <Marker position={truck.pos} icon={truckIcon} zIndexOffset={1000}>
          <Tooltip permanent direction="top" offset={[0, -14]}>
            {truck.arrived ? "Arrived" : `+${hour}h · ${levelByKey[truck.cp.risk.level].label}`}
          </Tooltip>
        </Marker>
      )}
      {first && (
        <>
          <Marker position={first.geometry[0]} icon={endpointIcon("A", "#111827")}><Tooltip>{result.params.origin.label || "Origin"}</Tooltip></Marker>
          <Marker position={first.geometry[first.geometry.length - 1]} icon={endpointIcon("B", "#111827")}><Tooltip>{result.params.destination.label || "Destination"}</Tooltip></Marker>
        </>
      )}
    </MapContainer>
  );
}
