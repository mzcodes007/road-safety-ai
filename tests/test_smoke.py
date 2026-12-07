"""Smoke tests for the whole stack.   python tests/test_smoke.py   (or: python -m pytest tests)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import core
from config import ROAD_TYPES
from app import app

C = app.test_client()
Q = "hour=23&weather=heavy_rain&weekend=1&month=7"


def test_risk_is_higher_at_night_in_rain():
    _, p_day, _, _ = core.score_all(13, "clear", 0, 11)
    _, p_night, _, _ = core.score_all(23, "heavy_rain", 1, 7)
    assert p_night.mean() > 2 * p_day.mean()


def test_shapley_values_add_up():
    X, _, _, _ = core.score_all(23, "rain", 1, 7)
    s = core.shapley(X.iloc[[0]])
    assert abs(s["base"] + sum(v["value"] for v in s["values"]) - s["prediction"]) < 1e-3   # efficiency property (values rounded to 4 dp)


def test_physics():
    assert core.stopping_distance(80, "heavy_rain") > core.stopping_distance(80, "clear")
    assert core.stopping_distance(60, "clear", impaired=True) > core.stopping_distance(60, "clear")
    seg = core.SEGS.iloc[0]
    assert core.advisory_speed(seg, "fog", 23) <= core.advisory_speed(seg, "clear", 12) <= seg.speed_limit


def test_fix_reduces_harm():
    i = 0
    f = core.rank_fixes(i)
    assert f and core.expected_harm(i, (f[0]["key"],)) < core.expected_harm(i)


def test_budget_respects_limit():
    r = core.optimise_budget(20e5, {})
    assert r["spent"] <= 20e5 and r["plan"]


def test_safest_route_not_riskier():
    _, p, _, _ = core.score_all(23, "heavy_rain", 1, 7)
    f, s = core.route(6, 23, "fastest", p), core.route(6, 23, "safest", p)
    assert s["avg_risk"] <= f["avg_risk"] and s["minutes"] >= f["minutes"]


def test_danger_points_follow_the_model_not_hardcoded():
    """Voice alerts fire only at danger points = HIGH-band stretches. They must change with conditions."""
    day = C.get("/api/route?from=6&to=23&hour=13&weather=clear&weekend=0&month=7").get_json()
    night = C.get(f"/api/route?from=6&to=23&{Q}").get_json()
    assert day["fastest"]["danger_zones"] == [] and len(night["fastest"]["danger_zones"]) >= 1
    for z in night["fastest"]["danger_zones"]:
        segs = {s["id"]: s for s in night["fastest"]["segments"]}
        assert all(segs[i]["band"] == "high" for i in z["seg_ids"]) and z["end_m"] > z["start_m"]
    # back-to-back HIGH stretches merge into one zone (one voice alert), separated ones stay apart
    mk = lambda i, b: dict(id=i, start_m=i * 100, length_m=100, band=b, risk=.5)
    z = core.danger_zones([mk(0, "high"), mk(1, "high"), mk(2, "low"), mk(3, "high"), mk(4, "medium")])
    assert [x["seg_ids"] for x in z] == [[0, 1], [3]] and z[0]["end_m"] == 200


def test_place_search_offline_fallback():
    """Without internet the demo's pinned places still resolve (Any place mode search box)."""
    import osm
    real_get, osm._GEO_CACHE = osm._get, {}
    def offline(*a, **k): raise OSError("no internet")
    osm._get = offline
    try:
        r = osm.geocode("Bennett University, Greater Noida")
        assert r and abs(r[0]["lat"] - 28.4497) < 1e-3
        try: osm.geocode("Some unknown village"); assert False, "should raise when offline and not pinned"
        except OSError: pass
    finally:
        osm._get, osm._GEO_CACHE = real_get, {}


def test_forecast_24h_offline_fallback():
    """No internet -> every hour uses the selected weather, clearly labelled; still 24 scored hours for every stretch."""
    import app as appmod
    real, appmod._FC_CACHE = appmod.fetch_forecast, {}
    def offline(*a): raise OSError("no internet")
    appmod.fetch_forecast = offline
    try:
        f = C.get("/api/forecast?weather=heavy_rain").get_json()
    finally:
        appmod.fetch_forecast = real
    assert f["live"] is False and "unavailable" in f["source"] and len(f["hours"]) == 24
    assert all(len(h["bands"]) == len(core.SEGS) and h["high"] + h["medium"] <= len(core.SEGS) for h in f["hours"])
    night = [h for h in f["hours"] if h["hour"] in (22, 23, 0, 1)]; noon = [h for h in f["hours"] if h["hour"] in (11, 12, 13, 14)]
    assert sum(h["avg_index"] for h in night) / len(night) > sum(h["avg_index"] for h in noon) / len(noon)
    assert f["peak"]["high"] >= f["safest"]["high"]


