"""Full training pipeline.   python train_models.py   (add --fast for a quicker run)

1. Generates the synthetic dataset (data_gen.py)
2. ROAD RISK: compares 5-7 models on a TEMPORAL split (train 2021-22 | validate 2023 | test 2024)
   - model selection on validation PR-AUC (right metric for rare events)
   - isotonic probability calibration on 2023
   - alert threshold tuned for recall >= 0.85 (missing a dangerous stretch costs more than a false alarm)
   - permutation feature importance on the 2024 test year
3. SEVERITY: multi-class model (minor / serious / fatal) on accident rows
4. DRIVER BEHAVIOUR: multi-class model (normal / drowsy / aggressive) + IsolationForest anomaly detector
5. Saves models/*.joblib, static/reports/metrics.json and the PNG charts shown in the Model Lab tab.
"""
import json, os, sys, time, warnings
import numpy as np, pandas as pd, joblib, sklearn
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import (RandomForestClassifier, ExtraTreesClassifier, HistGradientBoostingClassifier,
                              IsolationForest)
from sklearn.neural_network import MLPClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.metrics import (roc_auc_score, average_precision_score, recall_score, precision_score, f1_score,
                             brier_score_loss, confusion_matrix, roc_curve, precision_recall_curve,
                             classification_report, accuracy_score)
from sklearn.calibration import calibration_curve
from config import *
from features import add_time_features, CalibratedModel
import data_gen

warnings.filterwarnings("ignore")
FAST = "--fast" in sys.argv
os.makedirs(MODEL_DIR, exist_ok=True); os.makedirs(REPORT_DIR, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False, "font.size": 9})
PALETTE = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0891b2", "#db2777"]


def log(msg): print(msg, flush=True)


# ---------------------------------------------------------------- 1. data
t0 = time.time()
nodes, segs, samples, acc, beh = data_gen.generate_all()
log(f"[data] {len(segs)} road segments | {len(samples):,} samples | {len(acc):,} accidents "
    f"({samples.accident.mean():.1%} rate) | {len(beh):,} behaviour windows")

df = samples.merge(segs, left_on="segment_id", right_on="id", how="left")
X_all = add_time_features(df, df.hour.values, df.weather.values, df.is_weekend.values, df.month.values)
y_all = df.accident.values
tr, va, te = (df.year <= 2022).values, (df.year == 2023).values, (df.year == 2024).values
Xtr, ytr, Xva, yva, Xte, yte = X_all[tr], y_all[tr], X_all[va], y_all[va], X_all[te], y_all[te]
log(f"[split] temporal: train 2021-22 = {tr.sum():,} | validation 2023 = {va.sum():,} | test 2024 = {te.sum():,}")

# ---------------------------------------------------------------- 2. road-risk model comparison
n_trees = 120 if FAST else 250
candidates = {
    "Logistic Regression (baseline)": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)),
    "Random Forest": RandomForestClassifier(n_estimators=n_trees, min_samples_leaf=15, class_weight="balanced_subsample",
                                            n_jobs=-1, random_state=1),
    "Extra Trees": ExtraTreesClassifier(n_estimators=n_trees, min_samples_leaf=15, class_weight="balanced_subsample",
                                        n_jobs=-1, random_state=1),
    "Hist Gradient Boosting": HistGradientBoostingClassifier(learning_rate=.06, max_iter=400, max_leaf_nodes=31,
                                                             l2_regularization=1.0, early_stopping=True,
                                                             validation_fraction=.15, random_state=1),
    "Neural Net (MLP)": make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(64, 32), alpha=1e-3,
                                                                      early_stopping=True, max_iter=200, random_state=1)),
}
try:
    from xgboost import XGBClassifier
    candidates["XGBoost"] = XGBClassifier(n_estimators=400, learning_rate=.05, max_depth=5, subsample=.8,
                                          colsample_bytree=.8, eval_metric="logloss", n_jobs=-1, random_state=1)
except Exception:
    log("[info] xgboost not installed - skipping (optional: pip install xgboost)")
try:
    from lightgbm import LGBMClassifier
    candidates["LightGBM"] = LGBMClassifier(n_estimators=400, learning_rate=.05, num_leaves=31, subsample=.8,
                                            colsample_bytree=.8, verbose=-1, random_state=1)
except Exception:
    pass


