# Road Safety AI v2 - project notes for Claude Code

B.Tech AI/ML team project (Bennett University, Greater Noida). Team: Mukund, Khushi, Ishika.
Black-spot (accident-prone road) prediction + driver alerts + traffic-authority planning. Flask backend, single-page
Leaflet/Chart.js frontend. Explain things to the user in simple Hinglish with everyday examples.

## Run
- Windows venv: `venv\Scripts\activate`, then `pip install -r requirements.txt`
- `python train_models.py` (~35 s) - generates synthetic data, trains + compares models, writes `models/` and `static/reports/`
- `python real_data.py` (optional) - downloads UK STATS19 2024 crashes, trains the real severity model
- `python app.py` - http://127.0.0.1:5000
- `python tests/test_smoke.py` - 19 end-to-end tests; run after every change

## Files
- `config.py` - all settings: features, physics constants, fix catalogue (INR costs), severity weights, pinned places
- `network.py` - synthetic 30-junction road graph over Greater Noida (Pari Chowk node 6, Bennett University node 23), curvature from geometry, Dijkstra
- `data_gen.py` - SYNTHETIC data with non-linear interactions (rain x curve, night x poor light...)
- `features.py` - shared feature engineering (22 features) + `CalibratedModel` wrapper (needed for unpickling)
- `train_models.py` - temporal split (train 2021-22 / validate 2023 / test 2024), 5 road-risk models, isotonic calibration, recall-targeted threshold, severity + behaviour + IsolationForest, charts
- `core.py` - risk engine: scoring, exact Shapley (12 groups, 4096 coalitions), physics alerts, alert fusion, routing, danger zones (HIGH stretches, merged), fix ranking, counterfactual cheapest-safe-plan search, knapsack budget optimiser, DBSCAN hotspots, analytics, real-road scoring
- `osm.py` - "Any place" mode: Nominatim search (retries without the city suffix; pinned places resolve offline) + OSRM routes, densified to ~20 m points, cut into 500 m stretches; Overpass road scan (`scan_pieces`, short timeouts, snapshot fallback; `save_snapshot(DEMO_BOXES)` refreshes the snapshot)
- `real_data.py` - UK STATS19 -> our feature schema; real severity model (class-balanced, macro-F1 0.315 vs 0.288 baseline), patterns, real hotspots (DBSCAN 150 m / 6 crashes -> 11 London clusters)
- `nlu.py` - "Ask Road AI" rule-based English + Roman Hinglish parser (no LLM): hour, weather, weekend, route, action
- `app.py` - Flask API (30 endpoints; new: `POST /api/whatif` playground, `GET /api/patrol` exact max-coverage, `GET /api/scan` Overpass road scan with `data/osm_snapshot.json` fallback, `POST /api/ask`; also `/api/forecast` 24 h Open-Meteo forecast -> per-hour bands, and `/api/counterfactual/<id>`); `static/index.html`, `static/app.js`, `static/style.css`; vendored libs in `static/vendor/`
- `DEMO_SCRIPT.md` - final-evaluation script (Ishika / Mukund / Khushi) + viva Q&A for the new features

## Driver alert rule (keep this - it answers "are the alerts hardcoded?")
- Voice speaks only at danger points = route stretches in the HIGH band for the current conditions (back-to-back ones merge into one zone), plus one driver-state warning when behaviour turns drowsy/aggressive (max once a minute).
- MEDIUM stretches are screen-only caution. Midday clear on Pari Chowk -> Bennett has 0 danger points; 23:00 heavy rain has 2 (tested).

## Current results (synthetic data, may shift slightly per scikit-learn version)
Winner road model: Hist Gradient Boosting. 2024 test ROC-AUC 0.912, PR-AUC 0.689 (LR baseline 0.675), recall 84%,
precision 43%, Brier 0.066. Behaviour model macro-F1 0.962. Severity: synthetic macro-F1 0.40; real UK STATS19 2024 (used when
`models/severity_real.joblib` exists) macro-F1 0.315, fatal recall 0.52. Its fatal % is a relative score, not a real share.

## Honest limitations - keep these true in any change
- Road-risk model is trained on synthetic data (STATS19 has crashes only, no traffic exposure; Indian iRAD data is not public).
- Any place mode measures curvature, junctions and road class; lighting, potholes, median and crash history are estimated.
- Driver-behaviour sensors (PERCLOS, IMU) are simulated; no real camera yet.
- Fix costs/effects are illustrative assumptions (also used by the counterfactual search).
- Ask Road AI is a keyword parser, not an LLM. The dashcam is a visualisation of route geometry + model bands, not a camera.
- 24 h forecast: real Open-Meteo weather, but risk comes from the synthetic-trained model (relative risk, not crash counts); offline it uses the selected weather and says so.

## Driving HUD + trip scorecard (static/app.js)
- HUD: speed vs advised sign, countdown to next danger point, driver state. Scorecard: `100 - 60*overFrac - 60*impairedFrac - 5*critical`, a plain rule (UI says "not an ML model").

## Audit report
- Authority tab "🖨 Report" -> `auditReport()` in app.js: printable page from /api/dashboard + /api/model + /api/counterfactual (top 5). Frontend only.

## Final-round features (static/app.js)
- Intro screen (once per session, `/?intro=1`), Ask Road AI (`askRun`), AI dashcam (`camFrame`, canvas over the map while driving), AI Playground (`pgRun`, Model Lab), patrol deployment (`deployPatrol`, Authority), AI scan (`runScan`, map button).
- Patrol: `core.patrol_plan` searches every placement exactly (C(30,k)) and reports greedy + random for comparison; travel at the speed limit.

## Ideas not built yet
- Phone app using real camera (PERCLOS) + motion sensors
- Validate against MoRTH state-level tables
