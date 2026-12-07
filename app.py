"""Road Safety AI v2 - Flask backend.        python app.py   ->   http://127.0.0.1:5000"""
import csv, datetime as dt, io, json, math, os, sqlite3, threading, urllib.error, urllib.request
from flask import Flask, jsonify, request, send_from_directory, Response
from config import *
import core, nlu

app = Flask(__name__, static_folder="static")


def db():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row; return c


with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, ts TEXT, segment_id INT, level TEXT, speed REAL, state TEXT);
    CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, ts TEXT, lat REAL, lon REAL, kind TEXT);
    CREATE TABLE IF NOT EXISTS interventions(id INTEGER PRIMARY KEY, ts TEXT, segment_id INT, fix_key TEXT);""")
    cols = [r[1] for r in c.execute("PRAGMA table_info(alerts)")]          # upgrade a v1 database in place
    for col, typ in (("speed", "REAL"), ("state", "TEXT")):
        if col not in cols: c.execute(f"ALTER TABLE alerts ADD COLUMN {col} {typ}")


# ---------------------------------------------------------------- helpers
def cond(src=None):
    a = src or request.args
    now = dt.datetime.now()
    return (int(a.get("hour", now.hour)), a.get("weather", "clear"), int(a.get("weekend", int(now.weekday() >= 5))),
            int(a.get("month", now.month)))


def fixes_map():
    m = {}
    with db() as c:
        for r in c.execute("SELECT segment_id, fix_key FROM interventions"): m.setdefault(r["segment_id"], []).append(r["fix_key"])
    return m


def report_weights():
    """Each community report counts 1 when fresh and halves every REPORT_HALF_LIFE_H hours."""
    now = dt.datetime.now(); w = {}
    with db() as c: rep = list(c.execute("SELECT ts, lat, lon FROM reports"))
    for r in rep:
        age_h = (now - dt.datetime.fromisoformat(r["ts"])).total_seconds() / 3600
        decay = 0.5 ** (age_h / REPORT_HALF_LIFE_H)
        for i, s in core.SEGS.iterrows():
            if min(haversine_m((r["lat"], r["lon"]), tuple(p)) for p in s.geom[::2]) < REPORT_RADIUS_M:
                w[int(s.id)] = w.get(int(s.id), 0) + decay
    return w


def scored():
    h, w, we, m = cond(); fm, rw = fixes_map(), report_weights()
    X, p, sev, harm = core.score_all(h, w, we, m, fm, rw)
    return (h, w, we, m), fm, rw, X, p, sev, harm


# ---------------------------------------------------------------- pages
@app.get("/")
def index(): return send_from_directory("static", "index.html")


@app.get("/api/health")
def health(): return jsonify(ok=True, model=core.ROAD.name, segments=len(core.SEGS))


@app.get("/api/config")
def config():
    return jsonify(center=CENTER, city=CITY, demo_from=DEMO_FROM, demo_to=DEMO_TO, weathers=WEATHER_LABEL, fixes={k: v["label"] for k, v in FIXES.items()},
                   nodes=core.NODES[["id", "name", "lat", "lon"]].to_dict("records"),
                   thresholds=dict(alert=core.ALERT_THR, high=core.HIGH_THR), model=core.ROAD.name,
                   behavior_features=BEHAVIOR_FEATURES, beh_alert=BEH_ALERT,
                   physics=dict(friction=FRICTION, reaction=REACTION_S, min_s=LOOKAHEAD_MIN_S),
                   google_tiles=google_tiles())


@app.get("/api/segments")
def segments():
    _, fm, rw, X, p, sev, harm = scored()
    reasons = core.quick_reasons(X)
    idx = core.risk_index(p)
    out = []
    for i, s in core.SEGS.iterrows():
        out.append(dict(id=int(s.id), name=s["name"], road_type=s.road_type, geom=s.geom, length_m=int(s.length_m),
                        risk=round(float(p[i]), 4), index=round(float(idx[i]), 1), band=core.band(p[i]),
                        reasons=reasons[i], fixed=fm.get(int(s.id), []), reports=round(rw.get(int(s.id), 0), 2)))
    return jsonify(segments=out)


@app.get("/api/segment/<int:sid>")
def segment_detail(sid):
    (h, w, we, m), fm, rw, X, p, sev, harm = scored()
    i = core.SEG_BY_ID[sid]; s = core.SEGS.iloc[i]; ap = fm.get(sid, [])
    attrs = {k: (float(s[k]) if isinstance(s[k], float) else int(s[k])) for k in SEG_FEATURES}
    return jsonify(
        id=sid, name=s["name"], road_type=s.road_type, length_m=int(s.length_m), attributes=attrs,
        risk=round(float(p[i]), 4), index=round(float(core.risk_index(p[i])), 1), band=core.band(p[i]),
        severity=dict(zip(SEVERITIES, [round(float(v), 3) for v in sev[i]])),
        shapley=core.shapley(X.iloc[[i]]), profile=core.profile_24h(i, w, we, m, ap),
        profile_unfixed=core.profile_24h(i, w, we, m) if ap else None,
        advisory_speed=core.advisory_speed(s, w, h), sight_m=round(core.sight_distance(s, w, h)),
        speed_limit=int(s.speed_limit), applied=[FIXES[k]["label"] for k in ap],
        fixes=core.rank_fixes(i, ap)[:5], history=int((core.ACC.segment_id == sid).sum()),
        history_fatal=int(((core.ACC.segment_id == sid) & (core.ACC.severity == "fatal")).sum()))


@app.post("/api/ask")
def ask():
    """'Ask Road AI': rule-based Hinglish/English command parser (no LLM). The browser then runs the action."""
    text = (request.get_json(force=True) or {}).get("text", "")[:300]
    return jsonify(text=text, **nlu.parse(text, set(int(n) for n in core.NODES.id)), parser="rule-based keywords (English + Roman Hinglish), no LLM")


@app.get("/api/scan")
def scan():
    """Every real OpenStreetMap road in the visible map box, risk-scored by the model (needs internet)."""
    h, w, we, m = cond()
    try:
        box = [float(request.args[k]) for k in ("s", "w", "n", "e")]
        r = core.scan_area(*box, h, w, we, m)
    except ValueError as ex:
        return jsonify(error=str(ex)), 400
    except Exception as ex:
        return jsonify(error=f"Road scan needs internet (OpenStreetMap Overpass API): {ex}. The demo network works offline."), 503
    return jsonify({**r, "conditions": f"{h:02d}:00 {WEATHER_LABEL[w]}{' weekend' if we else ''}",
                    "source": "OpenStreetMap via Overpass API (measured: curvature, junctions, road class, lighting where tagged; rest estimated)"})


@app.get("/api/patrol")
def patrol():
    """Where to station k patrol / ambulance units right now (exact maximum coverage of expected harm)."""
    (h, w, we, m), fm, rw, X, p, sev, harm = scored()
    k = max(1, min(6, int(request.args.get("k", 3)))); mins = max(.5, min(5.0, float(request.args.get("minutes", 2))))
    r = core.patrol_plan(harm, k, mins)
    hi = {int(core.SEGS.id[i]) for i in range(len(p)) if core.band(p[i]) == "high"}
    return jsonify({**r, "high_total": len(hi), "high_covered": len(hi & set(r["covered_ids"])),
                    "conditions": f"{h:02d}:00 {WEATHER_LABEL[w]}{' weekend' if we else ''}"})


@app.post("/api/whatif")
def whatif():
    """AI Playground: score a road the user designs with sliders. Same model, same exact Shapley, same physics."""
    b = request.get_json(force=True) or {}
    h, w, we, m = cond(b)
    rc = b.get("road_class", "arterial"); rt = ROAD_TYPES.get(rc, ROAD_TYPES["arterial"])
    clip = lambda k, d: float(min(1.0, max(0.0, float(b.get(k, d)))))
    attrs = dict(curvature=clip("curvature", .4), poor_light=int(bool(b.get("poor_light", 0))),
                 junction_density=clip("junction_density", .6), is_highway=int(rc == "highway"), is_arterial=int(rc == "arterial"),
                 speed_limit=rt["limit"], lanes=rt["lanes"], school_zone=int(bool(b.get("school_zone", 0))),
                 no_median=int(bool(b.get("no_median", 1))), pothole_index=clip("pothole_index", .3),
                 traffic_volume=clip("traffic_volume", .4), ped_density=clip("ped_density", .5), hist_density=clip("hist_density", .2))
    X, p = core.score_attrs([attrs], h, w, we, m)
    pr = float(p[0])
    Xd = core.add_time_features(core.pd.DataFrame([attrs] * 24), list(range(24)), w, we, m)
    prof = [round(float(v), 4) for v in core.ROAD.predict_proba(Xd)[:, 1]]
    sev = core.SEV.predict_proba(X)[:, core.SEV_IDX][0]
    return jsonify(risk=round(pr, 4), index=round(float(core.risk_index(pr)), 1), band=core.band(pr),
                   shapley=core.shapley(X.iloc[[0]]), profile=prof, attributes=attrs,
                   severity=dict(zip(SEVERITIES, [round(float(v), 3) for v in sev])),
                   advisory_speed=core.advisory_speed(attrs, w, h), sight_m=round(core.sight_distance(attrs, w, h)),
                   speed_limit=rt["limit"], thresholds=dict(alert=float(core.ALERT_THR), high=float(core.HIGH_THR)),
                   voice=core.band(pr) == "high",
                   conditions=f"{h:02d}:00 {WEATHER_LABEL[w]}{' weekend' if we else ''}")


@app.get("/api/counterfactual/<int:sid>")
def counterfactual(sid):
    h, w, we, m = cond()
    cf = core.counterfactual(core.SEG_BY_ID[sid], h, w, we, m, fixes_map().get(sid, []), report_weights().get(sid, 0))
    return jsonify({**cf, "conditions": f"{h:02d}:00 {WEATHER_LABEL[w]}{' weekend' if we else ''}"})


@app.get("/api/route")
def route():
    _, fm, rw, X, p, sev, harm = scored()
    a, b = int(request.args["from"]), int(request.args["to"])
    fast, safe = core.route(a, b, "fastest", p), core.route(a, b, "safest", p)
    if not fast: return jsonify(error="No route between these points"), 400
    if safe["avg_index"] >= fast["avg_index"] - .5: safe = {**fast, "mode": "safest"}     # no genuinely safer option
    for r in (fast, safe):
        for sg in r["segments"]:
            i = core.SEG_BY_ID[sg["id"]]
            sg.update(name=core.SEGS.name[i], risk=round(float(p[i]), 4), band=core.band(p[i]))
    for r in (fast, safe):
        r.update(danger_zones=core.danger_zones(r["segments"]), caution_stretches=sum(sg["band"] == "medium" for sg in r["segments"]))
    return jsonify(fastest=fast, safest=safe, same=[x["id"] for x in fast["segments"]] == [x["id"] for x in safe["segments"]])


@app.get("/api/geocode")
def geocode():
    import osm
    q = request.args.get("q", "").strip()
    if len(q) < 3: return jsonify(results=[])
    try: return jsonify(results=osm.geocode(q))
    except Exception as e: return jsonify(results=[], error=f"Place search unavailable ({e.__class__.__name__}) - needs internet")


@app.get("/api/osm_route")
def osm_route():
    import osm
    h, w, we, m = cond()
    try:
        a = tuple(map(float, request.args["from"].split(","))); b = tuple(map(float, request.args["to"].split(",")))
        return jsonify(core.score_osm_routes(osm.osrm_routes(a, b), h, w, we, m))
    except Exception as e:
        return jsonify(error=f"Real-road routing unavailable ({e.__class__.__name__}: {str(e)[:80]}). Needs internet - use the Demo network."), 502


@app.post("/api/behavior")
def behavior(): return jsonify(core.behavior(request.get_json()))


@app.post("/api/alert")
def alert():
    b = request.get_json(); h, w, we, m = cond(b)
    if b.get("features"):                       # a real OpenStreetMap stretch ("Any place" mode)
        s = {k: float(v) for k, v in b["features"].items()}; s["name"] = b.get("name", "Road stretch")
        X, pp = core.score_attrs([{k: s[k] for k in SEG_FEATURES}], h, w, we, m); i, p, sid = 0, pp, None
    else:
        sid = int(b["segment_id"]); i = core.SEG_BY_ID[sid]; s = core.SEGS.iloc[i]
        fm, rw = fixes_map(), report_weights()
        X, p, sev, _ = core.score_all(h, w, we, m, fm, rw)
    bp = b.get("behavior") or {"normal": 1}; anomaly = bool(b.get("anomaly", False))
    impaired = bp.get("drowsy", 0) >= BEH_ALERT or bp.get("aggressive", 0) >= BEH_ALERT or anomaly
    adv = core.advisory_speed(s, w, h, impaired)
    speed = float(b.get("speed_kmh", 50))
    level = core.fuse_alert(float(p[i]), bp, anomaly, speed, adv)
    reasons = core.quick_reasons(X.iloc[[i]])[0]
    state = max(bp, key=bp.get)
    if sid is None: sid = -1
    lang = b.get("lang", "en")
    msg = core.alert_message(level, lang, b["distance_m"], reasons, state, adv, s["name"])
    if level != "none":
        with db() as c: c.execute("INSERT INTO alerts(ts,segment_id,level,speed,state) VALUES(?,?,?,?,?)",
                                  (dt.datetime.now().isoformat(), sid, level, speed, state))
    return jsonify(level=level, message=msg, risk=round(float(p[i]), 4), index=round(float(core.risk_index(p[i])), 1),
                   advisory_speed=adv, segment=s["name"], reasons=reasons,
                   stopping_m=round(core.stopping_distance(speed, w, impaired)), sight_m=round(core.sight_distance(s, w, h)))


@app.get("/api/physics")
def physics():
    v, w = float(request.args.get("speed", 50)), request.args.get("weather", "clear")
    imp = request.args.get("impaired", "0") == "1"
    return jsonify(stopping_m=round(core.stopping_distance(v, w, imp)), lookahead_m=round(core.lookahead_m(v, w, imp)))


@app.get("/api/dashboard")
def dashboard():
    (h, w, we, m), fm, rw, X, p, sev, harm = scored()
    core.warm_cache(fm)
    reasons = core.quick_reasons(X)
    rows = []
    for i, s in core.SEGS.iterrows():
        sid = int(s.id); ap = fm.get(sid, [])
        rows.append(dict(id=sid, name=s["name"], road_type=s.road_type, risk=round(float(p[i]), 4),
                         index=round(float(core.risk_index(p[i])), 1), band=core.band(p[i]),
                         harm=round(float(harm[i]), 4), fatal_share=round(float(sev[i][2]), 3),
                         expected_harm=round(core.expected_harm(i, tuple(sorted(ap))), 4),
                         expected_harm_before=round(core.expected_harm(i), 4) if ap else None,
                         applied=[FIXES[k]["label"] for k in ap], reasons=reasons[i],
                         fixes=core.rank_fixes(i, ap)[:3], reports=round(rw.get(sid, 0), 1),
                         advisory_speed=core.advisory_speed(s, w, h), speed_limit=int(s.speed_limit)))
    for r in rows:
        for f in r["fixes"]: f.pop("gain", None)
    rows.sort(key=lambda d: -d["harm"])
    return jsonify(spots=rows[:12], counts={b: sum(r["band"] == b for r in rows) for b in ("high", "medium", "low")})


@app.get("/api/budget")
def budget():
    amt = float(request.args.get("amount_lakh", 50)) * 1e5
    return jsonify(core.optimise_budget(amt, fixes_map()))


@app.post("/api/budget/apply")
def budget_apply():
    plan = request.get_json().get("plan", [])
    with db() as c:
        for it in plan:
            c.execute("INSERT INTO interventions(ts,segment_id,fix_key) VALUES(?,?,?)", (dt.datetime.now().isoformat(), it["segment_id"], it["key"]))
    return jsonify(ok=True, applied=len(plan))


@app.post("/api/interventions")
def add_fix():
    b = request.get_json()
    with db() as c: c.execute("INSERT INTO interventions(ts,segment_id,fix_key) VALUES(?,?,?)", (dt.datetime.now().isoformat(), b["segment_id"], b["fix_key"]))
    return jsonify(ok=True)


@app.delete("/api/interventions")
def reset_fixes():
    with db() as c: c.execute("DELETE FROM interventions")
    return jsonify(ok=True)


@app.route("/api/reports", methods=["GET", "POST", "DELETE"])
def reports():
    with db() as c:
        if request.method == "POST":
            b = request.get_json()
            c.execute("INSERT INTO reports(ts,lat,lon,kind) VALUES(?,?,?,?)", (dt.datetime.now().isoformat(), b["lat"], b["lon"], b["kind"]))
        if request.method == "DELETE": c.execute("DELETE FROM reports")
        return jsonify(reports=[dict(r) for r in c.execute("SELECT ts, lat, lon, kind FROM reports ORDER BY id DESC LIMIT 200")])


@app.get("/api/stats")
def stats():
    month = dt.datetime.now().strftime("%Y-%m")
    with db() as c:
        a = c.execute("SELECT COUNT(*), COUNT(DISTINCT segment_id) FROM alerts WHERE ts LIKE ?", (month + "%",)).fetchone()
        lv = {r[0]: r[1] for r in c.execute("SELECT level, COUNT(*) FROM alerts WHERE ts LIKE ? GROUP BY level", (month + "%",))}
        n = c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        f = c.execute("SELECT COUNT(*) FROM interventions").fetchone()[0]
    return jsonify(alerts=a[0], stretches=a[1], by_level=lv, reports=n, fixes=f)


@app.get("/api/hotspots")
def hotspots(): return jsonify(hotspots=core.hotspots())


@app.get("/api/analytics")
def analytics(): return jsonify(core.analytics())


@app.get("/api/model")
def model(): return jsonify({**core.METRICS, "severity_source": core.SEV_SOURCE})


@app.get("/api/real")
def real():
    if not core.REAL:
        return jsonify(available=False, how="Run `python real_data.py` once (downloads the official UK STATS19 2024 collision file, "
                                            "~19 MB) and restart the app.")
    return jsonify(available=True, used_for_severity=core.SEV_SOURCE == "real", **core.REAL)


@app.get("/api/export.csv")
def export():
    (h, w, we, m), fm, rw, X, p, sev, harm = scored()
    reasons = core.quick_reasons(X)
    buf = io.StringIO(); wr = csv.writer(buf)
    wr.writerow(["rank", "segment", "road_type", "risk_index", "probability", "band", "harm_score", "fatal_share",
                 "top_reasons", "advisory_speed_kmh", "best_fix", "fix_cost_inr", "harm_cut_pct", "conditions"])
    order = sorted(range(len(core.SEGS)), key=lambda i: -harm[i])
    for r, i in enumerate(order, 1):
        s = core.SEGS.iloc[i]; f = (core.rank_fixes(i, fm.get(int(s.id), [])) or [{}])[0]
        wr.writerow([r, s["name"], s.road_type, round(float(core.risk_index(p[i])), 1), round(float(p[i]), 4), core.band(p[i]),
                     round(float(harm[i]), 4), round(float(sev[i][2]), 3), "; ".join(reasons[i]), core.advisory_speed(s, w, h),
                     f.get("label", ""), f.get("cost", ""), f.get("harm_cut_pct", ""),
                     f"{h:02d}:00 {WEATHER_LABEL[w]} {'weekend' if we else 'weekday'} month {m}"])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=black_spot_report.csv"})


WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       66: "Freezing rain", 67: "Heavy freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 80: "Rain showers",
       81: "Heavy showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm + hail", 99: "Severe thunderstorm"}
_WX_CACHE = {}


def classify_weather(code, precip_mm, visibility_m):
    """Live conditions -> one of the 4 weather classes the model was trained on."""
    if code in (65, 67, 82, 95, 96, 99) or precip_mm >= 7.5: return "heavy_rain"
    if code in (51, 53, 55, 61, 63, 66, 80, 81) or precip_mm >= 0.2: return "rain"
    if code in (45, 48) or (visibility_m is not None and visibility_m < 1000): return "fog"
    return "clear"


@app.get("/api/weather")
def weather():
    """Live weather from Open-Meteo (free, no API key). Cached for 10 minutes."""
    lat, lon = float(request.args.get("lat", CENTER[0])), float(request.args.get("lon", CENTER[1]))
    key = (round(lat, 2), round(lon, 2))
    hit = _WX_CACHE.get(key)
    if hit and (dt.datetime.now() - hit[0]).total_seconds() < 600: return jsonify(hit[1])
    try:
        c = None
        for fields in ("temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,visibility,is_day",
                       "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,is_day"):
            try:      # retry without visibility if the API rejects it
                url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&timezone=auto&current={fields}"
                req = urllib.request.Request(url, headers={"User-Agent": "RoadSafetyAI/2.0 (student project)"})
                c = json.load(urllib.request.urlopen(req, timeout=8))["current"]; break
            except urllib.error.HTTPError:
                continue
        if c is None: raise RuntimeError("Open-Meteo rejected the request")
        code, precip, vis = int(c.get("weather_code", 0)), float(c.get("precipitation") or 0), c.get("visibility")
        out = dict(weather=classify_weather(code, precip, vis), description=WMO.get(code, f"code {code}"), code=code,
                   temp_c=c.get("temperature_2m"), humidity=c.get("relative_humidity_2m"), precip_mm=precip,
                   wind_kmh=c.get("wind_speed_10m"), visibility_km=round(vis / 1000, 1) if vis is not None else None,
                   is_day=c.get("is_day"), time=c.get("time"), source="Open-Meteo")
        _WX_CACHE[key] = (dt.datetime.now(), out)
        return jsonify(out)
    except Exception as e:
        return jsonify(error=f"Live weather unavailable ({e.__class__.__name__}) - choose weather manually")


_FC_CACHE = {}


def fetch_forecast(lat, lon):
    """Next 24 hours from Open-Meteo's hourly forecast (free, no key), cached 30 min. Raises if offline."""
    key = (round(lat, 2), round(lon, 2), dt.datetime.now().strftime("%Y-%m-%d %H"))
    if key in _FC_CACHE: return _FC_CACHE[key]
    d = None
    for fields in ("temperature_2m,precipitation,weather_code,visibility", "temperature_2m,precipitation,weather_code"):
        try:
            url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&timezone=auto"
                   f"&forecast_days=2&hourly={fields}")
            req = urllib.request.Request(url, headers={"User-Agent": "RoadSafetyAI/2.0 (student project)"})
            d = json.load(urllib.request.urlopen(req, timeout=8))["hourly"]; break
        except urllib.error.HTTPError:
            continue
    if d is None: raise RuntimeError("Open-Meteo rejected the request")
    now = dt.datetime.now().strftime("%Y-%m-%dT%H")
    start = next(i for i, t in enumerate(d["time"]) if t[:13] >= now)
    vis = d.get("visibility") or [None] * len(d["time"])
    out = []
    for i in range(start, min(start + 24, len(d["time"]))):
        code, pr = int(d["weather_code"][i] or 0), float(d["precipitation"][i] or 0)
        out.append(dict(time=dt.datetime.fromisoformat(d["time"][i]), weather=classify_weather(code, pr, vis[i]),
                        desc=WMO.get(code, f"code {code}"), precip_mm=pr, temp_c=d["temperature_2m"][i]))
    _FC_CACHE[key] = out
    return out