def metrics_at(y, p, thr):
    pred = p >= thr
    return dict(roc_auc=roc_auc_score(y, p), pr_auc=average_precision_score(y, p), recall=recall_score(y, pred),
                precision=precision_score(y, pred, zero_division=0), f1=f1_score(y, pred), brier=brier_score_loss(y, p))


def recall_threshold(y, p, target):
    """Highest threshold that still achieves recall >= target (=> best precision at that recall)."""
    prec, rec, thr = precision_recall_curve(y, p)
    ok = np.where(rec[:-1] >= target)[0]
    return float(thr[ok[-1]]) if len(ok) else float(thr[0])


log("\n[road risk] training candidates ...")
results, fitted, curves = [], {}, {}
for name, m in candidates.items():
    t = time.time(); m.fit(Xtr, ytr); secs = time.time() - t
    pva, pte = m.predict_proba(Xva)[:, 1], m.predict_proba(Xte)[:, 1]
    thr = recall_threshold(yva, pva, .85)
    row = dict(model=name, val_pr_auc=average_precision_score(yva, pva), train_seconds=round(secs, 1),
               **{f"test_{k}": v for k, v in metrics_at(yte, pte, thr).items()})
    results.append(row); fitted[name] = m; curves[name] = pte
    log(f"  {name:<32} val PR-AUC={row['val_pr_auc']:.3f}  test ROC-AUC={row['test_roc_auc']:.3f}  "
        f"test recall={row['test_recall']:.2f} precision={row['test_precision']:.2f}  ({secs:.1f}s)")

res = pd.DataFrame(results).sort_values("val_pr_auc", ascending=False)
best_name = res.iloc[0]["model"]
log(f"\n[selection] best on 2023 validation PR-AUC: {best_name}")

# calibrate the winner on 2023, keep 2024 untouched for the final report
best = fitted[best_name]
iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(best.predict_proba(Xva)[:, 1], yva)
road = CalibratedModel(best, iso, best_name)
pva_cal, pte_cal = road.predict_proba(Xva)[:, 1], road.predict_proba(Xte)[:, 1]
alert_thr = recall_threshold(yva, pva_cal, .85)       # CAUTION band: catch 85 % of accidents
high_thr = recall_threshold(yva, pva_cal, .50)        # HIGH band: the riskiest half of accident conditions
final = metrics_at(yte, pte_cal, alert_thr)
cm = confusion_matrix(yte, pte_cal >= alert_thr)
base_rate = float(yte.mean())
log(f"[final] calibrated {best_name} on 2024 test: ROC-AUC={final['roc_auc']:.3f} PR-AUC={final['pr_auc']:.3f} "
    f"recall={final['recall']:.2f} precision={final['precision']:.2f} Brier={final['brier']:.4f}")
log(f"        lift over random: precision {final['precision']:.2f} vs base rate {base_rate:.2f} = {final['precision'] / base_rate:.1f}x")
lr_row = res[res.model.str.startswith("Logistic")].iloc[0]
log(f"        vs Logistic Regression baseline: PR-AUC {lr_row.test_pr_auc:.3f} -> {final['pr_auc']:.3f}")

# risk index = percentile of calibrated probability among validation predictions (0-100, easy to read)
quantiles = np.quantile(pva_cal, np.linspace(0, 1, 101)).tolist()

# reference row for Shapley explanations: a "typical" segment at a typical time
ref = Xtr.median().to_dict()
for c in ["poor_light", "is_highway", "is_arterial", "school_zone", "no_median", "is_night", "is_peak",
          "is_weekend", "monsoon", "rain", "heavy_rain", "fog"]:
    ref[c] = float(Xtr[c].mode()[0])

# permutation importance on 2024 (what the model really relies on)
sub = np.random.default_rng(0).choice(len(Xte), min(6000, len(Xte)), replace=False)
def perm_importance(model, X, y, repeats, seed=0):
    """Permutation importance written by hand so it works with our calibrated wrapper."""
    rng = np.random.default_rng(seed); base = average_precision_score(y, model.predict_proba(X)[:, 1]); out = []
    for f in FEATURES:
        drops = []
        for _ in range(repeats):
            Xp = X.copy(); Xp[f] = rng.permutation(Xp[f].values)
            drops.append(base - average_precision_score(y, model.predict_proba(Xp)[:, 1]))
        out.append((np.mean(drops), np.std(drops)))
    return out


pi = perm_importance(road, Xte.iloc[sub], yte[sub], 3 if FAST else 5)
imp = sorted([(f, m, s) for f, (m, s) in zip(FEATURES, pi)], key=lambda t: -t[1])

