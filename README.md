# Road Safety AI v2: Black-Spot Prediction, Driver Alerts & Authority Planning

An end-to-end AI system with three users:
- **Drivers**: they get early voice alerts (English / Hindi) before dangerous stretches, plus a safer route.
- **Traffic authorities**: they get ranked black spots, the reasons behind each, and the most cost-effective fixes within a budget.
- **Analysts / examiners**: they get the full model evaluation (Model Lab tab).

## Run (VS Code terminal, Ctrl + `)
```bash
python -m venv venv
venv\Scripts\activate                 # Windows   |   source venv/bin/activate (Mac/Linux)
pip install -r requirements.txt
python train_models.py                # ~35 s: generates data, trains + compares all models, saves charts
python app.py                         # open http://127.0.0.1:5000
python tests/test_smoke.py            # optional: 10 end-to-end tests
```
- If you skip `train_models.py`, `app.py` trains automatically on first start. It also retrains when your scikit-learn version differs from the one the models were saved with.
- **Any place (real roads):** in the Route planner, switch to 🌍 Any place. Search any two places (OpenStreetMap search) or click the map twice. The app fetches up to 3 real road routes (OSRM), cuts them into ~500 m stretches, and the AI scores each stretch. You then get fastest vs safest on real roads, colour-coded by risk, and can drive it with live alerts. This needs internet; the Demo network works offline.
- **Map:** a real street map (OpenStreetMap, like v1) by default. You can switch to **Satellite + labels** or **Dark** in the top-right layer box.
- **Live weather:** this needs no API key. On start the app fetches Greater Noida's current weather from Open-Meteo and sets the time and weather automatically. Click **📡 Live** in the top bar to switch live mode on or off. Changing the hour or weather by hand switches live mode off. The map layers also include a **🌧️ Live rain radar** (RainViewer).
- **Optional real Google Maps:** enable the *Map Tiles API* in Google Cloud and run `$env:GOOGLE_MAPS_KEY="your_key"` (PowerShell) before `python app.py`. "Google Maps" and "Google Satellite" then appear in the layer box.
- Leaflet and Chart.js are bundled in `static/vendor/`. Without internet the app still works: roads, risk colours and charts all draw, and you choose the weather by hand.

## Real public data (UK STATS19) - optional, recommended
```bash
python real_data.py          # downloads the official 2024 UK crash file (~19 MB), trains, saves
```
- **Source:** UK Department for Transport *STATS19* open data. It has every police-reported injury crash in Great Britain (~100k a year), with location, time, weather, light, road type, speed limit, junction and severity, under the Open Government Licence.
- **What it powers:**
  - a **real severity model** (slight / serious / fatal) that the app uses automatically instead of the synthetic one;
  - a **🇬🇧 Real UK data** view in Analytics (real hour/day/month patterns, % fatal by light condition and speed limit);
  - **real black-spot clusters** (DBSCAN) on a map of the busiest UK city area.
- **Why not a real road-risk model?** STATS19 lists crashes only. Learning crash *probability* also needs exposure (traffic that passed safely), which open data doesn't provide. So the road-risk model stays on the synthetic Greater Noida data, and this is said openly in the app.
- **If the download is blocked:** download the 2024 collision CSV in your browser from data.dft.gov.uk and run `python real_data.py --file <that file>`.
- **Indian data:** MoRTH ("Road Accidents in India") and NCRB publish only **state-level totals** (by time of day, weather, road type). Those tables can't train a location model, but they are the reference for future validation. iRAD crash-level data is not public.

