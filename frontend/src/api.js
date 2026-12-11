// Empty base = same origin (Vite proxies /api in dev). Set VITE_API_URL in production.
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

async function request(path, options) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, options);
  } catch {
    throw new Error("Cannot reach the server. Is the backend running?");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

export const geocode = (q) =>
  request(`/api/geocode/?q=${encodeURIComponent(q)}`).then((d) => d.results);

export const planTrip = (payload) =>
  request("/api/plan/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
