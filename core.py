"""Risk engine: scoring, explanations (Shapley), severity, physics-based alerts, routing,
cost-aware fix ranking, budget optimisation, hotspot clustering and analytics."""
import json, math, os, subprocess, sys, warnings
from functools import lru_cache
import numpy as np, pandas as pd, joblib, sklearn
from config import *
from features import add_time_features, apply_fixes, CalibratedModel   # CalibratedModel needed for unpickling
from network import build_graph, dijkstra

warnings.filterwarnings("ignore")
METRICS_PATH = os.path.join(REPORT_DIR, "metrics.json")


def _ensure_models():
    """Train automatically if models are missing or were trained with another scikit-learn version."""
    need = not os.path.exists(METRICS_PATH) or not os.path.exists(os.path.join(MODEL_DIR, "road_risk.joblib"))
    if not need:
        with open(METRICS_PATH) as f: need = json.load(f).get("sklearn_version") != sklearn.__version__
    if need:
        print("[setup] training models for this machine (about 30-60 s, only once) ...", flush=True)
        subprocess.run([sys.executable, os.path.join(BASE_DIR, "train_models.py")], cwd=BASE_DIR, check=True)


_ensure_models()
ROAD = joblib.load(os.path.join(MODEL_DIR, "road_risk.joblib"))
SEV = joblib.load(os.path.join(MODEL_DIR, "severity.joblib"))
BEH = joblib.load(os.path.join(MODEL_DIR, "behavior.joblib"))
ANOM = joblib.load(os.path.join(MODEL_DIR, "anomaly.joblib"))
with open(METRICS_PATH) as f: METRICS = json.load(f)
RM = METRICS["road"]
ALERT_THR, HIGH_THR, QUANT = RM["alert_threshold"], RM["high_threshold"], np.array(RM["quantiles"])
REF = pd.DataFrame([RM["reference"]])[FEATURES]

SEGS = pd.read_csv(os.path.join(DATA_DIR, "segments.csv"))
SEGS["geom"] = SEGS.geometry.apply(json.loads)
NODES = pd.read_csv(os.path.join(DATA_DIR, "nodes.csv"))
ACC = pd.read_csv(os.path.join(DATA_DIR, "accidents.csv"))
SEG_BY_ID = {int(r.id): i for i, r in enumerate(SEGS.itertuples())}
ADJ = build_graph(SEGS)
# REAL public data: if `python real_data.py` has been run, use the severity model trained on UK STATS19 crashes
REAL, SEV_SOURCE = None, "synthetic"
_real_json, _real_model = os.path.join(REPORT_DIR, "real_metrics.json"), os.path.join(MODEL_DIR, "severity_real.joblib")
if os.path.exists(_real_json) and os.path.exists(_real_model):
    with open(_real_json) as f: REAL = json.load(f)
    if REAL.get("sklearn_version") == sklearn.__version__:
        SEV, SEV_SOURCE = joblib.load(_real_model), "real"
    else:
        print("[real data] scikit-learn version changed - run `python real_data.py` again to use the real severity model")
SEV_IDX = [list(SEV.classes_).index(c) for c in SEVERITIES]
BEH_IDX = [list(BEH.classes_).index(c) for c in BEH_CLASSES]


# ---------------------------------------------------------------- scoring
def ctx_features(rows, hour, weather, weekend, month, fixes=None):
    seg = apply_fixes(rows, fixes) if fixes else rows.reset_index(drop=True)
    return add_time_features(seg, hour, weather, weekend, month)


def risk_index(p):
    """Calibrated probability -> 0..100 percentile against the 2023 validation distribution."""
    return np.interp(p, QUANT, np.linspace(0, 100, len(QUANT)))


def band(p):
    return "high" if p >= HIGH_THR else "medium" if p >= ALERT_THR else "low"