# ---------------------------------------------------------------- 3. severity model
acc_rows = df[df.accident == 1]
Xs = add_time_features(acc_rows, acc_rows.hour.values, acc_rows.weather.values, acc_rows.is_weekend.values, acc_rows.month.values)
ys = acc_rows.severity.values
s_tr, s_te = (acc_rows.year <= 2023).values, (acc_rows.year == 2024).values
sev = HistGradientBoostingClassifier(learning_rate=.05, max_iter=300, class_weight="balanced", random_state=1)
sev.fit(Xs[s_tr], ys[s_tr])
ps = sev.predict(Xs[s_te])
sev_rep = classification_report(ys[s_te], ps, labels=SEVERITIES, output_dict=True, zero_division=0)
sev_cm = confusion_matrix(ys[s_te], ps, labels=SEVERITIES)
log(f"\n[severity] HistGB multi-class on 2024: macro-F1={sev_rep['macro avg']['f1-score']:.2f} "
    f"fatal recall={sev_rep['fatal']['recall']:.2f}  (classes: {dict(pd.Series(ys).value_counts())})")

# ---------------------------------------------------------------- 4. driver behaviour
Xb, yb = beh[BEHAVIOR_FEATURES], beh.label.values
Xb_tr, Xb_te, yb_tr, yb_te = train_test_split(Xb, yb, test_size=.25, stratify=yb, random_state=1)
beh_cands = {
    "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
    "Random Forest": RandomForestClassifier(n_estimators=200, min_samples_leaf=3, n_jobs=-1, random_state=1),
    "Hist Gradient Boosting": HistGradientBoostingClassifier(max_iter=200, random_state=1),
}
cv = StratifiedKFold(5, shuffle=True, random_state=1)
beh_res = []
for n, m in beh_cands.items():
    sc = cross_val_score(m, Xb_tr, yb_tr, cv=cv, scoring="f1_macro", n_jobs=1)
    beh_res.append(dict(model=n, cv_f1_macro=float(sc.mean()), cv_std=float(sc.std())))
beh_res.sort(key=lambda r: -r["cv_f1_macro"])
beh_best = beh_cands[beh_res[0]["model"]].fit(Xb_tr, yb_tr)
pb = beh_best.predict(Xb_te)
beh_rep = classification_report(yb_te, pb, labels=BEH_CLASSES, output_dict=True, zero_division=0)
beh_cm = confusion_matrix(yb_te, pb, labels=BEH_CLASSES)
iso_f = IsolationForest(n_estimators=200, contamination=.03, random_state=1).fit(Xb_tr[yb_tr == "normal"])
anom_thr = float(np.quantile(iso_f.score_samples(Xb_tr[yb_tr == "normal"]), .03))
log(f"[behaviour] best={beh_res[0]['model']} 5-fold macro-F1={beh_res[0]['cv_f1_macro']:.3f} | "
    f"test accuracy={accuracy_score(yb_te, pb):.3f}")

# ---------------------------------------------------------------- 5. save
joblib.dump(road, os.path.join(MODEL_DIR, "road_risk.joblib"))
joblib.dump(sev, os.path.join(MODEL_DIR, "severity.joblib"))
joblib.dump(beh_best, os.path.join(MODEL_DIR, "behavior.joblib"))
joblib.dump(iso_f, os.path.join(MODEL_DIR, "anomaly.joblib"))