@app.get("/api/forecast")
def forecast():
    """24-hour network risk forecast: real hourly weather forecast -> our model, hour by hour, every stretch.
    Offline: every hour uses the weather selected in the top bar (and says so)."""
    now = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
    try:
        hours, live, src = fetch_forecast(*CENTER), True, "Weather: Open-Meteo hourly forecast (real)"
    except Exception as e:
        w = request.args.get("weather", "clear"); w = w if w in WEATHERS else "clear"
        hours, live = [dict(time=now + dt.timedelta(hours=k), weather=w, desc=WEATHER_LABEL[w], precip_mm=None, temp_c=None)
                       for k in range(24)], False
        src = f"Forecast unavailable ({e.__class__.__name__}, no internet?) - every hour uses the selected weather: {WEATHER_LABEL[w]}"
    fm, rw = fixes_map(), report_weights()
    out = []
    for h in hours:
        t = h["time"]
        _, p, _, _ = core.score_all(t.hour, h["weather"], int(t.weekday() >= 5), t.month, fm, rw)
        bands = [core.band(x) for x in p]
        out.append(dict(label=t.strftime("%a %H:00"), hour=t.hour, weather=h["weather"], desc=h["desc"], precip_mm=h["precip_mm"],
                        temp_c=h["temp_c"], avg_index=round(float(core.risk_index(p).mean()), 1),
                        high=bands.count("high"), medium=bands.count("medium"), bands="".join(b[0] for b in bands)))
    peak = max(out, key=lambda o: (o["high"], o["avg_index"]))
    safest = min(out, key=lambda o: (o["high"], o["avg_index"]))
    return jsonify(live=live, source=src, hours=out, peak=peak, safest=safest, segment_ids=[int(i) for i in core.SEGS.id],
                   note="Risk from our road-risk model (trained on synthetic data); fixes and driver reports included.")


