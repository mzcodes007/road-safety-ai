"""SYNTHETIC data generator (clearly labelled - replace with iRAD / MoRTH / OSM / UAH-DriveSet later).

Creates:
  data/nodes.csv      junctions of the road network
  data/segments.csv   one row per road segment (edge), with engineering attributes + geometry
  data/samples.csv.gz segment-time exposure samples with accident label + severity (training data)
  data/accidents.csv  the accident events only (lat/lon/time/severity) - used for heatmap, clustering, analytics
The ground-truth risk function contains NON-LINEAR INTERACTIONS (rain x curve, night x poor light ...)
on purpose: real crash data behaves like this, and it is why tree ensembles beat logistic regression.
"""
import json, os
import numpy as np, pandas as pd
from config import *
from network import make_nodes, make_edges, curvature_index, line_length_m
from features import time_flags


def make_network(seed=SEED):
    rng = np.random.default_rng(seed)
    nodes = make_nodes(rng)
    edges = make_edges(nodes, rng)
    deg = {}
    for e in edges:
        deg[e["u"]] = deg.get(e["u"], 0) + 1; deg[e["v"]] = deg.get(e["v"], 0) + 1
    rows = []
    for i, e in enumerate(edges):
        t = e["road_type"]; hw, art = int(t == "highway"), int(t == "arterial")
        busy_node = any(n in (9, 13, 14, 16, 20, 22) for n in (e["u"], e["v"]))     # market / hospital / station...
        rows.append(dict(
            id=i, u=e["u"], v=e["v"], road_type=t,
            name=f"{ {'highway': 'Highway', 'arterial': 'Main Rd', 'local': 'Street'}[t] } {nodes[e['u']]['name']} - {nodes[e['v']]['name']}",
            length_m=round(line_length_m(e["pts"])),
            curvature=round(curvature_index(e["pts"]), 3),
            poor_light=int(rng.random() < {"highway": .45, "arterial": .2, "local": .45}[t]),
            junction_density=round(float(np.clip((deg[e["u"]] + deg[e["v"]] - 2) / 9 + rng.normal(0, .08) + .15 * art, 0, 1)), 3),
            is_highway=hw, is_arterial=art,
            speed_limit=ROAD_TYPES[t]["limit"], lanes=ROAD_TYPES[t]["lanes"],
            school_zone=int(t != "highway" and rng.random() < .18),
            no_median=int(rng.random() < {"highway": .35, "arterial": .5, "local": .9}[t]),
            pothole_index=round(float(rng.beta(2, 5) + (.15 if t == "local" else 0)), 3),
            traffic_volume=round(float(np.clip({"highway": .8, "arterial": .7, "local": .3}[t] + rng.normal(0, .12), 0, 1)), 3),
            ped_density=round(float(np.clip({"highway": .12, "arterial": .55, "local": .45}[t] + .3 * busy_node + rng.normal(0, .1), 0, 1)), 3),
            geometry=json.dumps([[round(p[0], 6), round(p[1], 6)] for p in e["pts"]]),
        ))
    segs = pd.DataFrame(rows)
    # Pre-2021 accident history (drives the hist_density feature, independent of the label years).
    static = (-1.0 + 1.5 * segs.curvature + .6 * segs.poor_light + 1.0 * segs.junction_density + .8 * segs.ped_density
              + .9 * segs.pothole_index + .02 * (segs.speed_limit - 40))
    segs["hist_acc"] = rng.poisson(3 * np.exp(static))
    segs["hist_density"] = (segs.hist_acc / segs.hist_acc.max()).round(3)
    return pd.DataFrame(nodes), segs


def weather_for_month(month, rng):
    p = {"monsoon": [.45, .38, .17, 0.], "winter": [.70, .05, 0., .25], "other": [.88, .08, .01, .03]}
    out = np.empty(len(month), dtype=object)
    for i, m in enumerate(month):
        key = "monsoon" if 6 <= m <= 9 else "winter" if m in (12, 1) else "other"
        out[i] = rng.choice(WEATHERS, p=p[key])
    return out


def true_logit(s, hour, weekend, month, weather, year):
    """Hidden ground-truth risk function used ONLY to simulate labels."""
    night, peak = time_flags(hour)
    rain_any = np.isin(weather, ["rain", "heavy_rain"]).astype(int)
    heavy, fog = (weather == "heavy_rain").astype(int), (weather == "fog").astype(int)
    rain = (weather == "rain").astype(int)
    school_hrs = (((hour >= 7) & (hour <= 9)) | ((hour >= 13) & (hour <= 15))) & (weekend == 0)
    monsoon = ((month >= 6) & (month <= 9)).astype(int)
    fast = (s.speed_limit >= 60) * 1
    return (-7.9 + .8 * s.curvature + 3.5 * np.maximum(0, s.curvature - .45) + .5 * s.poor_light
            + .8 * s.junction_density + .02 * (s.speed_limit - 40) + .5 * s.no_median * fast + .7 * s.pothole_index
            + .8 * s.ped_density + .6 * s.traffic_volume + 1.3 * s.hist_density
            + .5 * night + .35 * peak + .1 * weekend + .15 * monsoon + .35 * rain + .7 * heavy + .5 * fog
            + 1.9 * night * s.poor_light + 2.6 * rain_any * s.curvature + 1.7 * fog * s.is_highway
            + 1.3 * peak * s.junction_density + 1.3 * weekend * night + 1.8 * rain_any * s.pothole_index
            + 1.2 * s.school_zone * school_hrs + .9 * peak * s.ped_density
            - 1.1 * night * (1 - s.poor_light) * (s.speed_limit < 60)          # quiet, lit local roads are safe at night
            + .05 * (year - YEARS[0]))


