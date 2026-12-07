"""REAL public data: UK Department for Transport STATS19 road-collision records (official, open licence).

    python real_data.py                      # downloads 2024 collisions (~19 MB), processes, trains, saves
    python real_data.py --year 2023
    python real_data.py --file path/to/dft-road-casualty-statistics-collision-2024.csv   # use a file you downloaded

What it does with ~100,000 real police-reported crashes (each with location, time, weather, light, road type,
speed limit, junction and severity):
  1. Maps every STATS19 code to OUR feature schema (speed limit mph->km/h, darkness without street lights ->
     poor_light, dual carriageway -> median + 4 lanes, rain / high winds / flood -> heavy_rain, fog, junction, school
     crossing patrol -> school_zone ...). Features STATS19 does not record (curvature, potholes, traffic volume,
     accident history) are held constant, so the model cannot use them.
  2. Trains a REAL severity model (slight / serious / fatal) and evaluates it on the last 3 months of the year
     (temporal hold-out). The app automatically uses it instead of the synthetic severity model.
  3. Saves real patterns (hour, day, month, weather, light, speed limit) for the Analytics tab.
  4. Finds REAL black-spot clusters (DBSCAN) in the UK city area with the most serious + fatal crashes.
Why not a real road-RISK model? STATS19 lists crashes only; without traffic exposure (how many vehicles drove a
road safely) the probability of a crash cannot be learned. Severity, patterns and hotspots can.
"""
import argparse, json, os, sys, time, urllib.request
import numpy as np, pandas as pd, joblib, sklearn
from config import BASE_DIR, DATA_DIR, MODEL_DIR, REPORT_DIR, FEATURES, SEVERITIES
from features import add_time_features

URL = "https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-{year}.csv"
SOURCE = "UK Department for Transport - STATS19 road safety open data (Open Government Licence v3.0)"
MPH = 1.609
SEV_MAP = {1: "fatal", 2: "serious", 3: "minor"}
WEATHER_TXT = {1: "Fine", 2: "Rain", 3: "Snow", 4: "Fine + high winds", 5: "Rain + high winds", 6: "Snow + high winds",
               7: "Fog or mist", 8: "Other", 9: "Unknown"}
LIGHT_TXT = {1: "Daylight", 4: "Dark - lights lit", 5: "Dark - lights unlit", 6: "Dark - no lighting", 7: "Dark - unknown"}


def log(m): print(m, flush=True)


