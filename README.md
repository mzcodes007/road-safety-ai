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
python tests/test_smoke.py            # 19 end-to-end tests (run after every change)
```
- If you skip `train_models.py`, `app.py` trains automatically on first start. It also retrains when your scikit-learn version differs from the one the models were saved with.
- **Any place (real roads):** in the Route planner, switch to 🌍 Any place. Search any two places (OpenStreetMap search) or click the map twice. The app fetches up to 3 real road routes (OSRM), cuts them into ~500 m stretches, and the AI scores each stretch. You then get fastest vs safest on real roads, colour-coded by risk, and can drive it with live alerts. This needs internet; the Demo network works offline.
- **Map:** a real street map (OpenStreetMap, like v1) by default. You can switch to **Satellite + labels** or **Dark** in the top-right layer box.
- **Live weather:** this needs no API key. On start the app fetches Greater Noida's current weather from Open-Meteo and sets the time and weather automatically. Click **📡 Live** in the top bar to switch live mode on or off. Changing the hour or weather by hand switches live mode off. The map layers also include a **🌧️ Live rain radar** (RainViewer).
- **Optional real Google Maps:** enable the *Map Tiles API* in Google Cloud and run `$env:GOOGLE_MAPS_KEY="your_key"` (PowerShell) before `python app.py`. "Google Maps" and "Google Satellite" then appear in the layer box.
- Leaflet and Chart.js are bundled in `static/vendor/`. Without internet the app still works: roads, risk colours and charts all draw, and you choose the weather by hand.

## New in the final round ("go all out")
- **🚀 Intro screen**: MoRTH 2022 numbers (4,61,312 crashes, 1,68,491 deaths, ~19 deaths an hour), what the app does and the
  tech stack. Shown once per browser session; open `/?intro=1` to force it.
- **🎙️ Ask Road AI** (header): type or speak commands in English or Roman Hinglish, e.g. *"raat 11 baje weekend pe tez
  baarish mein Pari Chowk se Bennett ka safe rasta"*, *"sabse khatarnak sadak"*, *"police kahan khadi karein"*, *"drive
  shuru karo"*, *"agle 24 ghante"*. A **rule-based keyword parser** (`nlu.py`, no LLM, works offline) sets the hour,
  weather and route and runs the action; the reply is shown and spoken. The mic uses the browser's speech recognition
  (needs internet); typing always works.
- **🎥 AI dashcam** (while driving): a pseudo-3D view of the next 600 m drawn from the real route geometry, with side
  lines in the model's risk colour, red road and gantry signs at danger points, and night / rain / fog effects. The map
  also follows the car (chase cam). It is a visualisation of the model output, not a camera feed.
- **🧪 AI Playground** (Model Lab): build a road with sliders (curve, junctions, potholes, traffic, pedestrians, crash
  history, lighting, median, school zone, road class). The same calibrated model scores it live for the top-bar
  conditions, with exact Shapley bars, a 24 h curve, the advised speed and whether the voice would speak there.
  `POST /api/whatif`; a test checks that a road built from a real segment's attributes gets that segment's exact risk.
- **🚓 Patrol & ambulance deployment** (Authority): where to park k units so the most expected harm is reachable within
  1-3 minutes. Maximum-coverage problem; the network is small, so every placement is searched exactly (e.g. 4,060 for 3
  units) and compared with greedy (1−1/e guarantee) and random parking. Units and their coverage are drawn on the map.
- **🛰️ AI-scan roads in view** (map button): every real OpenStreetMap road in the visible area (Overpass API) is cut
  into ~400 m pieces and scored. Measured: curvature, junctions (shared OSM nodes), road class, and lighting where OSM
  has the `lit` tag; the rest is estimated. If Overpass is down or offline, a saved OSM snapshot of the Pari Chowk →
  Bennett area is used and labelled as such.

## New in the final milestone
- **Danger points (voice only where the model says HIGH).** Every planned route lists its danger points: the
  stretches in the HIGH risk band for the chosen hour and weather. Back-to-back HIGH stretches merge into one zone.
  They are numbered red ⚠ markers on the map, and the driver hears **one voice alert per danger point and nowhere
  else**. Amber dots are caution stretches, shown on screen only. If the driver turns drowsy or aggressive, the app
  speaks one driver warning (at most once a minute). Change the hour or weather and the danger points change: midday
  clear has none on Pari Chowk → Bennett, while 23:00 heavy rain has 2. This shows the alerts are not hardcoded.
- **Car avatar faces the driving direction.** It is a top-down car icon, rotated to the bearing of the road 25 m
  ahead; its position is interpolated smoothly between route points.
- **🔮 24-hour risk forecast + time-lapse** (Driver tab). The app takes the next 24 h of Open-Meteo's real hourly
  forecast, maps it to the model's weather classes and scores every stretch for every hour (24 × 48 predictions).
  The chart shows HIGH/medium stretches and rain per hour, plus the most dangerous and the safest hour.
  **▶ Play on map** recolours the roads hour by hour. Offline: every hour uses the selected weather, and the card says so.
- **🎯 Cheapest safe plan (counterfactual explanation)** (Explain drawer). This is an exhaustive search over every
  combination of applicable fixes (up to 2⁹ = 512, one batched prediction) for the selected conditions. It returns the
  cheapest plan that makes the stretch LOW; if LOW is impossible, the cheapest plan that leaves HIGH. When the
  weather and time drive the risk and no fix helps enough, it says so. **Apply this plan** applies it.
- **Driving HUD** (on the map while driving): current speed vs the advised-speed sign (turns red when over), a
  countdown bar to the next danger point with the stopping-distance look-ahead marked, "IN DANGER ZONE" inside one,
  and the driver state.
- **🏁 Trip scorecard** at the end of every drive: score out of 100 with grade, time over the advised speed, time
  drowsy/aggressive, critical alerts, a behaviour chart and tips. The score is a simple open rule, not an ML model:
  `100 − 60 × (share of time above advised speed) − 60 × (share of time drowsy/aggressive) − 5 × (critical alerts)`.
- **🖨 Audit report** (Authority tab, next to CSV): one click opens a printable report for the current conditions:
  top 10 black spots with reasons, advised speed and best fix, the cheapest safe plan for the top 5, and the method and
  limitations. Save it as PDF from the print dialog. It is built only from the app's own API answers.
- **Header model chip** shows the live model (Hist Gradient Boosting, ROC-AUC, calibrated, severity on real UK data).
- **UI polish:** gradient header and cards, active-tab accent, hover states, thin scrollbars, fade-in.
- **Place search fix:** "Bennett University, Greater Noida" now resolves: the search retries without the city
  suffix. Pari Chowk and Bennett University also resolve offline.
- New endpoints: `GET /api/forecast`, `GET /api/counterfactual/<segment_id>`. Route responses now carry
  `danger_zones` and `caution_stretches`.
- The presentation script and viva Q&A are in `DEMO_SCRIPT.md`.

## Real public data (UK STATS19) - optional, recommended
```bash
python real_data.py          # downloads the official 2024 UK crash file (~19 MB), trains, saves
```
- **Source:** UK Department for Transport *STATS19* open data. It has every police-reported injury crash in Great Britain (~100k a year), with location, time, weather, light, road type, speed limit, junction and severity, under the Open Government Licence.
- **What it powers:**
  - a **real severity model** (slight / serious / fatal) that the app uses automatically instead of the synthetic one;
  - a **🇬🇧 Real UK data** view in Analytics (real hour/day/month patterns, % fatal by light condition and speed limit);
  - **real black-spot clusters** on a map of the busiest UK city area (London): DBSCAN with ≥ 6 serious/fatal
    crashes within 150 m in one year (close to MoRTH's rule of 5 crashes within 500 m over 3 years) gives 11 clusters.
- **Result (2024 file, 100,924 crashes):** severity macro-F1 **0.315** vs 0.288 for a baseline; fatal recall 0.52.
  Severity is hard to predict from road/time/weather alone, and we report it as it is. The model is class-balanced,
  so its fatal % is a relative score for comparing stretches, not a real-world share (real fatal share ≈ 1.5%).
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
| `core.py` | risk engine: scoring, Shapley, physics, alert fusion, routing, danger zones, fixes, counterfactual, knapsack, DBSCAN, analytics |
| `osm.py` | 'Any place' mode: OpenStreetMap search (Nominatim) + real road routes (OSRM), cut into scored stretches |
| `real_data.py` | REAL UK STATS19 crash data: download, map to our features, real severity model, real patterns, real hotspots |
| `app.py` | Flask REST API (30 endpoints) incl. forecast, counterfactual, what-if, patrol, road scan, ask |
| `nlu.py` | "Ask Road AI": rule-based English + Roman Hinglish command parser (no LLM) |
| `static/` | single-page UI (Driver, Authority, Analytics, Model Lab) |
| `tests/test_smoke.py` | 19 end-to-end tests |
| `DEMO_SCRIPT.md` | final-evaluation script (3 speakers) + viva Q&A |

## Demo script (5 minutes; the full 3-speaker version is in `DEMO_SCRIPT.md`)
1. **Top bar:** set Hour 23, Weather Heavy rain, tick Weekend. The roads turn red and amber.
2. **Driver:** the route Pari Chowk → Bennett University is preselected; press Plan and compare Fastest vs Safest. Then switch to **🌍 Any place (real roads)** for the same trip on real OpenStreetMap roads.
3. Set Driver state to Drowsy, Demo speed 10×, and press Start. The behaviour bars move to drowsy, and the alerts escalate to CRITICAL with a voice message. Switch to हिं for Hindi.
4. **Authority:** read the top black spots. Click **Explain** for the Shapley breakdown and 24-hour risk curve. **Apply** a fix and watch harm drop. Then run **Budget optimiser** with ₹50 L → Apply plan.
5. **Analytics:** seasonality, night and weekend patterns, and hotspot clusters (switch the layer on in the map's top-right layer list).
6. **Model Lab:** model comparison, ROC/PR, calibration, confusion matrices, and how the pipeline fits together.

## Honest limitations
- The **road-risk model is trained on synthetic data** (labelled everywhere). The severity model and the Real UK analytics use real UK STATS19 crashes once `real_data.py` has run. Indian iRAD crash-level data is not public; MoRTH tables are state-level only. The next step is UAH-DriveSet / NTHU-DDD for driver behaviour.
- Fix costs and their effects are illustrative assumptions, and the budget optimiser assumes fixes on different stretches don't interact. The cheapest-safe-plan search uses the same assumed costs.
- The 24 h forecast uses a real weather forecast, but the risk it shows comes from the synthetic-trained model, so it is relative risk (which hour is worse), not a crash count.
- Driver behaviour is simulated from sensor-like features. A real deployment needs a phone IMU and camera (PERCLOS) pipeline.
- Ask Road AI is a keyword parser, not a language model: it understands the phrasings it was written for.
- The AI scan and Any place mode estimate lighting (unless OSM tags it), potholes, median, pedestrians and crash history.
- The demo network is synthetic and drawn over Greater Noida (Pari Chowk and Bennett University are pinned to their real locations), so its other roads do not follow real streets. In **Any place** mode the routes are real OpenStreetMap roads, but only curvature, junctions and road class are measured; lighting, potholes, median and crash history are estimated from typical values.