def make_samples(segs, n_per=2400, seed=11):
    rng = np.random.default_rng(seed)
    start, end = pd.Timestamp(f"{YEARS[0]}-01-01"), pd.Timestamp(f"{YEARS[1]}-12-31 23:00")
    hour_w = np.array([1, .6, .5, .4, .5, .9, 1.6, 2.4, 3, 2.6, 2.2, 2.1, 2.1, 2, 2, 2.2, 2.6, 3, 3, 2.6, 2.1, 1.7, 1.4, 1.1])
    parts = []
    for s in segs.itertuples():
        days = rng.integers(0, (end - start).days + 1, n_per)
        hour = rng.choice(24, n_per, p=hour_w / hour_w.sum())
        ts = start + pd.to_timedelta(days, unit="D") + pd.to_timedelta(hour, unit="h")
        month, year, weekend = ts.month.values, ts.year.values, (ts.dayofweek.values >= 5).astype(int)
        weather = weather_for_month(month, rng)
        p = 1 / (1 + np.exp(-true_logit(s, hour, weekend, month, weather, year)))
        y = (rng.random(n_per) < p).astype(int)
        # severity of the accidents that happened
        night, _ = time_flags(hour)
        heavy, fog = (weather == "heavy_rain").astype(int), (weather == "fog").astype(int)
        z_ser = -1.0 + .03 * (s.speed_limit - 40) + .5 * night + .4 * s.no_median + .6 * s.ped_density + .3 * heavy
        z_fat = (-2.6 + .05 * (s.speed_limit - 40) + .8 * night + .9 * s.no_median * (s.speed_limit >= 60)
                 + .5 * s.ped_density + .5 * heavy + .4 * fog + .4 * s.is_highway)
        ex = np.exp(np.column_stack([np.zeros(n_per), z_ser, z_fat]))
        probs = ex / ex.sum(1, keepdims=True)
        sev = np.array([rng.choice(3, p=pr) for pr in probs])
        df = pd.DataFrame({"segment_id": s.id, "ts": ts.strftime("%Y-%m-%d %H:00"), "hour": hour, "month": month,
                           "year": year, "is_weekend": weekend, "weather": weather, "accident": y,
                           "severity": np.where(y == 1, np.array(SEVERITIES)[sev], "")})
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


def accident_points(samples, segs, seed=5):
    rng = np.random.default_rng(seed)
    acc = samples[samples.accident == 1].copy()
    geo = {s.id: np.array(json.loads(s.geometry)) for s in segs.itertuples()}
    lat, lon = [], []
    for sid in acc.segment_id:
        g = geo[sid]; k = rng.integers(0, len(g) - 1); t = rng.random()
        p = g[k] + (g[k + 1] - g[k]) * t + rng.normal(0, .00012, 2)        # ~13 m GPS noise
        lat.append(round(p[0], 6)); lon.append(round(p[1], 6))
    acc["lat"], acc["lon"] = lat, lon
    return acc[["segment_id", "ts", "hour", "month", "year", "is_weekend", "weather", "severity", "lat", "lon"]]


def make_behavior(n=6000, seed=3):
    """Synthetic stand-in for UAH-DriveSet / NTHU-DDD windows (60 s). 0 normal, 1 drowsy, 2 aggressive."""
    rng = np.random.default_rng(seed)
    y = rng.choice(3, n, p=[.5, .25, .25])
    spec = {  # feature: (normal mean, sd), (drowsy), (aggressive)
        "speed_std":          [(2.2, 1.0), (3.4, 1.6), (5.2, 2.0)],
        "over_limit_pct":     [(4, 4), (6, 6), (32, 14)],
        "lane_dev_std":       [(.17, .07), (.40, .17), (.26, .11)],
        "harsh_brakes":       [(.4, .6), (1.0, .9), (2.6, 1.4)],
        "harsh_accel":        [(.3, .5), (.2, .4), (2.4, 1.3)],
        "steer_corr_per_min": [(8, 3), (14, 5), (12, 4)],
        "steer_entropy":      [(.35, .1), (.62, .14), (.48, .12)],
        "perclos":            [(.06, .04), (.24, .1), (.07, .04)],    # % eyelid closure (camera)
        "yawns_per_min":      [(.1, .2), (1.2, .7), (.15, .25)],
    }
    df = pd.DataFrame({f: np.clip(np.choose(y, [rng.normal(m, s, n) for m, s in v]), 0, None) for f, v in spec.items()})
    df["harsh_brakes"], df["harsh_accel"] = df.harsh_brakes.round(), df.harsh_accel.round()
    flip = rng.random(n) < .04                                                  # 4 % label noise, like real annotation
    y[flip] = rng.choice(3, flip.sum())
    df["label"] = np.array(BEH_CLASSES)[y]
    return df


def generate_all():
    os.makedirs(DATA_DIR, exist_ok=True)
    nodes, segs = make_network()
    samples = make_samples(segs)
    acc = accident_points(samples, segs)
    beh = make_behavior()
    nodes.to_csv(os.path.join(DATA_DIR, "nodes.csv"), index=False)
    segs.to_csv(os.path.join(DATA_DIR, "segments.csv"), index=False)
    samples.to_csv(os.path.join(DATA_DIR, "samples.csv.gz"), index=False)
    acc.to_csv(os.path.join(DATA_DIR, "accidents.csv"), index=False)
    beh.to_csv(os.path.join(DATA_DIR, "behavior.csv"), index=False)
    return nodes, segs, samples, acc, beh


if __name__ == "__main__":
    n, s, smp, a, b = generate_all()
    print(f"nodes={len(n)} segments={len(s)} samples={len(smp)} accidents={len(a)} ({smp.accident.mean():.1%}) behaviour={len(b)}")