def score_all(hour, weather, weekend, month, fixes_map=None, report_w=None):
    """Probability, risk index and band for every segment under the given conditions."""
    fixes = [fixes_map.get(int(i), []) for i in SEGS.id] if fixes_map else None
    X = ctx_features(SEGS, hour, weather, weekend, month, fixes)
    p = np.minimum(ROAD.predict_proba(X)[:, 1], .99)
    if report_w is not None:   # community reports: +1.5 % absolute per (decayed) report, max +6 %
        p = np.clip(p + np.minimum(.06, .015 * np.array([report_w.get(int(i), 0) for i in SEGS.id])), 0, 1)
    sev = SEV.predict_proba(X)[:, SEV_IDX]
    harm = p * (sev @ np.array([SEVERITY_WEIGHT[c] for c in SEVERITIES]))
    return X, p, sev, harm


def quick_reasons(X, top=3):
    """Fast per-segment explanation: replace each feature group by the reference value and see how much risk drops."""
    n, groups = len(X), list(EXPLAIN_GROUPS.items())
    base = ROAD.raw(X)
    stack = []
    for _, cols in groups:
        Xg = X.copy(); Xg[cols] = REF[cols].values[0]; stack.append(Xg)
    drops = (base[None, :] - ROAD.raw(pd.concat(stack, ignore_index=True)).reshape(len(groups), n))
    out = []
    for j in range(n):
        order = np.argsort(-drops[:, j])
        out.append([groups[i][0] for i in order[:top] if drops[i, j] > .01])
    return out


def shapley(x_row):
    """EXACT Shapley values over the 12 feature groups (4096 coalitions, one batched prediction).
    Baseline = a typical segment at a typical time. Values are in points of model probability."""
    names, groups = list(EXPLAIN_GROUPS), list(EXPLAIN_GROUPS.values())
    M = len(groups); masks = np.arange(2 ** M)
    on = ((masks[:, None] >> np.arange(M)) & 1).astype(bool)                       # coalition membership
    Xc = pd.DataFrame(np.repeat(REF.values, len(masks), axis=0), columns=FEATURES)
    for g, cols in enumerate(groups):
        idx = np.where(on[:, g])[0]
        Xc.loc[idx, cols] = x_row[cols].values[0]
    v = ROAD.raw(Xc)
    size = on.sum(1)
    w = np.array([math.factorial(s) * math.factorial(M - s - 1) / math.factorial(M) for s in range(M)])
    phi = np.zeros(M)
    for g in range(M):
        without = ~on[:, g]
        S = masks[without]; Sg = S | (1 << g)
        phi[g] = np.sum(w[size[S]] * (v[Sg] - v[S]))
    return dict(base=float(v[0]), prediction=float(v[-1]),
                values=sorted([dict(factor=n, value=round(float(p), 4)) for n, p in zip(names, phi)], key=lambda d: -abs(d["value"])))


def profile_24h(i, weather, weekend, month, fixes=None):
    rows = SEGS.iloc[[i] * 24]
    X = ctx_features(rows, np.arange(24), weather, weekend, month, [fixes] * 24 if fixes else None)
    return [round(float(v), 4) for v in ROAD.predict_proba(X)[:, 1]]


# ---------------------------------------------------------------- physics
def stopping_distance(v_kmh, weather, impaired=False):
    v = v_kmh / 3.6
    return v * REACTION_S["impaired" if impaired else "alert"] + v * v / (2 * FRICTION[weather] * G)


def sight_distance(seg, weather, hour):
    d = SIGHT_BASE_M * (1 - .65 * seg["curvature"])
    d *= {"clear": 1, "rain": .75, "heavy_rain": .5, "fog": .3}[weather]
    if (hour >= 19 or hour <= 5) and seg["poor_light"]: d *= .6
    return max(35.0, d)


