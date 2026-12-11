import { useDeferredValue, useState } from "react";
import PlanForm from "./components/PlanForm.jsx";
import RouteList from "./components/RouteList.jsx";
import RouteDetails from "./components/RouteDetails.jsx";
import MapView from "./components/MapView.jsx";
import HeatControl from "./components/HeatControl.jsx";
import { planTrip } from "./api.js";

export default function App() {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [showHeat, setShowHeat] = useState(true);
  const [hour, setHour] = useState(0);
  const [heatMode, setHeatMode] = useState("forecast");
  const deferredHour = useDeferredValue(hour); // keeps the slider responsive while the heat layer redraws

  async function handlePlan(payload) {
    setLoading(true);
    try {
      const r = await planTrip(payload);
      setResult(r);
      setSelectedId(r.recommended_route_id);
      setHour(0);
    } finally {
      setLoading(false);
    }
  }

  const selected = result?.routes.find((r) => r.id === selectedId);

  return (
    <div className="app">
      <aside className="sidebar">
        <h1>🚛 Weather-Aware Routing</h1>
        <PlanForm loading={loading} onSubmit={handlePlan} />
        {result && (
          <>
            {result.warnings.length > 0 && (
              <div className="card warn">
                {result.warnings.map((w) => <p key={w}>⚠ {w}</p>)}
              </div>
            )}
            <RouteList result={result} selectedId={selectedId} onSelect={setSelectedId} />
            {selected && <RouteDetails route={selected} />}
          </>
        )}
      </aside>
      <main className="map-wrap">
        <MapView result={result} selectedId={selectedId} onSelect={setSelectedId} showHeat={showHeat} heatMode={heatMode} hour={deferredHour} />
        {result && (
          <HeatControl show={showHeat} onShow={setShowHeat} mode={heatMode} onMode={setHeatMode} hour={hour} onHour={setHour}
                       maxHour={result.heat_hours} departure={result.params.departure} />
        )}
        {result?.params.demo_storm && <div className="sim-badge">SIMULATED STORM · demo data</div>}
        {loading && <div className="overlay">Fetching routes and weather…</div>}
      </main>
    </div>
  );
}