r3 = lambda v: round(float(v), 4)
metrics = dict(
    generated=time.strftime("%Y-%m-%d %H:%M"), sklearn_version=sklearn.__version__, fast=FAST,
    data=dict(segments=len(segs), samples=len(samples), accidents=len(acc), accident_rate=r3(samples.accident.mean()),
              split="train 2021-22 | validation 2023 | test 2024 (temporal, no future leakage)",
              train=int(tr.sum()), val=int(va.sum()), test=int(te.sum()), synthetic=True),
    road=dict(best=best_name, comparison=[{k: (r3(v) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()}
                                          for r in res.to_dict("records")],
              final_test={k: r3(v) for k, v in final.items()}, base_rate=r3(base_rate),
              lift=r3(final["precision"] / base_rate), confusion=cm.tolist(),
              alert_threshold=r3(alert_thr), high_threshold=r3(high_thr), quantiles=quantiles,
              reference=ref, importance=[dict(feature=f, mean=r3(m), std=r3(s)) for f, m, s in imp]),
    severity=dict(model="Hist Gradient Boosting (class-balanced)", macro_f1=r3(sev_rep["macro avg"]["f1-score"]),
                  per_class={c: {k: r3(sev_rep[c][k]) for k in ("precision", "recall", "f1-score")} for c in SEVERITIES},
                  confusion=sev_cm.tolist()),
    behavior=dict(best=beh_res[0]["model"], comparison=[{k: (r3(v) if isinstance(v, float) else v) for k, v in r.items()} for r in beh_res],
                  test_accuracy=r3(accuracy_score(yb_te, pb)), macro_f1=r3(beh_rep["macro avg"]["f1-score"]),
                  per_class={c: {k: r3(beh_rep[c][k]) for k in ("precision", "recall", "f1-score")} for c in BEH_CLASSES},
                  confusion=beh_cm.tolist(), anomaly_threshold=anom_thr),
)
with open(os.path.join(REPORT_DIR, "metrics.json"), "w") as f: json.dump(metrics, f, indent=1)

# ---------------------------------------------------------------- 6. charts
fig, ax = plt.subplots(1, 2, figsize=(10, 4))
for i, (n, p) in enumerate(curves.items()):
    fpr, tpr, _ = roc_curve(yte, p); pr, rc, _ = precision_recall_curve(yte, p)
    lw = 2.6 if n == best_name else 1.2
    ax[0].plot(fpr, tpr, lw=lw, color=PALETTE[i % 7], label=f"{n} ({roc_auc_score(yte, p):.3f})")
    ax[1].plot(rc, pr, lw=lw, color=PALETTE[i % 7], label=f"{n} ({average_precision_score(yte, p):.3f})")
ax[0].plot([0, 1], [0, 1], "--", color="#94a3b8"); ax[1].axhline(base_rate, ls="--", color="#94a3b8")
ax[0].set(title="ROC curve - 2024 test year", xlabel="False positive rate", ylabel="True positive rate")
ax[1].set(title="Precision-Recall - 2024 test year", xlabel="Recall", ylabel="Precision")
ax[0].legend(fontsize=7); ax[1].legend(fontsize=7); fig.tight_layout(); fig.savefig(os.path.join(REPORT_DIR, "roc_pr.png")); plt.close(fig)

fig, ax = plt.subplots(figsize=(4.6, 4))
for lab, p, c in [("before calibration", best.predict_proba(Xte)[:, 1], "#f59e0b"), ("after isotonic calibration", pte_cal, "#2563eb")]:
    fp, mp = calibration_curve(yte, p, n_bins=10, strategy="quantile"); ax.plot(mp, fp, "o-", color=c, label=lab)
ax.plot([0, .6], [0, .6], "--", color="#94a3b8"); ax.set(title="Calibration (2024)", xlabel="Predicted probability", ylabel="Observed accident rate")
ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(os.path.join(REPORT_DIR, "calibration.png")); plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 4.4))
top = imp[:14][::-1]
ax.barh([t[0] for t in top], [t[1] for t in top], xerr=[t[2] for t in top], color="#2563eb")
ax.set(title=f"Permutation importance - {best_name}", xlabel="Drop in PR-AUC when feature is shuffled")
fig.tight_layout(); fig.savefig(os.path.join(REPORT_DIR, "importance.png")); plt.close(fig)


def cm_plot(m, labels, title, fname):
    fig, ax = plt.subplots(figsize=(3.8, 3.4)); m = np.array(m)
    ax.imshow(m, cmap="Blues")
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(j, i, m[i, j], ha="center", va="center", color="white" if m[i, j] > m.max() / 2 else "black")
    ax.set_xticks(range(len(labels)), labels); ax.set_yticks(range(len(labels)), labels)
    ax.set(title=title, xlabel="Predicted", ylabel="Actual"); fig.tight_layout(); fig.savefig(os.path.join(REPORT_DIR, fname)); plt.close(fig)


cm_plot(cm, ["no acc.", "accident"], "Road risk @ alert threshold", "cm_road.png")
cm_plot(sev_cm, SEVERITIES, "Severity model (2024)", "cm_severity.png")
cm_plot(beh_cm, BEH_CLASSES, "Driver behaviour (test)", "cm_behavior.png")

log(f"\n[done] models -> models/ | metrics + charts -> static/reports/ | {time.time() - t0:.0f}s total")