def advisory_speed(seg, weather, hour, impaired=False):
    """Max speed (km/h) at which the driver can stop within the visible distance, capped by the limit."""
    t, a = REACTION_S["impaired" if impaired else "alert"], FRICTION[weather] * G
    D = sight_distance(seg, weather, hour)
    v = (-t + math.sqrt(t * t + 2 * D / a)) * a                   # solve v*t + v^2/(2a) = D
    return int(min(seg["speed_limit"], v * 3.6) // 5 * 5)


def lookahead_m(v_kmh, weather, impaired=False):
    return max(stopping_distance(v_kmh, weather, impaired) * 1.5 + 40, v_kmh / 3.6 * LOOKAHEAD_MIN_S)


# ---------------------------------------------------------------- driver behaviour + alert fusion
def behavior(feats):
    x = pd.DataFrame([{k: float(feats.get(k, 0)) for k in BEHAVIOR_FEATURES}])
    pr = BEH.predict_proba(x)[0][BEH_IDX]
    an = float(ANOM.score_samples(x)[0])
    probs = dict(zip(BEH_CLASSES, [round(float(v), 3) for v in pr]))
    return dict(probs=probs, state=max(probs, key=probs.get),
                anomaly=bool(an < METRICS["behavior"]["anomaly_threshold"]), anomaly_score=round(an, 3))


def fuse_alert(p_road, beh_probs, anomaly, speed, adv):
    impaired = beh_probs.get("drowsy", 0) >= BEH_ALERT or beh_probs.get("aggressive", 0) >= BEH_ALERT or anomaly
    over = speed > adv + 5
    b = band(p_road)
    if b == "high" and impaired: return "critical"
    if b == "high" or (b == "medium" and (impaired or over)): return "high"
    if b == "medium" or impaired or over: return "caution"
    return "none"


MSG = {
    "en": {"critical": "Danger! High risk stretch in {d} metres{why}, and your driving shows {state}. Please slow to {adv} and pull over to rest.",
           "high": "High risk stretch in {d} metres{why}. Slow down to {adv} kilometres per hour.",
           "caution": "Caution. Risky stretch in {d} metres{why}. Advised speed {adv}.",
           "state": {"drowsy": "signs of drowsiness", "aggressive": "aggressive driving", "normal": "erratic patterns"}},
    "hi": {"critical": "खतरा! {d} मीटर आगे बहुत खतरनाक रास्ता है{why}, और आपकी ड्राइविंग में {state} दिख रहा है। कृपया गति {adv} करें और रुककर आराम करें।",
           "high": "{d} मीटर आगे खतरनाक रास्ता है{why}। गति {adv} किलोमीटर प्रति घंटा करें।",
           "caution": "सावधान। {d} मीटर आगे जोखिम वाला रास्ता{why}। सलाह दी गई गति {adv}।",
           "state": {"drowsy": "नींद के लक्षण", "aggressive": "तेज़ और आक्रामक ड्राइविंग", "normal": "असामान्य पैटर्न"}},
}
HI_REASON = {"sharp curve": "तीखा मोड़", "poor street lighting": "कम रोशनी", "busy junctions": "भीड़ वाला चौराहा",
             "high-speed road class": "तेज़ रफ़्तार सड़क", "no median divider": "डिवाइडर नहीं", "potholes / bad surface": "गड्ढे",
             "pedestrians / school": "पैदल यात्री / स्कूल", "heavy traffic volume": "भारी ट्रैफ़िक", "history of accidents": "पुराने हादसे",
             "time of day": "समय", "weekend / monsoon": "वीकेंड / मानसून", "weather": "मौसम"}


def alert_message(level, lang, d, reasons, state, adv, name):
    if level == "none": return ""
    L = MSG[lang]
    rs = [HI_REASON.get(r, r) for r in reasons] if lang == "hi" else reasons
    why = (" (" + ", ".join(rs[:2]) + ")") if rs else ""
    return L[level].format(d=int(d), why=why, adv=adv, state=L["state"].get(state, ""))


# ---------------------------------------------------------------- routing
def route(src, dst, mode, p):
    """mode 'fastest' = travel time; 'safest' = travel time x (1 + 6 x expected harm)."""
    tt = (SEGS.length_m / (SEGS.speed_limit * .75 / 3.6)).values               # seconds at 75 % of limit
    def w(sid):
        i = SEG_BY_ID[sid]
        return tt[i] if mode == "fastest" else tt[i] * (1 + 25 * p[i] ** 1.5)
    path = dijkstra(ADJ, src, dst, w)
    if path is None: return None
    coords, segs_out = [], []
    for sid, frm in path:
        i = SEG_BY_ID[sid]; g = SEGS.geom[i]
        g = g if SEGS.u[i] == frm else g[::-1]
        start = sum(SEGS.length_m[SEG_BY_ID[s]] for s, _ in path[:len(segs_out)])
        segs_out.append(dict(id=int(sid), start_m=round(start), length_m=int(SEGS.length_m[i])))
        coords += g if not coords else g[1:]
    ids = [s["id"] for s in segs_out]; idx = [SEG_BY_ID[s] for s in ids]
    L = SEGS.length_m.values[idx]
    return dict(mode=mode, coords=coords, segments=segs_out, km=round(L.sum() / 1000, 2),
                minutes=round(tt[idx].sum() / 60, 1), avg_risk=round(float(np.average(p[idx], weights=L)), 4),
                avg_index=round(float(np.average(risk_index(p[idx]), weights=L)), 1),
                high_stretches=int(sum(band(p[i]) == "high" for i in idx)))


def danger_zones(segments):
    """Danger points of a route = its HIGH-band stretches (the only places the driver app speaks).
    segments: route-ordered dicts with id, start_m, length_m, band, risk. Back-to-back HIGH stretches merge
    into one zone, so the driver hears one voice alert per dangerous zone, not one per stretch."""
    zones, last = [], None
    for k, s in enumerate(segments):
        if s["band"] != "high": continue
        end = s["start_m"] + s["length_m"]
        if zones and last == k - 1:
            z = zones[-1]; z["seg_ids"].append(s["id"]); z["end_m"] = end; z["peak_risk"] = max(z["peak_risk"], s["risk"])
        else:
            zones.append(dict(n=len(zones) + 1, seg_ids=[s["id"]], start_m=s["start_m"], end_m=end, peak_risk=s["risk"]))
        last = k
    return zones


# ---------------------------------------------------------------- interventions
WX_MIX = {"clear": .72, "rain": .14, "heavy_rain": .05, "fog": .09}


_HARM = {}
_H, _W, _WE = [a.ravel() for a in np.meshgrid(np.arange(24), np.arange(4), [0, 1], indexing="ij")]
_GRID_WT = np.array([WX_MIX[WEATHERS[k]] for k in _W]) * np.where(_WE == 1, 2 / 7, 5 / 7) / 24
_SEVW = np.array([SEVERITY_WEIGHT[c] for c in SEVERITIES])


def harm_many(keys):
    """Expected harm for many (segment_index, fixes) configs in ONE batched prediction.
    Harm = average over 24 h x 4 weathers x weekday/weekend of P(accident) x severity-weighted outcome."""
    todo = [k for k in dict.fromkeys(keys) if k not in _HARM]
    if todo:
        seg_rows = pd.concat([apply_fixes(SEGS.iloc[[i]], [list(f)]) for i, f in todo], ignore_index=True)
        rows = seg_rows.loc[seg_rows.index.repeat(len(_H))]
        n = len(todo)
        X = add_time_features(rows, np.tile(_H, n), np.tile(np.array(WEATHERS, dtype=object)[_W], n), np.tile(_WE, n), 7)
        p = ROAD.predict_proba(X)[:, 1]
        sev = SEV.predict_proba(X)[:, SEV_IDX] @ _SEVW
        h = (p * sev).reshape(n, len(_H)) @ _GRID_WT
        for k, v in zip(todo, h): _HARM[k] = float(v)
    return [_HARM[k] for k in keys]


def expected_harm(i, fixes=()):
    return harm_many([(i, tuple(sorted(fixes)))])[0]


def applicable(i, k):
    need = FIXES[k].get("needs")
    return not need or SEGS.iloc[i][need] > 0


def rank_fixes(i, applied=()):
    applied = tuple(sorted(applied))
    keys = [k for k in FIXES if k not in applied and applicable(i, k)]
    vals = harm_many([(i, applied)] + [(i, tuple(sorted(applied + (k,)))) for k in keys])
    base, out = vals[0], []
    for k, after in zip(keys, vals[1:]):
        gain = base - after; fx = FIXES[k]
        if gain > base * .02:
            out.append(dict(key=k, label=fx["label"], cost=fx["cost"], harm_cut_pct=round(100 * gain / base, 1),
                            gain=gain, per_lakh=round(1000 * gain / (fx["cost"] / 1e5), 3)))
    return sorted(out, key=lambda d: -d["per_lakh"])


def counterfactual(i, hour, weather, weekend, month, applied=(), report_w=0.0):
    """Counterfactual explanation: the CHEAPEST set of fixes that moves this stretch to the LOW band under the
    given conditions. Exhaustive search over every subset of applicable fixes (<= 2^9 = 512), one batched prediction.
    Falls back to the cheapest way to leave HIGH, then to the lowest risk any combination reaches."""
    from itertools import combinations
    applied = list(applied)
    keys = [k for k in FIXES if k not in applied and applicable(i, k)]
    subsets = [c for r in range(len(keys) + 1) for c in combinations(keys, r)]
    rows = apply_fixes(SEGS.iloc[[i] * len(subsets)], [applied + list(c) for c in subsets])
    X = add_time_features(rows, hour, weather, weekend, month)
    p = np.clip(np.minimum(ROAD.predict_proba(X)[:, 1], .99) + min(.06, .015 * report_w), 0, 1)
    cost = np.array([sum(FIXES[k]["cost"] for k in c) for c in subsets])

    def cheapest(thr):
        ok = np.where(p < thr)[0]
        return int(min(ok, key=lambda j: (cost[j], p[j]))) if len(ok) else None
    target, j = "low", cheapest(ALERT_THR)
    if j is None and band(p[0]) == "high": target, j = "medium", cheapest(HIGH_THR)
    if j is None: target, j = "lowest reachable", int(np.argmin(p))
    pr = lambda v: round(float(v), 4)
    return dict(before=pr(p[0]), before_band=band(p[0]), before_index=round(float(risk_index(p[0])), 1),
                target=target, fixes=[dict(key=k, label=FIXES[k]["label"], cost=FIXES[k]["cost"]) for k in subsets[j]],
                cost=int(cost[j]), after=pr(p[j]), after_band=band(p[j]), after_index=round(float(risk_index(p[j])), 1),
                searched=len(subsets), candidates=len(keys))


def warm_cache(fixes_map):
    """Pre-compute every segment's harm with and without each single fix (one big batch)."""
    keys = []
    for i in range(len(SEGS)):
        ap = tuple(sorted(fixes_map.get(int(SEGS.id[i]), [])))
        keys.append((i, ap)); keys += [(i, tuple(sorted(ap + (k,)))) for k in FIXES if k not in ap and applicable(i, k)]
    harm_many(keys)


def _travel_s_from(src):
    """Patrol travel time (s) from a junction to every junction, driving at the speed limit."""
    import heapq
    tt = (SEGS.length_m / (SEGS.speed_limit / 3.6)).values
    dist, pq = {src: 0.0}, [(0.0, src)]
    while pq:
        d, n = heapq.heappop(pq)
        if d > dist.get(n, math.inf): continue
        for m, sid in ADJ.get(n, []):
            nd = d + tt[SEG_BY_ID[sid]]
            if nd < dist.get(m, math.inf): dist[m] = nd; heapq.heappush(pq, (nd, m))
    return dist


def patrol_plan(harm, k=4, minutes=5.0):
    """Where to park k patrol / ambulance units so the most expected harm is reachable within `minutes`.
    Maximum-coverage problem. Greedy gives a (1 - 1/e) guarantee; the network is small, so we ALSO search every
    placement exactly and deploy the true optimum (and report how close greedy came)."""
    from itertools import combinations, islice
    nodes = sorted(ADJ); T = minutes * 60
    tt = (SEGS.length_m / (SEGS.speed_limit / 3.6)).values
    D = {n: _travel_s_from(n) for n in nodes}
    cov = np.array([[min(D[n].get(u, math.inf), D[n].get(v, math.inf)) + tt[i] / 2 <= T
                     for i, (u, v) in enumerate(zip(SEGS.u, SEGS.v))] for n in nodes])      # node x segment
    h = np.asarray(harm, float); total = h.sum()
    # greedy
    got, chosen = np.zeros(len(h), bool), []
    for _ in range(k):
        gains = ((cov & ~got) * h).sum(1); j = int(np.argmax(gains)); chosen.append(j); got |= cov[j]
    greedy = float(h[got].sum())
    # exact: every placement of k units (bitmask OR, chunked)
    bits = (cov.astype(np.uint64) << np.arange(len(h), dtype=np.uint64)).sum(1).astype(np.uint64)
    best, best_set, searched = -1.0, None, 0
    combos = combinations(range(len(nodes)), k)
    while True:
        chunk = np.array(list(islice(combos, 200000)), dtype=np.int64)
        if not len(chunk): break
        m = np.bitwise_or.reduce(bits[chunk], axis=1)
        val = (((m[:, None] >> np.arange(len(h), dtype=np.uint64)) & np.uint64(1)).astype(np.float64)) @ h
        j = int(np.argmax(val)); searched += len(chunk)
        if val[j] > best: best, best_set = float(val[j]), [int(x) for x in chunk[j]]
    # random placement baseline (what "park them anywhere" achieves on average)
    rng = np.random.default_rng(0)
    rnd = np.mean([h[cov[rng.choice(len(nodes), k, replace=False)].any(0)].sum() for _ in range(400)])
    units, seen = [], np.zeros(len(h), bool)
    for j in sorted(best_set, key=lambda j: -(cov[j] * h).sum()):
        n = nodes[j]; nd = NODES.set_index("id").loc[n]; new = cov[j] & ~seen; seen |= cov[j]
        units.append(dict(node=int(n), name=str(nd["name"]), lat=float(nd.lat), lon=float(nd.lon),
                          covers=[int(SEGS.id[i]) for i in np.where(cov[j])[0]], new_harm_pct=round(100 * float(h[new].sum()) / total, 1)))
    covered = cov[best_set].any(0)
    return dict(k=k, minutes=minutes, units=units, covered_ids=[int(SEGS.id[i]) for i in np.where(covered)[0]],
                optimum_pct=round(100 * best / total, 1), greedy_pct=round(100 * greedy / total, 1),
                greedy_vs_optimum=round(100 * greedy / best, 1) if best > 0 else 100.0,
                random_pct=round(100 * float(rnd) / total, 1), searched=searched, candidates=len(nodes))


def optimise_budget(budget_inr, fixes_map, top_n=20):
    """0/1 knapsack (dynamic programming, Rs 10k units) over the best fixes of the riskiest segments.
    Assumes fixes on different segments are independent; at most 2 fixes per segment considered."""
    warm_cache(fixes_map)
    harms = [(expected_harm(i, tuple(sorted(fixes_map.get(int(SEGS.id[i]), [])))), i) for i in range(len(SEGS))]
    items = []
    for _, i in sorted(harms, reverse=True)[:top_n]:
        for f in rank_fixes(i, fixes_map.get(int(SEGS.id[i]), []))[:2]:
            items.append(dict(segment_id=int(SEGS.id[i]), segment=SEGS.name[i], **f))
    W = int(budget_inr // 10000); n = len(items)
    cost = [max(1, int(round(it["cost"] / 10000))) for it in items]
    dp = np.zeros((n + 1, W + 1)); keep = np.zeros((n + 1, W + 1), dtype=bool)
    for k in range(1, n + 1):
        c, g = cost[k - 1], items[k - 1]["gain"]
        dp[k] = dp[k - 1]
        if c <= W:
            cand = dp[k - 1, :W + 1 - c] + g
            better = cand > dp[k, c:]
            dp[k, c:][better] = cand[better]; keep[k, c:][better] = True
    chosen, w = [], W
    for k in range(n, 0, -1):
        if keep[k, w]: chosen.append(items[k - 1]); w -= cost[k - 1]
    total = sum(h for h, _ in harms)
    gain = sum(c["gain"] for c in chosen)
    for c in chosen: c.pop("gain", None)
    return dict(plan=chosen[::-1], spent=int(sum(c["cost"] for c in chosen)), budget=int(budget_inr),
                network_harm_cut_pct=round(100 * gain / total, 1), candidates=n)


# ---------------------------------------------------------------- hotspots + analytics
@lru_cache(maxsize=1)
def hotspots():
    """DBSCAN (haversine, eps 40 m) on serious + fatal crashes; clusters longer than ~350 m are split with
    K-Means so each hotspot is a compact, fixable stretch (like the 500 m MoRTH black-spot unit)."""
    from sklearn.cluster import DBSCAN, KMeans
    pts = ACC[ACC.severity.isin(["serious", "fatal"])].reset_index(drop=True)
    X = np.radians(pts[["lat", "lon"]].values)
    lab = DBSCAN(eps=40 / 6371000, min_samples=30, metric="haversine", algorithm="ball_tree").fit_predict(X)
    groups = []
    for c in sorted(set(lab) - {-1}):
        g = pts[lab == c]
        ext = haversine_m((g.lat.min(), g.lon.min()), (g.lat.max(), g.lon.max()))
        k = int(min(6, max(1, ext // 350 + 1)))
        if k == 1: groups.append(g); continue
        sub = KMeans(k, n_init=5, random_state=0).fit_predict(g[["lat", "lon"]].values)
        groups += [g[sub == j] for j in range(k)]
    out = []
    for g in groups:
        if len(g) < 30: continue
        c = (g.lat.mean(), g.lon.mean())
        r = float(np.percentile([haversine_m(c, q) for q in zip(g.lat, g.lon)], 80))
        out.append(dict(lat=round(c[0], 6), lon=round(c[1], 6), n=int(len(g)), fatal=int((g.severity == "fatal").sum()),
                        peak_hour=int(g.hour.mode()[0]), top_weather=WEATHER_LABEL[g.weather.mode()[0]],
                        night_share=round(float(((g.hour >= 22) | (g.hour <= 5)).mean()), 2), radius_m=int(max(50, r)),
                        segment=SEGS.name[SEG_BY_ID[int(g.segment_id.mode()[0])]]))
    out.sort(key=lambda d: -(d["fatal"] * 15 + d["n"]))
    for k, d in enumerate(out): d["rank"] = k + 1
    return out[:15]


@lru_cache(maxsize=1)
def analytics():
    a = ACC.copy()
    dt = pd.to_datetime(a.ts)
    a["dow"] = dt.dt.dayofweek
    sev_by = lambda col, idx: {s: [int(v) for v in a[a.severity == s].groupby(col).size().reindex(idx, fill_value=0)] for s in SEVERITIES}
    by_type = a.merge(SEGS[["id", "road_type", "length_m"]], left_on="segment_id", right_on="id")
    km = SEGS.groupby("road_type").length_m.sum() / 1000
    rt = (by_type.groupby("road_type").size() / km).round(1)
    return dict(
        total=int(len(a)), fatal=int((a.severity == "fatal").sum()), serious=int((a.severity == "serious").sum()),
        years=sorted(int(y) for y in a.year.unique()),
        by_year={s: [int(v) for v in a[a.severity == s].groupby("year").size()] for s in SEVERITIES},
        by_hour=sev_by("hour", range(24)), by_dow=sev_by("dow", range(7)), by_month=sev_by("month", range(1, 13)),
        by_weather={WEATHER_LABEL[w]: int((a.weather == w).sum()) for w in WEATHERS},
        per_km_by_type={k: float(v) for k, v in rt.items()},
        heat=a[["lat", "lon"]].round(5).values.tolist(),
    )


# ---------------------------------------------------------------- real roads ("Any place" mode)
CLASS_MEANS = {t: g[SEG_FEATURES].mean().to_dict() for t, g in SEGS.groupby("road_type")}


def score_attrs(attr_list, hour, weather, weekend, month):
    """Score arbitrary road stretches (dicts of SEG_FEATURES) - used for real OpenStreetMap routes."""
    X = add_time_features(pd.DataFrame(attr_list), hour, weather, weekend, month)
    return X, np.minimum(ROAD.predict_proba(X)[:, 1], .99)


def score_osm_routes(routes, hour, weather, weekend, month):
    import osm
    out = []
    for r_i, r in enumerate(routes):
        chunks, pts = osm.chunk_route(r, CLASS_MEANS)
        if not chunks: continue
        X, p = score_attrs([c["attrs"] for c in chunks], hour, weather, weekend, month)
        reasons = quick_reasons(X)
        L = np.array([c["length_m"] for c in chunks], dtype=float)
        tt = r["duration"] * L / L.sum()
        for k, c in enumerate(chunks):
            c.update(id=f"o{r_i}-{k}", risk=round(float(p[k]), 4), index=round(float(risk_index(p[k])), 1),
                     band=band(p[k]), reasons=reasons[k])
        out.append(dict(coords=[[round(a, 6), round(b, 6)] for a, b in pts], segments=chunks,
                        km=round(r["distance"] / 1000, 2), minutes=round(r["duration"] / 60, 1),
                        avg_risk=round(float(np.average(p, weights=L)), 4), avg_index=round(float(np.average(risk_index(p), weights=L)), 1),
                        high_stretches=int(sum(band(x) == "high" for x in p)),
                        safety_cost=float(np.sum(tt * (1 + 25 * p ** 1.5))), source="OpenStreetMap / OSRM",
                        danger_zones=danger_zones(chunks), caution_stretches=int(sum(band(x) == "medium" for x in p))))
    if not out: raise RuntimeError("route has no geometry")
    fastest = min(out, key=lambda r: r["minutes"]); safest = min(out, key=lambda r: r["safety_cost"])
    if safest["avg_index"] >= fastest["avg_index"] - .5: safest = fastest        # no genuinely safer option
    return dict(fastest={**fastest, "mode": "fastest"}, safest={**safest, "mode": "safest"}, same=fastest is safest,
                alternatives=len(out))


def scan_area(s, w, n, e, hour, weather, weekend, month):
    """Risk for EVERY real road in a map box: Overpass -> ~400 m pieces -> same model."""
    import osm
    if haversine_m((s, w), (n, e)) > 9000: raise ValueError("Area too large: zoom in (max ~6 x 6 km) and scan again.")
    ways, src = osm.overpass_ways(s, w, n, e)
    pieces = osm.scan_pieces(ways, CLASS_MEANS)[:4000]
    if not pieces: return dict(pieces=[], counts=dict(high=0, medium=0, low=0), km=0, data=src, lit_measured=0)
    X, p = score_attrs([c["attrs"] for c in pieces], hour, weather, weekend, month)
    reasons = quick_reasons(X)
    for k, c in enumerate(pieces):
        c.update(risk=round(float(p[k]), 4), index=round(float(risk_index(p[k])), 1), band=band(p[k]), reasons=reasons[k]); c.pop("attrs")
    pieces.sort(key=lambda c: -c["risk"])
    return dict(pieces=pieces, counts={b: sum(c["band"] == b for c in pieces) for b in ("high", "medium", "low")},
                km=round(sum(c["length_m"] for c in pieces) / 1000, 1), data=src, lit_measured=sum("lighting (OSM 'lit' tag)" in c["measured"] for c in pieces))