def test_counterfactual_is_cheapest_and_consistent():
    """Cheapest fix set that makes a HIGH stretch LOW: applying it gives the reported risk, and dropping any one
    fix (= every cheaper sub-plan of it) no longer reaches the target band."""
    h, w, we, m = 23, "heavy_rain", 1, 7
    _, p, _, _ = core.score_all(h, w, we, m)
    i = int(np.argmax(p))
    c = core.counterfactual(i, h, w, we, m)
    assert c["before_band"] == "high" and c["after"] < c["before"] and c["searched"] == 2 ** c["candidates"]
    keys = [f["key"] for f in c["fixes"]]
    _, p2, _, _ = core.score_all(h, w, we, m, {int(core.SEGS.id[i]): keys})
    assert abs(float(p2[i]) - c["after"]) < 1e-3
    thr = {"low": core.ALERT_THR, "medium": core.HIGH_THR}.get(c["target"])
    if thr:
        assert c["after"] < thr
        for k in keys:
            _, p3, _, _ = core.score_all(h, w, we, m, {int(core.SEGS.id[i]): [x for x in keys if x != k]})
            assert p3[i] >= thr
    assert C.get(f"/api/counterfactual/{int(core.SEGS.id[i])}?{Q}").status_code == 200


def test_playground_whatif_uses_the_same_model():
    """AI Playground: a user-designed road is scored by the same model; Shapley adds up; night rain > noon clear;
    a road built from an existing segment's attributes gets that segment's exact probability."""
    road = dict(road_class="arterial", curvature=.75, junction_density=.8, pothole_index=.6, traffic_volume=.6,
                ped_density=.85, hist_density=.7, poor_light=1, no_median=1, school_zone=1)
    night = C.post("/api/whatif", json={**road, "hour": 23, "weather": "heavy_rain", "weekend": 1, "month": 7}).get_json()
    noon = C.post("/api/whatif", json={**road, "hour": 13, "weather": "clear", "weekend": 0, "month": 7}).get_json()
    assert night["risk"] > noon["risk"] and night["band"] in ("high", "medium", "low") and len(night["profile"]) == 24
    sh = night["shapley"]; assert abs(sh["base"] + sum(v["value"] for v in sh["values"]) - sh["prediction"]) < 1e-3
    assert night["voice"] == (night["band"] == "high")
    s = core.SEGS.iloc[0]; rc = s.road_type
    seg = {k: float(s[k]) for k in ("curvature", "junction_density", "pothole_index", "traffic_volume", "ped_density", "hist_density")}
    seg.update(road_class=rc, poor_light=int(s.poor_light), no_median=int(s.no_median), school_zone=int(s.school_zone))
    if int(s.speed_limit) == ROAD_TYPES[rc]["limit"] and int(s.lanes) == ROAD_TYPES[rc]["lanes"]:
        _, p, _, _ = core.score_all(23, "heavy_rain", 1, 7)
        w = C.post("/api/whatif", json={**seg, "hour": 23, "weather": "heavy_rain", "weekend": 1, "month": 7}).get_json()
        assert abs(w["risk"] - round(float(p[0]), 4)) < 2e-3


def test_patrol_deployment_is_optimal():
    """Exact max-coverage: searched every placement; optimum >= greedy >= (1-1/e) optimum >= random baseline,
    and a brute-force check with an independent coverage computation agrees for 2 units."""
    from math import comb
    _, p, _, harm = core.score_all(23, "heavy_rain", 1, 7)
    r = core.patrol_plan(harm, 3, 2)
    assert r["searched"] == comb(r["candidates"], 3) and len(r["units"]) == 3
    assert r["optimum_pct"] >= r["greedy_pct"] >= (1 - 1 / np.e) * r["optimum_pct"] and r["optimum_pct"] > r["random_pct"]
    r2 = core.patrol_plan(harm, 2, 2); nodes = sorted(core.ADJ); tt = (core.SEGS.length_m / (core.SEGS.speed_limit / 3.6)).values
    D = {n: core._travel_s_from(n) for n in nodes}
    reach = lambda n, i: min(D[n].get(core.SEGS.u[i], 1e9), D[n].get(core.SEGS.v[i], 1e9)) + tt[i] / 2 <= 120
    best = max(sum(harm[i] for i in range(len(harm)) if reach(a, i) or reach(b, i)) for a in nodes for b in nodes if a < b)
    assert abs(100 * best / harm.sum() - r2["optimum_pct"]) < .1
    d = C.get(f"/api/patrol?k=3&minutes=2&{Q}").get_json()
    assert d["high_covered"] <= d["high_total"] and len(d["units"]) == 3


