"""Stage A for the feature-table models (PRD §5 A4–A5, §7, §8). Development set only.

    python src/train_features.py                # every T, M_HR, M_feat, LR, MLP, controls
Options: --windows 2 4 6 8 10, --jobs N (parallel fits; default all cores).

Reads only:
    results/features/tables/features_dev_T{T}.csv   (SHA-256 checked against manifest_dev.json)
    results/splits/shaoxing_dev_folds.csv           (SHA-256 checked against SHA256SUMS)
    results/splits/shaoxing_test_ids.csv            (only to assert that no test record is present)
No signal, no test-set feature and no Ningbo file is read. No model is saved (that is step B1/B2).

For every T, model and configuration (PRD §5 A4 grid): train on 4 of the 5 fixed folds, predict the
fifth, pool the out-of-fold (OOF) predictions, compute R3. The configuration with the highest pooled
R3 is selected (ties: the earlier configuration in grid order). Then the §8 controls are run.

Writes results/cv/:
    oof_predictions.csv     record, fold, model, config, T, true, pred, p_SR … p_AFL  (selected configs)
    metrics.csv             model, config, T, fold (0–4 or "pooled"), metric, value     (every config)
    summary.csv             one row per model, config and T: pooled metrics, fold-R3 mean and SD
    confusion_matrices.csv  model, T, true, pred, n                                    (selected configs)
    selected_configs.json   selected configuration per model and T
    controls.json           §8 controls with pass / fail (positive control removed, amendment 10)
    run_info.json           input hashes, versions, platform, Git commit, convergence warnings
Exit code 1 if a control fails (PRD §13: stop and diagnose before reading any real result).
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import platform
import subprocess
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
from joblib import Parallel, delayed, parallel_config
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.utils import resample

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402
import features as F  # noqa: E402

SEED = 4400                                         # PRD §3 seed table
CLASSES = ["SR", "SB", "ST", "SI", "AFIB", "AFL"]   # codes 0–5, PRD §3
R3_CLASSES = [3, 4, 5]                              # SI, AFIB, AFL
N_FOLDS = 5

RESULTS = ecg_io.REPO / "results"
TABLES = RESULTS / "features" / "tables"
SPLITS = RESULTS / "splits"
OUT = RESULTS / "cv"


# ---------------------------------------------------------------------------- models (PRD §5 A4)

def _grid(**axes) -> list[dict]:
    keys = list(axes)
    return [dict(zip(keys, values)) for values in itertools.product(*axes.values())]


MODELS = {
    # name: (feature columns, configuration grid in fixed order)
    "M_HR": (["hr"], [{}]),
    "M_feat": (F.FEATURES, _grid(learning_rate=[0.05, 0.1], max_leaf_nodes=[15, 31], max_iter=[200, 400])),
    "LR": (F.FEATURES, _grid(C=[0.01, 0.1, 1, 10])),
    "MLP": (F.FEATURES, _grid(hidden_layer_sizes=[(64,), (64, 32)], alpha=[1e-4, 1e-3])),
    # Exploratory, added after the first Stage A run (PRD amendment 11); decide nothing.
    "RF": (F.FEATURES, _grid(max_features=["sqrt", 0.5], min_samples_leaf=[1, 5])),
    "SVM": (F.FEATURES, _grid(C=[0.1, 1, 10, 100])),
}


def config_name(cfg: dict) -> str:
    return ";".join(f"{k}={v}" for k, v in cfg.items()) or "default"


def build(model: str, cfg: dict):
    if model in ("M_HR", "M_feat"):
        return HistGradientBoostingClassifier(class_weight="balanced", random_state=SEED, **cfg)
    pre = [("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]
    if model == "LR":
        return Pipeline(pre + [("clf", LogisticRegression(class_weight="balanced", max_iter=5000,
                                                          random_state=SEED, **cfg))])
    if model == "MLP":
        return Pipeline(pre + [("clf", MLPClassifier(early_stopping=True, max_iter=500,
                                                     random_state=SEED, **cfg))])
    if model == "RF":   # NaN handled natively by the trees, as for M_feat
        return RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=SEED, n_jobs=1, **cfg)
    if model == "SVM":  # probabilities by SVC's internal 5-fold Platt scaling; prediction = argmax of them
        return Pipeline(pre + [("clf", SVC(kernel="rbf", gamma="scale", class_weight="balanced",
                                           probability=True, random_state=SEED, **cfg))])
    raise ValueError(model)


def balance_by_resampling(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """MLP only (PRD §5 A4, amendment 9): every class drawn with replacement up to the size of the
    largest class in the training rows, `sklearn.utils.resample(random_state=4400)`."""
    n_max = int(np.bincount(y).max())
    parts = [resample(X[y == c], y[y == c], replace=True, n_samples=n_max, random_state=SEED)
             for c in np.unique(y)]
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def fit_predict(model: str, cfg: dict, X_tr, y_tr, X_te) -> tuple[np.ndarray, list[str]]:
    """Fit on the training rows, return class probabilities (n × 6) and any warning messages."""
    if model == "MLP":
        X_tr, y_tr = balance_by_resampling(X_tr, y_tr)
    est = build(model, cfg)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        est.fit(X_tr, y_tr)
    proba = np.zeros((len(X_te), len(CLASSES)))
    proba[:, est.classes_] = est.predict_proba(X_te)
    return proba, [str(w.message).splitlines()[0] for w in caught if issubclass(w.category, ConvergenceWarning)]


# ---------------------------------------------------------------------------- metrics (PRD §7)

def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Per-class recall, precision, F1; R3, F1-3, macro recall, macro F1, accuracy.
    precision_c = 0 (and so F1_c = 0) when class c is never predicted (PRD §7)."""
    out: dict[str, float] = {}
    for c, name in enumerate(CLASSES):
        tp = int(np.sum((y_true == c) & (y_pred == c)))
        n_true, n_pred = int(np.sum(y_true == c)), int(np.sum(y_pred == c))
        rec = tp / n_true if n_true else float("nan")
        prec = tp / n_pred if n_pred else 0.0
        out[f"recall_{name}"] = rec
        out[f"precision_{name}"] = prec
        out[f"f1_{name}"] = 2 * prec * rec / (prec + rec) if prec + rec > 0 else 0.0
    out["R3"] = float(np.mean([out[f"recall_{CLASSES[c]}"] for c in R3_CLASSES]))
    out["F1_3"] = float(np.mean([out[f"f1_{CLASSES[c]}"] for c in R3_CLASSES]))
    out["macro_recall"] = float(np.mean([out[f"recall_{n}"] for n in CLASSES]))
    out["macro_f1"] = float(f1_score(y_true, y_pred, labels=list(range(6)), average="macro", zero_division=0))
    out["accuracy"] = float(np.mean(y_true == y_pred))
    return out


