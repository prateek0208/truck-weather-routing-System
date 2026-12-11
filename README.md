Weather-Aware Truck Routing

React + Django app that generates 3 route options, samples weather at the truck's estimated arrival time at every 10 / 25 / 50 miles, classifies risk with the load rules, recommends the best route, and shows everything on a map with a 0–48 h weather heatmap.

Screenshots

How to read them: the left panel has the trip form, the recommendation and one card per route. The map shows the 3 routes, a dot for every weather checkpoint and a heatmap. Dot and bar colours mean: 🟢 Low · 🟡 Moderate · 🟠 High · 🔴 Severe · 🟤 No Travel.

1. Calm weather: real forecast, nothing to avoid

Calm weather, all routes Low risk

Trip: Delhi → Jaipur, 35,000 lb, checkpoints every 25 miles, no simulated storm.
What it shows: every checkpoint is Low, so all three routes have the same weather risk and the app simply recommends the fastest one (Route A, 4 h 17 m). The heatmap stays pale green because its colour shows the risk level, not how many samples overlap.

2. Simulated storm: the app avoids the dangerous route

Simulated storm and recommendation

Trip: Delhi → Mumbai, 20,000 lb, 25-mile checkpoints, simulated storm on (see the "SIMULATED STORM" badge).
What it shows: the fastest route (Route A) passes through 75 miles of No Travel weather and gets a red No Travel zone tag. The app recommends Route B instead, even though it is 1 h 07 m slower, and explains why in the green box. The dark red patch on the map is the storm. Checkpoints along Route B change colour as the weather gets worse.

3. Heavier load: the same storm is more dangerous

Heavy load, no safe route

Trip: same as above, but the load is 45,000 lb.
What it shows: heavier trucks are affected by lower wind speeds, so more checkpoints become High, Severe or No Travel. Now every route has No Travel miles, so the app says "No safe route at this time". It still names the least-bad route (Route B, 25 No Travel miles vs 125 on Route C) and advises delaying departure.

4. Forecast limit: the app is honest about missing data

Forecast limit warnings

Trip: Delhi → Kanyakumari, departing 25 Dec 16:00 (near the 14-day forecast limit), 50-mile checkpoints.
What it shows: weather forecasts only extend about 16 days, so the yellow warnings say the data ends 36 hours after departure. The heatmap slider therefore stops at +36 h instead of 48 h, and the checkpoints that fall after the forecast are marked ⚠ because their risk is unreliable.

Architecture
React (Vite, react-leaflet, leaflet.heat)  ──/api──>  Django (stateless JSON API)
                                                        ├─ Photon      geocoding   (no key)
                                                        ├─ OSRM        3 routes    (no key)
                                                        └─ Open-Meteo  hourly wx   (no key)
Backend file	Responsibility
routing/risk.py	Threshold bands + load rules (pure functions, unit-tested)
routing/recommend.py	Miles-by-risk-level, average risk, ranking, explanation text
routing/planner.py	Orchestration: routes → checkpoints → ETA → weather → risk → rank
routing/services/routing.py	OSRM client, route de-duplication, via-point fallback to reach 3 routes
routing/services/weather.py	Batched, cached, parallel Open-Meteo client
routing/geo.py	Haversine, point-along-line, polyline simplification
routing/views.py	/api/geocode/, /api/plan/, /api/health/ + validation
How it works
Routes – OSRM alternatives=3; near-duplicates are dropped. If fewer than 3 distinct routes come back, perpendicular via-points are used to force alternatives. Durations are multiplied by TRUCK_TIME_FACTOR (default 1.15) because the car profile is optimistic for loaded trucks.
Checkpoints – at mile 0, every N miles, and the destination. ETA = departure + route duration × (mile / total miles).
Weather – all checkpoints (all routes) go in one batched Open-Meteo call (wind mph, rain+showers in/hr, snowfall in/hr); the value for the hour nearest each checkpoint's ETA is used.
Risk – worst of wind / rain / snow band, then load rules: ≥55 mph → No Travel; 45–54 mph & >30,000 lb → No Travel; 35–44 mph & >40,000 lb → at least Severe.
Ranking – exactly the spec's order: fewest Severe miles → fewest High miles → lowest average risk (mile-weighted, Low=0 … No Travel=4) → shortest time. Each checkpoint "owns" the road halfway to its neighbours, which gives miles per level. Interpretation notes:
No Travel is a feasibility rule, not an extra preference. A route with any No Travel checkpoint ranks behind every route without one, and No Travel miles count as Severe-or-worse in criterion 1. Only if every route is blocked does the app fall back to preferring fewer No Travel miles, and it warns the driver to delay departure.
No rounding. Miles are compared exactly, except that a difference smaller than a quarter of the checkpoint spacing is treated as equal (it is smaller than any real checkpoint's share of road), so one extra Severe or High checkpoint always counts. Avg-risk tolerance: 0.10.
Risk vs. time. Severe-or-worse miles always override travel time. The High-miles / average-risk preferences win only if the safer route's extra drive time is within max(30 min, 12 % of the faster route's time); otherwise the faster route is recommended and the reason says why.
Constants live at the top of routing/recommend.py; route cards show the time cost vs. the fastest route.
Heatmap (corridor) – the heatmap has its own sample grid, independent of the checkpoint spacing: ~every 12 mi along each route (max 40 per route) on the centre line and 15 mi to each side, merged on a ~3.5 mi grid where routes overlap. All samples are fetched in the same batched weather call as the checkpoints, so weather off the route is real data, not a blur of the checkpoints. Two modes, both explained in the UI:
Forecast at a time (the 0–48 h slider): conditions across the corridor at departure + h hours. A 🚛 marker shows where the truck is on the selected route at that hour and the risk it meets there (ETA model), tying the slider to the route logic.
Weather at truck ETA: each corridor sample is evaluated at the time the truck actually reaches that part of the route, i.e. the weather the trip will really encounter (the same time basis as the checkpoint risks). Heat colour reflects the risk level, not sample density: normalizeHeat() (frontend/src/utils.js) sets each sample's opacity so overlapping samples of one level composite back to that level. The API returns risk_by_hour[0..heat_hours] and eta_risk per sample, so the slider is purely client-side (no requests while dragging). heat_hours is capped to the forecast data actually available (it is < 48 only for departures near the 16-day forecast limit). Rendering: canvas renderer, glow radius kept in real-world metres (heat.radius_miles), and useDeferredValue + setLatLngs for smooth redraws.
Forecast limit (never silent)