_GOOGLE = {}


def google_tiles():
    """Optional real Google Maps tiles via the official Map Tiles API (needs GOOGLE_MAPS_KEY with Map Tiles API enabled)."""
    key = os.environ.get("GOOGLE_MAPS_KEY", "")
    if not key: return None
    if "urls" in _GOOGLE: return _GOOGLE["urls"]
    urls = {}
    for mtype in ("roadmap", "satellite"):
        try:
            body = json.dumps({"mapType": mtype, "language": "en-IN", "region": "IN"}).encode()
            req = urllib.request.Request(f"https://tile.googleapis.com/v1/createSession?key={key}", data=body,
                                         headers={"Content-Type": "application/json"})
            sess = json.load(urllib.request.urlopen(req, timeout=8))["session"]
            urls[mtype] = f"https://tile.googleapis.com/v1/2dtiles/{{z}}/{{x}}/{{y}}?session={sess}&key={key}"
        except Exception as e:
            print(f"[google tiles] {mtype}: {e}")
    _GOOGLE["urls"] = urls or None
    return _GOOGLE["urls"]


if __name__ == "__main__":
    threading.Thread(target=lambda: core.warm_cache(fixes_map()), daemon=True).start()
    print("\n  Road Safety AI v2 running ->  http://127.0.0.1:5000\n")
    app.run(debug=True, use_reloader=False, threaded=True)