def download(year, dest):
    url = URL.format(year=year)
    log(f"[download] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "RoadSafetyAI/2.0 (student project)"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0); got = 0
        while chunk := r.read(1 << 20):
            f.write(chunk); got += len(chunk)
            if total: print(f"\r  {got / 1e6:.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    return dest


def load(path):
    df = pd.read_csv(path, low_memory=False)
    df.columns = [c.strip().lower().replace("accident_", "collision_") for c in df.columns]   # old files say accident_*
    need = ["collision_severity", "date", "time", "speed_limit", "light_conditions", "weather_conditions"]
    miss = [c for c in need if c not in df.columns]
    if miss: raise SystemExit(f"Not a STATS19 collision file - missing columns {miss}")
    return df


def to_features(df):
    """STATS19 codes -> our model's feature columns. Returns (X, severity labels, tidy frame)."""
    num = lambda c, default=-1: pd.to_numeric(df[c], errors="coerce").fillna(default).astype(int) if c in df else pd.Series(default, index=df.index)
    sev = num("collision_severity").map(SEV_MAP)
    dt = pd.to_datetime(df["date"].astype(str) + " " + df["time"].astype(str), format="%d/%m/%Y %H:%M", errors="coerce")
    spd_mph = num("speed_limit")
    ok = sev.notna() & dt.notna() & spd_mph.between(10, 70)
    df, sev, dt, spd_mph = df[ok].copy(), sev[ok], dt[ok], spd_mph[ok]
    light, wx, surf = num("light_conditions"), num("weather_conditions"), num("road_surface_conditions")
    road_type, road_class = num("road_type"), num("first_road_class")
    junc = num("junction_detail", 0) if "junction_detail" in df else num("junction_detail_historic", 0)
    ped = num("pedestrian_crossing", 0) if "pedestrian_crossing" in df else num("pedestrian_crossing_physical_facilities_historic", 0)
    school = (num("pedestrian_crossing", 0) == 11) | (num("pedestrian_crossing_human_control_historic", 0) == 1)
    urban = num("urban_or_rural_area", 1)
    seg = pd.DataFrame(index=df.index)
    seg["speed_limit"] = (spd_mph * MPH).round()
    seg["poor_light"] = light.isin([5, 6]).astype(int)                                   # dark AND no working lights
    seg["is_highway"] = (road_class.isin([1, 2]) | (spd_mph >= 60)).astype(int)          # motorway / A(M) / 60-70 mph
    seg["is_arterial"] = ((road_class == 3) & (seg.is_highway == 0)).astype(int)         # A roads
    seg["lanes"] = np.where(road_type == 3, 4, 2)                                        # dual carriageway
    seg["no_median"] = (road_type != 3).astype(int)
    seg["junction_density"] = (~junc.isin([0, -1, 99])).astype(float)                    # at / within 20 m of a junction
    seg["ped_density"] = np.clip(np.where(urban == 1, .55, .15) + np.where(~ped.isin([0, -1, 99]), .35, 0), 0, 1)
    seg["school_zone"] = school.astype(int)
    for c, v in {"curvature": .3, "pothole_index": .3, "traffic_volume": .5, "hist_density": .3}.items():
        seg[c] = v                                                                       # not recorded in STATS19
    weather = np.select([wx.isin([5, 6]) | (surf == 5), wx.isin([2, 3]) | surf.isin([2, 3, 4]), wx == 7],
                        ["heavy_rain", "rain", "fog"], "clear")
    X = add_time_features(seg, dt.dt.hour.values, weather, (dt.dt.dayofweek >= 5).astype(int).values, np.zeros(len(seg)))
    tidy = pd.DataFrame({"severity": sev.values, "hour": dt.dt.hour.values, "dow": dt.dt.dayofweek.values,
                         "month": dt.dt.month.values, "weather": wx.map(WEATHER_TXT).fillna("Unknown").values,
                         "light": light.map(LIGHT_TXT).fillna("Unknown").values, "speed_mph": spd_mph.values,
                         "lat": pd.to_numeric(df.get("latitude"), errors="coerce").values,
                         "lon": pd.to_numeric(df.get("longitude"), errors="coerce").values})
    return X.reset_index(drop=True), sev.reset_index(drop=True), tidy


def train_severity(X, y, months, report_dir):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import classification_report, confusion_matrix
    tr, te = months <= 9, months >= 10                                                   # Oct-Dec = unseen test months
    if te.sum() < 200 or tr.sum() < 500: tr = np.arange(len(y)) % 5 != 0; te = ~tr
    m = HistGradientBoostingClassifier(learning_rate=.06, max_iter=300, class_weight="balanced", random_state=1)
    m.fit(X[tr], y[tr])
    p = m.predict(X[te])
    rep = classification_report(y[te], p, labels=SEVERITIES, output_dict=True, zero_division=0)
    cm = confusion_matrix(y[te], p, labels=SEVERITIES)
    # baseline: "always predict the most common class"
    base = classification_report(y[te], np.full(int(te.sum()), pd.Series(y[tr]).mode()[0], dtype=object), labels=SEVERITIES, output_dict=True, zero_division=0)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(3.8, 3.4)); ax.imshow(cm, cmap="Greens")
        for i in range(3):
            for j in range(3): ax.text(j, i, cm[i, j], ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black")
        ax.set_xticks(range(3), SEVERITIES); ax.set_yticks(range(3), SEVERITIES)
        ax.set(title="REAL severity model (UK, Oct-Dec)", xlabel="Predicted", ylabel="Actual"); fig.tight_layout()
        fig.savefig(os.path.join(report_dir, "real_cm_severity.png"), dpi=110); plt.close(fig)
    except Exception as e:
        log(f"[warn] chart skipped: {e}")
    r3 = lambda v: round(float(v), 4)
    return m, dict(train=int(tr.sum()), test=int(te.sum()), macro_f1=r3(rep["macro avg"]["f1-score"]),
                   baseline_macro_f1=r3(base["macro avg"]["f1-score"]), accuracy=r3(rep["accuracy"]),
                   per_class={c: {k: r3(rep[c][k]) for k in ("precision", "recall", "f1-score", "support")} for c in SEVERITIES},
                   confusion=cm.tolist())


def patterns(t):
    def sev_by(col, idx):
        return {s: [int(v) for v in t[t.severity == s].groupby(col).size().reindex(idx, fill_value=0)] for s in SEVERITIES}
    def fatal_share(col):
        g = t.groupby(col).severity
        return {str(k): dict(n=int(len(v)), fatal_pct=round(100 * float((v == "fatal").mean()), 2),
                             ksi_pct=round(100 * float(v.isin(["fatal", "serious"]).mean()), 1)) for k, v in g}
    return dict(total=int(len(t)), fatal=int((t.severity == "fatal").sum()), serious=int((t.severity == "serious").sum()),
                by_hour=sev_by("hour", range(24)), by_dow=sev_by("dow", range(7)), by_month=sev_by("month", range(1, 13)),
                by_weather={k: int(v) for k, v in t.weather.value_counts().items()},
                light=fatal_share("light"), speed=fatal_share("speed_mph"))


def hotspots(t):
    """DBSCAN on serious + fatal crashes inside the 0.25-degree cell (a city area) that has the most of them."""
    from sklearn.cluster import DBSCAN
    k = t[t.severity.isin(["fatal", "serious"])].dropna(subset=["lat", "lon"])
    if len(k) < 50: return None
    cell = (np.floor(k.lat / .25).astype(int).astype(str) + "_" + np.floor(k.lon / .25).astype(int).astype(str))
    best = cell.value_counts().index[0]; area = k[cell == best]
    # >= 6 serious/fatal crashes within 150 m in one year (close to MoRTH: 5 crashes within 500 m over 3 years)
    lab = DBSCAN(eps=150 / 6371000, min_samples=6, metric="haversine", algorithm="ball_tree").fit_predict(np.radians(area[["lat", "lon"]].values))
    out = []
    for c in set(lab) - {-1}:
        g = area[lab == c]
        out.append(dict(lat=round(g.lat.mean(), 6), lon=round(g.lon.mean(), 6), n=int(len(g)),
                        fatal=int((g.severity == "fatal").sum()), peak_hour=int(g.hour.mode()[0]),
                        dark_pct=round(100 * float((g.light != "Daylight").mean()))))
    out.sort(key=lambda d: -(d["fatal"] * 10 + d["n"]))
    return dict(center=[round(area.lat.mean(), 4), round(area.lon.mean(), 4)], n_crashes=int(len(area)), clusters=out[:25],
                points=area[["lat", "lon"]].round(5).values.tolist()[:6000])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=2024); ap.add_argument("--file")
    ap.add_argument("--data-dir", default=os.path.join(DATA_DIR, "real")); ap.add_argument("--model-dir", default=MODEL_DIR)
    ap.add_argument("--report-dir", default=REPORT_DIR)
    a = ap.parse_args(argv)
    os.makedirs(a.data_dir, exist_ok=True); os.makedirs(a.report_dir, exist_ok=True); os.makedirs(a.model_dir, exist_ok=True)
    t0 = time.time()
    path = a.file or os.path.join(a.data_dir, f"stats19-collision-{a.year}.csv")
    if not os.path.exists(path):
        try: download(a.year, path)
        except Exception as e:
            raise SystemExit(f"Download failed ({e}).\nDownload it in your browser from {URL.format(year=a.year)}\n"
                             f"then run: python real_data.py --file <downloaded csv>")
    raw = load(path)
    X, y, t = to_features(raw)
    log(f"[data] {len(raw):,} real collisions -> {len(X):,} usable | severity: {y.value_counts().to_dict()}")
    model, sev_metrics = train_severity(X, np.asarray(y, dtype=object), t.month.values, a.report_dir)
    log(f"[severity] REAL model on held-out months: macro-F1={sev_metrics['macro_f1']:.3f} "
        f"(baseline {sev_metrics['baseline_macro_f1']:.3f}) | fatal recall={sev_metrics['per_class']['fatal']['recall']:.2f} "
        f"| serious recall={sev_metrics['per_class']['serious']['recall']:.2f}")
    joblib.dump(model, os.path.join(a.model_dir, "severity_real.joblib"))
    pat, hs = patterns(t), hotspots(t)
    if hs: log(f"[hotspots] {len(hs['clusters'])} real black-spot clusters in the busiest area ({hs['n_crashes']:,} serious+fatal crashes)")
    meta = dict(source=SOURCE, url=URL.format(year=a.year) if not a.file else os.path.basename(a.file), year=int(t.month.size and a.year),
                generated=time.strftime("%Y-%m-%d %H:%M"), sklearn_version=sklearn.__version__, rows=int(len(X)),
                mapped_features=["speed_limit", "poor_light", "is_highway", "is_arterial", "lanes", "no_median", "junction_density",
                                 "ped_density", "school_zone", "hour", "is_night", "is_peak", "is_weekend", "rain", "heavy_rain", "fog"],
                constant_features=["curvature", "pothole_index", "traffic_volume", "hist_density", "monsoon"],
                severity=sev_metrics, patterns=pat, hotspots=hs)
    with open(os.path.join(a.report_dir, "real_metrics.json"), "w") as f: json.dump(meta, f)
    log(f"[done] real severity model -> {a.model_dir}/severity_real.joblib | report -> {a.report_dir}/real_metrics.json "
        f"| {time.time() - t0:.0f}s. Restart python app.py to use it.")


if __name__ == "__main__":
    main()