def test_scan_real_roads_live_and_snapshot_fallback():
    """'AI-scan roads in view': OSM ways -> ~400 m pieces -> model. Uses fake Overpass data (no internet), then the
    saved-snapshot fallback when Overpass is down, then a clear error outside the snapshot."""
    import osm, json as _j, tempfile
    way = lambda nodes, pts, hw, lit=None: dict(nodes=nodes, tags={"highway": hw, "name": f"Test {hw}", **({"lit": lit} if lit else {})},
                                               geometry=[dict(lat=a, lon=b) for a, b in pts])
    pts1 = [(28.460 + .0009 * i, 77.510 + .0004 * (i % 3)) for i in range(12)]          # wiggly ~1.2 km
    pts2 = [(28.4645, 77.505 + .001 * i) for i in range(10)]                             # straight, crosses way 1
    ways = [way(list(range(1, 13)), pts1, "primary", "no"), way([100 + i for i in range(10)][:5] + [6] + [200 + i for i in range(4)], pts2, "residential")]
    real_live, real_snap, osm._SCAN_CACHE = osm._overpass_live, osm.SNAPSHOT, {}
    try:
        osm._overpass_live = lambda *a, **k: ways
        d = C.get(f"/api/scan?s=28.45&w=77.50&n=28.48&e=77.53&{Q}").get_json()
        assert d["data"] == "live" and len(d["pieces"]) >= 3 and sum(d["counts"].values()) == len(d["pieces"])
        assert d["lit_measured"] >= 1 and all(0 <= c["risk"] <= 1 for c in d["pieces"])
        def down(*a, **k): raise OSError("overpass down")
        osm._overpass_live, osm._SCAN_CACHE = down, {}
        with tempfile.TemporaryDirectory() as tmp:
            osm.SNAPSHOT = tmp + "/snap.json"; _j.dump(dict(saved="2026-12-07", ways=ways), open(osm.SNAPSHOT, "w"))
            d = C.get(f"/api/scan?s=28.45&w=77.50&n=28.48&e=77.53&{Q}").get_json()
            assert "snapshot" in d["data"] and len(d["pieces"]) >= 3
            r = C.get(f"/api/scan?s=12.9&w=77.5&n=12.95&e=77.55&{Q}")                  # Bengaluru: not in snapshot
            assert r.status_code == 503 and "internet" in r.get_json()["error"]
        assert C.get(f"/api/scan?s=28.3&w=77.3&n=28.6&e=77.7&{Q}").status_code == 400      # too large
    finally:
        osm._overpass_live, osm.SNAPSHOT, osm._SCAN_CACHE = real_live, real_snap, {}


def test_ask_road_ai_hinglish_parser():
    """'Ask Road AI' rule-based parser: Roman Hinglish + English commands -> settings + action."""
    import nlu
    P = lambda t: nlu.parse(t, set(range(30)))
    a = P("raat 11 baje tez baarish mein Pari Chowk se Bennett ka safe rasta")
    assert (a["hour"], a["weather"], a["src"], a["dst"], a["mode"], a["action"]) == (23, "heavy_rain", 6, 23, "safest", "route")
    b = P("from pari chowk to bennett university at 9 pm in rain on sunday fastest")
    assert (b["hour"], b["weather"], b["weekend"], b["mode"]) == (21, "rain", 1, "fastest")
    assert P("subah 7 baje kohre mein Bennett jaana hai")[ "hour"] == 7 and P("kohra")["weather"] == "fog"
    assert P("sabse khatarnak sadak kaunsi hai")["action"] == "blackspot" and P("police kahan khadi karein")["action"] == "patrol"
    assert P("drive shuru karo")["action"] == "drive" and P("agle 24 ghante ka forecast")["action"] == "forecast"
    assert (P("12 am")["hour"], P("12 pm")["hour"], P("raat 2 baje")["hour"], P("shaam 7 baje")["hour"]) == (0, 12, 2, 19)
    assert P("kuch bhi random")["action"] is None
    r = C.post("/api/ask", json={"text": "23:00 heavy rain weekend"}).get_json()
    assert (r["hour"], r["weather"], r["weekend"], r["action"]) == (23, "heavy_rain", 1, "conditions") and "no LLM" in r["parser"]