# ---------------------------------------------------------------------------- inputs

def check_hash(path: Path, expected: str) -> None:
    got = ecg_io.sha256_file(path)
    if got != expected:
        raise SystemExit(f"{path.relative_to(ecg_io.REPO)}: SHA-256 {got} != {expected}; do not continue (PRD §13)")


def load_inputs(windows: list[int]) -> tuple[dict[int, pd.DataFrame], pd.DataFrame, dict[str, str]]:
    sums = dict(reversed(line.split(maxsplit=1)) for line in (SPLITS / "SHA256SUMS").read_text().splitlines() if line.strip())
    sums = {Path(k.strip()).name: v for k, v in sums.items()}
    hashes = {}
    for name in ("shaoxing_dev_folds.csv", "shaoxing_test_ids.csv"):
        check_hash(SPLITS / name, sums[name])
        hashes[f"splits/{name}"] = sums[name]
    folds = pd.read_csv(SPLITS / "shaoxing_dev_folds.csv")
    test_ids = set(pd.read_csv(SPLITS / "shaoxing_test_ids.csv")["record"])

    manifest = json.loads((RESULTS / "features" / "manifest_dev.json").read_text())
    tables = {}
    for T in windows:
        path = TABLES / f"features_dev_T{T}.csv"
        check_hash(path, manifest["files"][f"T{T}"]["sha256"])
        hashes[f"features/tables/{path.name}"] = manifest["files"][f"T{T}"]["sha256"]
        t = pd.read_csv(path)
        # Same units, labels and folds as the committed fold file; fold column read from that file (PRD §5 A2).
        if list(t["record"]) != list(folds["record"]) or not (t["code"].to_numpy() == folds["code"].to_numpy()).all():
            raise SystemExit(f"{path.name}: records or labels differ from shaoxing_dev_folds.csv")
        if "fold" in t and not (t["fold"].to_numpy() == folds["fold"].to_numpy()).all():
            raise SystemExit(f"{path.name}: fold column differs from shaoxing_dev_folds.csv")
        if test_ids & set(t["record"]):
            raise SystemExit(f"{path.name}: contains Shaoxing test records; Stage A is development only")
        if np.isinf(t[F.FEATURES].to_numpy(float)).any():
            raise SystemExit(f"{path.name}: infinite feature values")
        t["fold"] = folds["fold"].to_numpy()
        tables[T] = t
    if sorted(folds["fold"].unique()) != list(range(N_FOLDS)):
        raise SystemExit("shaoxing_dev_folds.csv: folds are not 0–4")
    return tables, folds, hashes


