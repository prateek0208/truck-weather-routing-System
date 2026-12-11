import { useState } from "react";
import PlaceInput from "./PlaceInput.jsx";
import { geocode } from "../api.js";
import { defaultDeparture } from "../utils.js";

async function resolve(v, name) {
  if (v.place) return v.place;
  const hits = await geocode(v.text);
  if (!hits.length) throw new Error(`Could not find the ${name}: "${v.text}"`);
  return hits[0];
}

export default function PlanForm({ loading, onSubmit }) {
  const [origin, setOrigin] = useState({ text: "", place: null });
  const [destination, setDestination] = useState({ text: "", place: null });
  const [departure, setDeparture] = useState(defaultDeparture());
  const [load, setLoad] = useState(35000);
  const [interval, setInterval_] = useState(25);
  const [demo, setDemo] = useState(false);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      const [o, d] = await Promise.all([resolve(origin, "origin"), resolve(destination, "destination")]);
      await onSubmit({
        origin: o,
        destination: d,
        departure: new Date(departure).toISOString(),
        load_lb: Number(load),
        interval_miles: Number(interval),
        demo_storm: demo,
      });
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <form onSubmit={submit} className="card form">
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="row">
        <label className="field">
          <span>Departure</span>
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
        </label>
        <label className="field">
          <span>Load (lb)</span>
          <input type="number" min="0" max="150000" step="500" value={load}
                 onChange={(e) => setLoad(e.target.value)} required />
        </label>
      </div>
      <label className="field">
        <span>Weather checkpoint spacing</span>
        <select value={interval} onChange={(e) => setInterval_(e.target.value)}>
          <option value="10">Every 10 miles</option>
          <option value="25">Every 25 miles</option>
          <option value="50">Every 50 miles</option>
        </select>
      </label>
      <label className="check">
        <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} />
        Add a simulated storm (demo: shows Moderate → No Travel levels and the load rules)
      </label>
      <button className="primary" disabled={loading}>{loading ? "Analyzing routes…" : "Find safest route"}</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}