def test_frontend_widgets_present():
    """The UI pieces the demo relies on are served: danger list, forecast card, driving HUD, trip scorecard."""
    html = C.get("/").get_data(as_text=True)
    js = C.get("/static/app.js").get_data(as_text=True)
    for el in ('id="danger"', 'id="fcCard"', 'id="hud"', 'id="trip"', 'id="mchip"', 'id="audit"', 'id="camBox"', 'id="patrolCard"', 'id="askForm"', 'id="intro"'):
        assert el in html, el
    for fn in ("function drawDanger", "function faceAhead", "function renderHud", "function endTrip", "function loadForecast", "function auditReport", "function camFrame", "function pgRun", "function deployPatrol", "function runScan", "function askRun"):
        assert fn in js, fn


def test_behavior_classes():
    d = core.behavior(dict(speed_std=3.4, over_limit_pct=6, lane_dev_std=.45, harsh_brakes=1, harsh_accel=0,
                           steer_corr_per_min=14, steer_entropy=.62, perclos=.25, yawns_per_min=1.3))
    assert d["state"] == "drowsy"


def _fake_osrm_route(waypoints, kmh, name):
    """Small stand-in for an OSRM response (no internet needed in tests)."""
    import numpy as np
    coords = []
    for a, b in zip(waypoints, waypoints[1:]):
        coords += [[a[1] + (b[1] - a[1]) * t, a[0] + (b[0] - a[0]) * t] for t in np.linspace(0, 1, 20)[:-1]]
    coords.append([waypoints[-1][1], waypoints[-1][0]])
    seg = [core.haversine_m((p[1], p[0]), (q[1], q[0])) for p, q in zip(coords, coords[1:])]
    return {"geometry": {"coordinates": coords}, "distance": sum(seg), "duration": sum(seg) / (kmh / 3.6),
            "legs": [{"steps": [{"distance": sum(seg), "name": name, "intersections": [{"location": c} for c in coords[::8]]}],
                      "annotation": {"speed": [kmh / 3.6] * len(seg)}}]}


def test_real_road_scoring():
    A, B = (28.465258, 77.510928), (28.4497, 77.5843)
    r1 = _fake_osrm_route([A, (28.46, 77.55), B], 60, "Expressway")
    r2 = _fake_osrm_route([A, (28.47, 77.54), (28.455, 77.57), B], 30, "Sector Road")
    res = core.score_osm_routes([r1, r2], 23, "heavy_rain", 1, 7)
    assert res["alternatives"] == 2 and res["fastest"]["segments"]
    assert all(0 <= s["risk"] <= 1 for s in res["safest"]["segments"])
    assert res["safest"]["avg_index"] <= res["fastest"]["avg_index"]


def test_real_data_pipeline_on_fake_stats19():
    """Runs real_data.py end-to-end on a FAKE file with official STATS19 column names (outputs go to a temp folder)."""
    import tempfile, json as _j
    import real_data
    from fake_stats19 import make
    with tempfile.TemporaryDirectory() as d:
        for old in (False, True):                       # 2024 'collision_*' names and older 'accident_*' names
            f = make(os.path.join(d, f"fake{old}.csv"), 4000, 1, old_names=old)
            real_data.main(["--file", f, "--data-dir", d, "--model-dir", d, "--report-dir", d])
            m = _j.load(open(os.path.join(d, "real_metrics.json")))
            assert m["rows"] == 4000 and 0 <= m["severity"]["macro_f1"] <= 1 and len(m["patterns"]["by_hour"]["fatal"]) == 24


def test_api_endpoints():
    for u in ["/api/health", "/api/config", f"/api/segments?{Q}", f"/api/segment/3?{Q}", f"/api/route?from=6&to=23&{Q}",
              f"/api/dashboard?{Q}", "/api/budget?amount_lakh=30", "/api/hotspots", "/api/analytics", "/api/model",
              "/api/stats", f"/api/export.csv?{Q}", "/api/real"]:
        assert C.get(u).status_code == 200, u
    r = C.post("/api/alert", json=dict(segment_id=3, hour=23, weather="heavy_rain", weekend=1, month=7, distance_m=150,
                                       speed_kmh=70, behavior={"normal": .1, "drowsy": .85, "aggressive": .05}, lang="hi"))
    assert r.status_code == 200 and "level" in r.get_json()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t(); print(f"PASS  {t.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