# ---------------------------------------------------------------------------- cross-validation (PRD §5 A5)

def run_cv(t: pd.DataFrame, model: str, cfg: dict, y: np.ndarray | None = None):
    """5-fold CV with the fixed folds. `y` overrides the training labels (negative control only);
    metrics are always computed against the true labels."""
    cols = MODELS[model][0]
    X = t[cols].to_numpy(float)
    y_true = t["code"].to_numpy()
    y_fit = y_true if y is None else y
    fold = t["fold"].to_numpy()
    proba = np.full((len(t), len(CLASSES)), np.nan)
    warns = []
    for k in range(N_FOLDS):
        tr, te = fold != k, fold == k
        proba[te], w = fit_predict(model, cfg, X[tr], y_fit[tr], X[te])
        warns += [f"fold {k}: {m}" for m in w]
    return proba, warns


def task(T: int, t: pd.DataFrame, model: str, ci: int, cfg: dict):
    t0 = time.time()
    proba, warns = run_cv(t, model, cfg)
    return T, model, ci, proba, warns, time.time() - t0


def metric_rows(model, cfg, T, y, pred, fold) -> list[dict]:
    rows = []
    for k in list(range(N_FOLDS)) + ["pooled"]:
        m = slice(None) if k == "pooled" else (fold == k)
        for name, value in metrics(y[m], pred[m]).items():
            rows.append({"model": model, "config": config_name(cfg), "T": T, "fold": k, "metric": name, "value": value})
    return rows


# ---------------------------------------------------------------------------- main