## What's new vs v1 (MVP)
| Area | v1 | v2 |
|---|---|---|
| Road model | Logistic Regression only | 5 models compared (LR baseline, Random Forest, Extra Trees, **HistGradientBoosting**, MLP; plus XGBoost/LightGBM if installed). Picked on validation PR-AUC, then **isotonic-calibrated** |
| Evaluation | random split | **temporal split**: train 2021-22, validate 2023, test 2024 (no future leakage). Recall-targeted threshold (≥85%) |
| Features | 10 | 22: road engineering (curvature measured from geometry, lighting, junctions, speed limit, lanes, median, potholes, school zone, pedestrians, traffic, crash history) plus context (cyclic hour, night, peak, weekend, monsoon, rain / heavy rain / fog) |
| Explanation | LR coefficients | **exact Shapley values** over 12 factor groups (4,096 coalitions), plus permutation importance |
| Severity | none | multi-class model (minor / serious / fatal). Risk becomes **expected harm** |
| Driver | 4 features, binary | 9 sensor features (incl. PERCLOS, yawns, steering entropy), 3 classes (normal / drowsy / aggressive) + **Isolation Forest** anomaly detector |
| Alerts | fixed 12 s rule | **physics**: stopping distance = reaction + v²/2μg (μ by weather), sight distance by curve/fog/lighting, so the look-ahead and the **advisory speed** are dynamic. 4-level risk + behaviour fusion. EN + Hindi voice |
| Routing | one straight line | 30-junction road graph, **fastest vs safest route** (risk-weighted Dijkstra) |
| Authority | ranked list | expected-harm ranking, cost-effectiveness per ₹ lakh, **budget optimiser (0/1 knapsack DP)**, before/after, CSV export |
| History | none | 10k+ crash records, **DBSCAN + K-Means hotspots**, heatmap, Analytics tab (hour, day, month, weather, road type, trend) |
| Crowd data | permanent | reports **decay** with a 3-day half-life |

## Files
| File | Role |
|---|---|
| `config.py` | all settings: features, physics constants, fix catalogue + costs, severity weights |
| `network.py` | synthetic road graph, curvature from geometry, Dijkstra |
| `data_gen.py` | SYNTHETIC data (segments, 115k samples, crashes, behaviour windows) |
| `features.py` | shared feature engineering (no train/serve skew) + calibrated-model wrapper |
| `train_models.py` | training, model selection, calibration, metrics, charts |
| `core.py` | risk engine: scoring, Shapley, physics, alert fusion, routing, fixes, knapsack, DBSCAN, analytics |
| `osm.py` | 'Any place' mode: OpenStreetMap search (Nominatim) + real road routes (OSRM), cut into scored stretches |
| `real_data.py` | REAL UK STATS19 crash data: download, map to our features, real severity model, real patterns, real hotspots |
| `app.py` | Flask REST API (24 endpoints) |
| `static/` | single-page UI (Driver, Authority, Analytics, Model Lab) |
| `tests/test_smoke.py` | 10 end-to-end tests |

## Demo script (5 minutes)
1. **Top bar:** set Hour 23, Weather Heavy rain, tick Weekend. The roads turn red and amber.
2. **Driver:** the route Pari Chowk → Bennett University is preselected; press Plan and compare Fastest vs Safest. Then switch to **🌍 Any place (real roads)** for the same trip on real OpenStreetMap roads.
3. Set Driver state to Drowsy, Demo speed 10×, and press Start. The behaviour bars move to drowsy, and the alerts escalate to CRITICAL with a voice message. Switch to हिं for Hindi.
4. **Authority:** read the top black spots. Click **Explain** for the Shapley breakdown and 24-hour risk curve. **Apply** a fix and watch harm drop. Then run **Budget optimiser** with ₹50 L → Apply plan.
5. **Analytics:** seasonality, night and weekend patterns, and hotspot clusters (switch the layer on in the map's top-right layer list).
6. **Model Lab:** model comparison, ROC/PR, calibration, confusion matrices, and how the pipeline fits together.

## Honest limitations
- All data is **synthetic** but statistically structured (labelled everywhere). The next step is iRAD / MoRTH crash data, OSM geometry and the UAH-DriveSet / NTHU-DDD driver datasets.
- Fix costs and their effects are illustrative assumptions, and the budget optimiser assumes fixes on different stretches don't interact.
- Driver behaviour is simulated from sensor-like features. A real deployment needs a phone IMU and camera (PERCLOS) pipeline.
- The demo network is synthetic and drawn over Greater Noida (Pari Chowk and Bennett University are pinned to their real locations), so its other roads do not follow real streets. In **Any place** mode the routes are real OpenStreetMap roads, but only curvature, junctions and road class are measured; lighting, potholes, median and crash history are estimated from typical values.