Open-Meteo serves ~16 days. The API reports what it cannot cover instead of reusing the last hour silently: heat_hours shrinks (the slider stops there and says so), checkpoints whose ETA falls after the forecast carry beyond_forecast: true (shown with ⚠ in the table/popup), and warnings[] explains both in a banner.

Simulated storm (demo option)

Real weather is often calm, which would only ever show "Low". The form has an opt-in Add a simulated storm checkbox (demo_storm: true; disable on a server with ALLOW_DEMO_STORM=0). routing/demo.py layers a synthetic storm on top of the real forecast (per-variable maximum), centred on the fastest route's midpoint and peaking when the truck arrives, so the fastest route is hit hardest and detours less. It produces the full range Moderate → High → Severe → No Travel, the 35–44 mph load rule (compare 20,000 vs 45,000 lb) and a recommendation that switches routes. The UI shows a SIMULATED STORM badge and a warning banner; results must not be used for real decisions.

Threshold boundary convention

Lower bound inclusive (wind 35.0 = High; rain 0.25 = High). Rain/snow No Travel is strictly greater (>1.00, >3.0), as written in the spec.

Run locally
bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py test          # 24 tests
python manage.py runserver     # http://localhost:8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                    # http://localhost:5173  (proxies /api to :8000)
API

POST /api/plan/

json
{ "origin": {"lat": 41.88, "lon": -87.63, "label": "Chicago"},
  "destination": {"lat": 32.78, "lon": -96.80, "label": "Dallas"},
  "departure": "2026-12-12T14:00:00Z", "load_lb": 42000, "interval_miles": 25 }

Returns routes[] (ranked; each with geometry, checkpoints[] incl. ETA / weather / risk, truck_by_hour, stats, via), heat (corridor samples), recommended_route_id and recommendation_reason. Departure must be within the forecast window (−24 h … +14 days). Optional "demo_storm": true adds a simulated storm (see below).

Configuration (env vars, backend)
Var	Default	Notes
DJANGO_SECRET_KEY	dev key	set in production
DJANGO_ALLOWED_HOSTS	localhost	comma-separated
CORS_ALLOWED_ORIGINS	localhost:5173	your frontend URL
OSRM_BASE_URL	public OSRM demo	use your own OSRM / a truck-aware router for production
TRUCK_TIME_FACTOR	1.15	duration multiplier
HTTP_USER_AGENT	placeholder	put your contact email (Photon/OSRM etiquette)

Frontend: VITE_API_URL = backend URL (empty in local dev).

Deploy

Backend → Render: New → Blueprint → select the repo (uses render.yaml). Set DJANGO_ALLOWED_HOSTS and CORS_ALLOWED_ORIGINS.
Frontend → Vercel/Netlify: root frontend, build npm run build, output dist, env VITE_API_URL=https://<your-render-host>. Then update CORS_ALLOWED_ORIGINS on Render with the Vercel URL and redeploy.

Known limitations
OSRM's public demo is for light use and has no truck restrictions (height/weight/hazmat); swap OSRM_BASE_URL or the client for HERE / GraphHopper / ORS truck profiles in production.
ETA is distance-proportional (no per-segment speeds, no mandatory HOS breaks).
Wind uses sustained 10 m wind speed (not gusts); Open-Meteo hourly data on a ~11 km grid; times shown in the browser's timezone.
Forecast range limits departure to about 2 weeks ahead.
Loom walkthrough outline (5–10 min)
Demo: enter Chicago → Dallas, load 42,000 lb, depart tomorrow, 25-mile checkpoints (1.5 min)
Recommendation + reason, compare the 3 routes' risk bars, click checkpoints (2 min)
Heatmap slider 0–48 h, how it relates to ETA-based risk (1.5 min)
Code tour: risk.py → recommend.py → planner.py → tests (3 min)
Trade-offs / what you'd do next (1 min)