def git_commit() -> dict:
    def run(*a):
        return subprocess.run(["git", *a], cwd=ecg_io.REPO, capture_output=True, text=True).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(run("status", "--porcelain", "--", "src", "results/features", "results/splits"))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--windows", type=int, nargs="+", default=F.WINDOWS, choices=F.WINDOWS)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    start = time.time()

    tables, _, hashes = load_inputs(args.windows)
    OUT.mkdir(parents=True, exist_ok=True)

    tasks = [(T, model, ci, cfg) for T in args.windows for model, (_, grid) in MODELS.items()
             for ci, cfg in enumerate(grid)]
    print(f"Stage A: {len(tasks)} configurations x {N_FOLDS} folds, {args.jobs} parallel jobs")
    with parallel_config(backend="loky", inner_max_num_threads=1):
        done = Parallel(n_jobs=args.jobs, verbose=0)(delayed(task)(T, tables[T], m, ci, cfg) for T, m, ci, cfg in tasks)

    metric_list, summary, selected, oof_parts, conf_rows, warn_log = [], [], {}, [], [], {}
    results = {(T, m, ci): (p, w, s) for T, m, ci, p, w, s in done}
    for T in args.windows:
        t = tables[T]
        y, fold = t["code"].to_numpy(), t["fold"].to_numpy()
        for model, (_, grid) in MODELS.items():
            best = None
            for ci, cfg in enumerate(grid):
                proba, warns, secs = results[(T, model, ci)]
                pred = proba.argmax(axis=1)
                metric_list += metric_rows(model, cfg, T, y, pred, fold)
                pooled = metrics(y, pred)
                fold_r3 = [metrics(y[fold == k], pred[fold == k])["R3"] for k in range(N_FOLDS)]
                summary.append({"model": model, "T": T, "config": config_name(cfg),
                                **{k: pooled[k] for k in ("R3", "F1_3", "macro_recall", "macro_f1", "accuracy")},
                                "R3_fold_mean": np.mean(fold_r3), "R3_fold_sd": np.std(fold_r3, ddof=1),
                                **{f"recall_{c}": pooled[f"recall_{c}"] for c in CLASSES},
                                "seconds": round(secs, 1)})
                if warns:
                    warn_log[f"{model} T={T} {config_name(cfg)}"] = warns
                if best is None or pooled["R3"] > best[0]:      # strict >: ties keep the earlier config
                    best = (pooled["R3"], ci, cfg, proba, pred)
            r3, ci, cfg, proba, pred = best
            selected.setdefault(model, {})[f"T{T}"] = {"config_index": ci, "config": config_name(cfg),
                                                       "params": {k: (list(v) if isinstance(v, tuple) else v)
                                                                  for k, v in cfg.items()},
                                                       "pooled_R3": r3}
            oof_parts.append(pd.DataFrame({
                "record": t["record"], "fold": fold, "model": model, "config": config_name(cfg), "T": T,
                "true": y, "pred": pred, **{f"p_{c}": proba[:, i] for i, c in enumerate(CLASSES)}}))
            cm = pd.crosstab(pd.Categorical(y, range(6)), pd.Categorical(pred, range(6)), dropna=False)
            conf_rows += [{"model": model, "T": T, "true": CLASSES[a], "pred": CLASSES[b], "n": int(cm.iloc[a, b])}
                          for a in range(6) for b in range(6)]

    # ------------------------------------------------------------------ controls (PRD §8), dev CV only
    controls: dict = {"note": "Stage A, development CV (pooled OOF). The Shaoxing test set decides the claim (PRD §9)."}
    pooled_r3 = lambda m, T: selected[m][f"T{T}"]["pooled_R3"]  # noqa: E731
    if 10 in tables:
        t10 = tables[10]
        y10 = t10["code"].to_numpy()
        # Negative control: M_feat (selected T=10 config) trained on shuffled labels; R3 against true labels.
        cfg = MODELS["M_feat"][1][selected["M_feat"]["T10"]["config_index"]]
        y_shuf = np.random.default_rng(SEED).permutation(y10)
        proba, _ = run_cv(t10, "M_feat", cfg, y=y_shuf)
        neg = metrics(y10, proba.argmax(axis=1))
        controls["negative_control"] = {
            "what": "M_feat, selected T=10 config, trained on labels shuffled with np.random.default_rng(4400).permutation",
            "config": config_name(cfg), "R3": neg["R3"], "macro_recall": neg["macro_recall"],
            "criterion": "R3 < 0.25 (chance about 0.17)", "pass": bool(neg["R3"] < 0.25)}
        # The positive control (M_HR, macro recall over SR / SB / ST >= 0.90) was removed by PRD amendment 10.
        # Floor: M_feat must exceed M_HR at 10 s. M_raw (dev CV) is read from the raw-signal run if present.
        floor = {"M_HR_R3_T10": pooled_r3("M_HR", 10), "M_feat_R3_T10": pooled_r3("M_feat", 10),
                 "M_feat_exceeds_floor": bool(pooled_r3("M_feat", 10) > pooled_r3("M_HR", 10))}
        raw_sel = ecg_io.REPO / "results_shaoxing_raw" / "selected_configs.json"
        if raw_sel.exists():
            r = json.loads(raw_sel.read_text()).get("cnn_10s", {})
            floor["M_raw_R3_T10_devCV"] = r.get("development_selection_score")
            floor["M_raw_exceeds_floor"] = (None if floor["M_raw_R3_T10_devCV"] is None
                                            else bool(floor["M_raw_R3_T10_devCV"] > pooled_r3("M_HR", 10)))
            floor["M_raw_source"] = "results_shaoxing_raw/selected_configs.json (amendment 7)"
        controls["floor"] = {**floor, "M_HR_R3_by_T": {f"T{T}": pooled_r3("M_HR", T) for T in args.windows},
                             "pass": bool(floor["M_feat_exceeds_floor"] and floor.get("M_raw_exceeds_floor", True))}
        # Majority class: always SB.
        maj = metrics(y10, np.full_like(y10, 1))
        controls["majority_class"] = {"what": "always SB", "R3": maj["R3"], "accuracy": maj["accuracy"],
                                      "criterion": "R3 = 0 by definition", "pass": bool(maj["R3"] == 0)}
    controls["crop_identity"] = {"what": "T=10 crop equals the full record",
                                 "checked_by": "tests/test_features.py::test_crop_is_first_T_seconds",
                                 "pass": None, "note": "run pytest; not checked by this script"}
    failed = [k for k, v in controls.items() if isinstance(v, dict) and v.get("pass") is False]
    controls["all_pass"] = not failed

    # ------------------------------------------------------------------ write
    pd.concat(oof_parts).to_csv(OUT / "oof_predictions.csv", index=False, float_format="%.6g")
    pd.DataFrame(metric_list).to_csv(OUT / "metrics.csv", index=False, float_format="%.6g")
    pd.DataFrame(summary).to_csv(OUT / "summary.csv", index=False, float_format="%.4f")
    pd.DataFrame(conf_rows).to_csv(OUT / "confusion_matrices.csv", index=False)
    (OUT / "selected_configs.json").write_text(json.dumps(
        {"rule": "highest pooled OOF R3; ties keep the earlier configuration in grid order", **selected}, indent=2) + "\n")
    (OUT / "controls.json").write_text(json.dumps(controls, indent=2) + "\n")
    (OUT / "run_info.json").write_text(json.dumps({
        "script": "src/train_features.py", "seed": SEED, "windows": args.windows, "jobs": args.jobs,
        "input_sha256": hashes, "git": git_commit(),
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                     "scipy": scipy.__version__, "scikit-learn": sklearn.__version__},
        "platform": platform.platform(), "seconds": round(time.time() - start, 1),
        "convergence_warnings": warn_log}, indent=2) + "\n")

    # ------------------------------------------------------------------ report
    print("\nControls:")
    for k, v in controls.items():
        if isinstance(v, dict):
            print(f"  {k:18s} pass={v.get('pass')}")
    if warn_log:
        print(f"\nConvergence warnings in {len(warn_log)} configurations (see run_info.json)")
    print(f"\nwrote {OUT.relative_to(ecg_io.REPO)}/ in {time.time() - start:.0f} s")
    if failed:
        # Results are written but not printed: PRD §13, diagnose the control first.
        print(f"CONTROL FAILED: {failed}. PRD §13: stop and diagnose before reading any real result.")
        return 1
    s = pd.DataFrame(summary)
    best = s.loc[s.groupby(["model", "T"])["R3"].idxmax()]
    print("\nSelected configurations, pooled OOF R3 (development CV):")
    print(best.pivot(index="model", columns="T", values="R3").round(3).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
