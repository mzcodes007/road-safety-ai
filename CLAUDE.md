# Road Safety AI v2 - project notes for Claude Code

B.Tech AI/ML team project (Bennett University, Greater Noida). Team: Mukund, Khushi, Ishika.
Black-spot (accident-prone road) prediction + driver alerts + traffic-authority planning. Flask backend, single-page
Leaflet/Chart.js frontend. Explain things to the user in simple Hinglish with everyday examples.

## Run
- Windows venv: `venv\Scripts\activate`, then `pip install -r requirements.txt`
- `python train_models.py` (~35 s) - generates synthetic data, trains + compares models, writes `models/` and `static/reports/`
- `python real_data.py` (optional) - downloads UK STATS19 2024 crashes, trains the real severity model
- `python app.py` - http://127.0.0.1:5000
- `python tests/test_smoke.py` - 10 end-to-end tests; run after every change

## Files
- `config.py` - all settings: features, physics constants, fix catalogue (INR costs), severity weights, pinned places
- `network.py` - synthetic 30-junction road graph over Greater Noida (Pari Chowk node 6, Bennett University node 23), curvature from geometry, Dijkstra
- `data_gen.py` - SYNTHETIC data with non-linear interactions (rain x curve, night x poor light...)
- `features.py` - shared feature engineering (22 features) + `CalibratedModel` wrapper (needed for unpickling)
- `train_models.py` - temporal split (train 2021-22 / validate 2023 / test 2024), 5 road-risk models, isotonic calibration, recall-targeted threshold, severity + behaviour + IsolationForest, charts
- `core.py` - risk engine: scoring, exact Shapley (12 groups, 4096 coalitions), physics alerts, alert fusion, routing, fix ranking, knapsack budget optimiser, DBSCAN hotspots, analytics, real-road scoring
- `osm.py` - "Any place" mode: Nominatim search + OSRM routes, densified to ~20 m points, cut into 500 m stretches
- `real_data.py` - UK STATS19 -> our feature schema; real severity model, patterns, real hotspots
- `app.py` - Flask API (24 endpoints); `static/index.html`, `static/app.js`, `static/style.css`; vendored libs in `static/vendor/`

## Current results (synthetic data, may shift slightly per scikit-learn version)
Winner road model: Hist Gradient Boosting. 2024 test ROC-AUC 0.912, PR-AUC 0.689 (LR baseline 0.675), recall 84%,
precision 43%, Brier 0.066. Behaviour model macro-F1 0.962. Severity (synthetic) macro-F1 0.40.

## Honest limitations - keep these true in any change
- Road-risk model is trained on synthetic data (STATS19 has crashes only, no traffic exposure; Indian iRAD data is not public).
- Any place mode measures curvature, junctions and road class; lighting, potholes, median and crash history are estimated.
- Driver-behaviour sensors (PERCLOS, IMU) are simulated; no real camera yet.
- Fix costs/effects are illustrative assumptions.

## Ideas not built yet
- "Risk for all roads in the visible area" button (Overpass API)
- Phone app using real camera (PERCLOS) + motion sensors
- Validate against MoRTH state-level tables
