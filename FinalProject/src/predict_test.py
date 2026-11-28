"""Step B3: predict the Shaoxing test set once with the frozen feature models (PRD §5 B3, §7, §9).

    python src/features.py --split test     # first: test feature tables (B3 only)
    python src/predict_test.py              # once

Checks before predicting (PRD §12): every model file's SHA-256 equals results/models/manifest_dev.json,
and that manifest is committed and unchanged in Git; the test tables match manifest_test.json and
contain exactly the 1,978 test units of results/splits/shaoxing_test_ids.csv.

The raw-signal models (M_raw = 1D CNN, MiniRocket) were frozen and predicted by
train_shaoxing_raw_models.py (PRD amendment 7); their test predictions are read, not recomputed,
from results_shaoxing_raw/test/{cnn,minirocket}_<T>s/predictions.csv, so that every model enters
the same paired bootstrap.

Writes results/shaoxing_test/:
    predictions.csv         record, model, T, true, pred, p_SR … p_AFL      (feature models)
    metrics.csv             model, T, metric, value                          (all eight models)
    confusion_matrices.csv  model, T, true, pred, n
    bootstrap.csv           quantity, model, T, estimate, lo95, hi95         (PRD §7)
    decision.json           PRD §9 parts 1–3 on the Shaoxing test set
    model_comparison.csv/.md  development CV and test, every model and T (for the report)
    run_info.json
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402
import train_features as TF  # noqa: E402

CLASSES, SEED, WINDOWS = TF.CLASSES, TF.SEED, TF.F.WINDOWS
RESULTS = ecg_io.REPO / "results"
RAW = ecg_io.REPO / "results_shaoxing_raw"
OUT = RESULTS / "shaoxing_test"
N_BOOT = 2000
FEATURE_MODELS = list(TF.MODELS)                      # M_HR, M_feat, LR, MLP, RF, SVM
RAW_MODELS = {"M_raw": "cnn", "MiniRocket": "minirocket"}
ALL_MODELS = ["M_feat", "M_raw", "M_HR", "LR", "MLP", "MiniRocket", "RF", "SVM"]
ROLE = {"M_feat": "main", "M_raw": "main (amendment 7)", "M_HR": "floor", "LR": "secondary", "MLP": "secondary",
        "MiniRocket": "secondary (amendment 7)", "RF": "exploratory (amendment 11)", "SVM": "exploratory (amendment 11)"}


# ---------------------------------------------------------------------------- checks and inputs

def git(*a) -> str:
    return subprocess.run(["git", *a], cwd=ecg_io.REPO, capture_output=True, text=True).stdout.strip()


def check_models() -> dict:
    mpath = RESULTS / "models" / "manifest_dev.json"
    rel = str(mpath.relative_to(ecg_io.REPO))
    if not git("ls-files", rel) or git("status", "--porcelain", "--", "results/models"):
        raise SystemExit("results/models/ is not committed and clean; commit B2 before B3 (PRD §5)")
    manifest = json.loads(mpath.read_text())
    for key, e in manifest["models"].items():
        if ecg_io.sha256_file(ecg_io.REPO / e["file"]) != e["sha256"]:
            raise SystemExit(f"{e['file']}: SHA-256 differs from manifest_dev.json (PRD §12)")
    return manifest


def load_test_tables() -> dict[int, pd.DataFrame]:
    ids = pd.read_csv(RESULTS / "splits" / "shaoxing_test_ids.csv")
    manifest = json.loads((RESULTS / "features" / "manifest_test.json").read_text())
    tables = {}
    for T in WINDOWS:
        path = TF.TABLES / f"features_test_T{T}.csv"
        TF.check_hash(path, manifest["files"][f"T{T}"]["sha256"])
        t = pd.read_csv(path)
        if list(t["record"]) != list(ids["record"]) or not (t["code"].to_numpy() == ids["code"].to_numpy()).all():
            raise SystemExit(f"{path.name}: records or labels differ from shaoxing_test_ids.csv")
        tables[T] = t
    return tables


def load_raw_predictions(ids: pd.DataFrame) -> dict[tuple[str, int], np.ndarray]:
    out = {}
    for model, name in RAW_MODELS.items():
        for T in WINDOWS:
            p = pd.read_csv(RAW / "test" / f"{name}_{T}s" / "predictions.csv").set_index("record").loc[ids["record"]]
            if not (p["true_label"].to_numpy() == ids["code"].to_numpy()).all():
                raise SystemExit(f"{name}_{T}s: true labels differ from shaoxing_test_ids.csv")
            out[(model, T)] = p["pred_label"].to_numpy()
    return out


# ---------------------------------------------------------------------------- vectorised metrics for the bootstrap

def recall_f1(y: np.ndarray, pred: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-class recall and F1 (precision 0 when a class is never predicted), shape (6,) each."""
    cm = np.bincount(y * 6 + pred, minlength=36).reshape(6, 6)
    tp, n_true, n_pred = np.diag(cm), cm.sum(1), cm.sum(0)
    rec = np.divide(tp, n_true, out=np.full(6, np.nan), where=n_true > 0)
    prec = np.divide(tp, n_pred, out=np.zeros(6), where=n_pred > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros(6), where=(prec + rec) > 0)
    return rec, f1


def quantities(y: np.ndarray, preds: dict[tuple[str, int], np.ndarray]) -> dict[tuple[str, str, str], float]:
    """Every bootstrapped quantity of PRD §7 for one (re)sample. Key: (quantity, model, T)."""
    q: dict[tuple[str, str, str], float] = {}
    per = {}
    for (m, T), p in preds.items():
        rec, f1 = recall_f1(y, p)
        per[(m, T)] = (rec, f1)
        q[("R3", m, str(T))] = np.nanmean(rec[TF.R3_CLASSES])
        q[("F1_3", m, str(T))] = f1[TF.R3_CLASSES].mean()
        q[("macro_f1", m, str(T))] = f1.mean()
        q[("macro_recall", m, str(T))] = np.nanmean(rec)
        for c, name in enumerate(CLASSES):
            q[(f"recall_{name}", m, str(T))] = rec[c]
    for m in ALL_MODELS:
        for kind, idx in (("", 0), ("_F1", 1)):
            base = "R3" if not kind else "F1_3"
            for T in WINDOWS:
                q[(f"L{kind}", m, str(T))] = q[(base, m, "10")] - q[(base, m, str(T))]
            drop = {c: per[(m, 10)][idx][i] - per[(m, 2)][idx][i] for i, c in enumerate(CLASSES)}
            for c in CLASSES:
                q[(f"drop{kind}_{c}", m, "10-2")] = drop[c]
            q[(f"drop{kind}_SI_minus_AFL", m, "10-2")] = drop["SI"] - drop["AFL"]
    for kind, base in (("", "R3"), ("_F1", "F1_3")):
        for T in WINDOWS:
            q[(f"G{kind}", "M_raw-M_feat", str(T))] = q[(base, "M_raw", str(T))] - q[(base, "M_feat", str(T))]
        q[(f"dG{kind}", "M_raw-M_feat", "2-10")] = q[(f"G{kind}", "M_raw-M_feat", "2")] - q[(f"G{kind}", "M_raw-M_feat", "10")]
    return q


def bootstrap(y: np.ndarray, preds: dict) -> pd.DataFrame:
    """Paired, class-stratified bootstrap over test units (PRD §7): every model and T on the same resample."""
    point = quantities(y, preds)
    rng = np.random.default_rng(SEED)
    by_class = [np.flatnonzero(y == c) for c in range(6)]
    draws = {k: np.empty(N_BOOT) for k in point}
    for b in range(N_BOOT):
        idx = np.concatenate([rng.choice(ix, size=len(ix), replace=True) for ix in by_class])
        qb = quantities(y[idx], {k: p[idx] for k, p in preds.items()})
        for k, v in qb.items():
            draws[k][b] = v
    rows = [{"quantity": k[0], "model": k[1], "T": k[2], "estimate": point[k],
             "lo95": float(np.nanpercentile(draws[k], 2.5)), "hi95": float(np.nanpercentile(draws[k], 97.5))}
            for k in point]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------- decision rule (PRD §9)

def decide(bs: pd.DataFrame) -> dict:
    g = bs.set_index(["quantity", "model", "T"])
    est = lambda q, m, T: float(g.loc[(q, m, str(T)), "estimate"])  # noqa: E731
    lo = lambda q, m, T: float(g.loc[(q, m, str(T)), "lo95"])       # noqa: E731
    hi = lambda q, m, T: float(g.loc[(q, m, str(T)), "hi95"])       # noqa: E731
    order = [10, 8, 6, 4, 2]

    def part1(models, metric="R3", L="L"):
        mono = {m: all(est(metric, m, a) >= est(metric, m, b) for a, b in zip(order, order[1:])) for m in models}
        l2_above = {m: lo(L, m, 2) > 0 for m in models}
        if all(mono.values()) and all(l2_above.values()):
            verdict = "supported"
        elif all(est(L, m, 2) <= 0 for m in models):
            verdict = "refuted"
        else:
            verdict = "weakened"
        return {"verdict": verdict, "non_increasing_10_to_2": mono, "L2_ci_above_0": l2_above,
                **{f"{L}(2)_{m}": [est(L, m, 2), lo(L, m, 2), hi(L, m, 2)] for m in models}}

    def part2(m="M_feat", kind=""):
        d = {c: est(f"drop{kind}_{c}", m, "10-2") for c in ("SI", "AFIB", "AFL")}
        diff = f"drop{kind}_SI_minus_AFL"
        if d["SI"] > d["AFIB"] > d["AFL"]:
            verdict = "supported"
        elif hi(diff, m, "10-2") < 0:
            verdict = "refuted"
        else:
            verdict = "weakened"
        return {"verdict": verdict, "drops": d, "SI_minus_AFL": [est(diff, m, "10-2"), lo(diff, m, "10-2"), hi(diff, m, "10-2")]}

    def part3(kind=""):
        k = ("dG" + kind, "M_raw-M_feat", "2-10")
        e, l, h = (float(g.loc[k, c]) for c in ("estimate", "lo95", "hi95"))
        verdict = "supported" if l > 0 else ("refuted" if e <= 0 else "weakened")
        return {"verdict": verdict, "dG": [e, l, h],
                "G_by_T": {T: float(g.loc[("G" + kind, "M_raw-M_feat", str(T)), "estimate"]) for T in WINDOWS}}

    out = {
        "site": "Shaoxing test set (1,978 units); intervals: paired class-stratified bootstrap, 2,000 resamples, seed 4400",
        "part1_window_loss": part1(["M_feat", "M_raw"]),
        "part2_which_rhythm_loses_most_M_feat": part2(),
        "part3_raw_vs_features": part3(),
        "F1_check (does not decide, PRD §7)": {"part1": part1(["M_feat", "M_raw"], "F1_3", "L_F1")["verdict"],
                                               "part2": part2(kind="_F1")["verdict"], "part3": part3("_F1")["verdict"]},
        "secondary_and_exploratory_part1 (do not decide)": {m: part1([m])["verdict"] for m in ALL_MODELS
                                                            if m not in ("M_feat", "M_raw")},
        "caveats": [
            "M_raw and MiniRocket deviate from PRD §5 as listed in amendment 7 (final CNN epochs, single seed, "
            "Ridge alpha grid, package versions); ΔG uses M_raw as run.",
            "The CNN seed 4401 / 4402 spread (PRD §7) was not produced.",
            "RF and SVM were added after Stage A results were seen (amendment 11): exploratory only.",
            "M_HR is built on our heart-rate estimate, which fails the 95% check (amendments 4–5).",
        ],
    }
    return out


# ---------------------------------------------------------------------------- development-CV numbers for the comparison table

def dev_cv_metrics() -> pd.DataFrame:
    rows = []
    oof = pd.read_csv(TF.OUT / "oof_predictions.csv")
    for (m, T), g in oof.groupby(["model", "T"]):
        rows.append({"model": m, "T": T, **TF.metrics(g["true"].to_numpy(), g["pred"].to_numpy())})
    sel = json.loads((RAW / "selected_configs.json").read_text())
    for model, name in RAW_MODELS.items():
        for T in WINDOWS:
            cid = sel[f"{name}_{T}s"]["config_id"]
            g = pd.read_csv(RAW / "cv" / f"{T}s" / name / f"config_{cid}" / "oof_predictions.csv")
            rows.append({"model": model, "T": T, **TF.metrics(g["true_label"].to_numpy(), g["pred_label"].to_numpy())})
    return pd.DataFrame(rows)


def comparison(bs: pd.DataFrame, dev: pd.DataFrame, test_m: pd.DataFrame) -> pd.DataFrame:
    g = bs.set_index(["quantity", "model", "T"])
    rows = []
    for m in ALL_MODELS:
        for T in WINDOWS:
            d = dev[(dev.model == m) & (dev["T"] == T)].iloc[0]
            t = test_m[(test_m.model == m) & (test_m["T"] == T)].set_index("metric")["value"]
            r3, f13 = g.loc[("R3", m, str(T))], g.loc[("F1_3", m, str(T))]
            rows.append({"model": m, "role": ROLE[m], "T": T,
                         "dev_R3": d["R3"], "dev_F1_3": d["F1_3"], "dev_macro_f1": d["macro_f1"],
                         "test_R3": r3["estimate"], "test_R3_lo95": r3["lo95"], "test_R3_hi95": r3["hi95"],
                         "test_F1_3": f13["estimate"], "test_F1_3_lo95": f13["lo95"], "test_F1_3_hi95": f13["hi95"],
                         "test_macro_f1": t["macro_f1"], "test_macro_recall": t["macro_recall"],
                         "test_accuracy": t["accuracy"],
                         **{f"test_recall_{c}": t[f"recall_{c}"] for c in CLASSES}})
    return pd.DataFrame(rows)


def markdown(cmp: pd.DataFrame, decision: dict) -> str:
    f = lambda x: f"{x:.3f}"  # noqa: E731
    lines = ["# Model comparison: development CV and Shaoxing test set", "",
             "Generated by `src/predict_test.py`. R3 = mean recall of SI, AFIB, AFL (primary). F1-3 = mean F1 of the "
             "same classes. Test intervals: paired, class-stratified bootstrap, 2,000 resamples, seed 4400. "
             "Development CV is the pooled out-of-fold result of the selected configuration; it decides nothing (PRD §9).",
             "", "## R3 on the Shaoxing test set (95% interval)", "",
             "| Model | Role | " + " | ".join(f"{T} s" for T in WINDOWS) + " |",
             "|---|---|" + "---|" * len(WINDOWS)]
    for m in ALL_MODELS:
        c = cmp[cmp.model == m].set_index("T")
        lines.append(f"| {m} | {ROLE[m]} | " + " | ".join(
            f"{f(c.loc[T, 'test_R3'])} ({f(c.loc[T, 'test_R3_lo95'])}–{f(c.loc[T, 'test_R3_hi95'])})" for T in WINDOWS) + " |")
    for title, col in (("F1-3 on the Shaoxing test set", "test_F1_3"), ("Macro F1 (six classes) on the Shaoxing test set", "test_macro_f1"),
                       ("Accuracy on the Shaoxing test set", "test_accuracy"), ("R3, development CV", "dev_R3"),
                       ("F1-3, development CV", "dev_F1_3")):
        lines += ["", f"## {title}", "", "| Model | " + " | ".join(f"{T} s" for T in WINDOWS) + " |",
                  "|---|" + "---|" * len(WINDOWS)]
        for m in ALL_MODELS:
            c = cmp[cmp.model == m].set_index("T")
            lines.append(f"| {m} | " + " | ".join(f(c.loc[T, col]) for T in WINDOWS) + " |")
    lines += ["", "## Per-class recall on the Shaoxing test set, 2 s and 10 s", "",
              "| Model | T | " + " | ".join(CLASSES) + " |", "|---|---|" + "---|" * 6]
    for m in ALL_MODELS:
        for T in (2, 10):
            r = cmp[(cmp.model == m) & (cmp["T"] == T)].iloc[0]
            lines.append(f"| {m} | {T} s | " + " | ".join(f(r[f'test_recall_{c}']) for c in CLASSES) + " |")
    lines += ["", "## Decision rule (PRD §9), Shaoxing test set", "",
              f"- Part 1, window loss (M_feat and M_raw): **{decision['part1_window_loss']['verdict']}**",
              f"- Part 2, SI loses most (M_feat): **{decision['part2_which_rhythm_loses_most_M_feat']['verdict']}**",
              f"- Part 3, raw loses less than features (ΔG): **{decision['part3_raw_vs_features']['verdict']}**",
              f"- F1 check (does not decide): {decision['F1_check (does not decide, PRD §7)']}",
              "", "Caveats:", ""] + [f"- {c}" for c in decision["caveats"]] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------- main

def main() -> int:
    start = time.time()
    if (OUT / "predictions.csv").exists():
        raise SystemExit("results/shaoxing_test/predictions.csv exists: the test set is predicted once (PRD §14)")
    model_manifest = check_models()
    tables = load_test_tables()
    ids = pd.read_csv(RESULTS / "splits" / "shaoxing_test_ids.csv")
    y = ids["code"].to_numpy()

    preds, pred_rows = {}, []
    for key, e in model_manifest["models"].items():
        est = joblib.load(ecg_io.REPO / e["file"])
        t = tables[e["T"]]
        proba = np.zeros((len(t), 6))
        proba[:, est.classes_] = est.predict_proba(t[e["features"]].to_numpy(float))
        pred = proba.argmax(axis=1)
        preds[(e["model"], e["T"])] = pred
        pred_rows.append(pd.DataFrame({"record": t["record"], "model": e["model"], "T": e["T"], "true": y, "pred": pred,
                                       **{f"p_{c}": proba[:, i] for i, c in enumerate(CLASSES)}}))
    preds.update(load_raw_predictions(ids))

    # Everything is computed in memory first and written at the end, so a failure leaves no partial B3.
    met, conf = [], []
    for m in ALL_MODELS:
        for T in WINDOWS:
            p = preds[(m, T)]
            met += [{"model": m, "T": T, "metric": k, "value": v} for k, v in TF.metrics(y, p).items()]
            cm = np.bincount(y * 6 + p, minlength=36).reshape(6, 6)
            conf += [{"model": m, "T": T, "true": CLASSES[a], "pred": CLASSES[b], "n": int(cm[a, b])}
                     for a in range(6) for b in range(6)]
    test_m = pd.DataFrame(met)
    print(f"bootstrap: {N_BOOT} resamples ...")
    bs = bootstrap(y, preds)
    decision = decide(bs)
    cmp = comparison(bs, dev_cv_metrics(), test_m)
    md = markdown(cmp, decision)

    OUT.mkdir(parents=True, exist_ok=True)
    pd.concat(pred_rows).to_csv(OUT / "predictions.csv", index=False, float_format="%.6g")
    test_m.to_csv(OUT / "metrics.csv", index=False, float_format="%.6g")
    pd.DataFrame(conf).to_csv(OUT / "confusion_matrices.csv", index=False)
    bs.to_csv(OUT / "bootstrap.csv", index=False, float_format="%.6g")
    (OUT / "decision.json").write_text(json.dumps(decision, indent=2, default=float) + "\n")
    cmp.to_csv(OUT / "model_comparison.csv", index=False, float_format="%.4f")
    (OUT / "model_comparison.md").write_text(md)
    (OUT / "run_info.json").write_text(json.dumps({
        "script": "src/predict_test.py", "step": "PRD §5 B3", "git": TF.git_commit(),
        "models_manifest_sha256": ecg_io.sha256_file(RESULTS / "models" / "manifest_dev.json"),
        "test_tables_manifest_sha256": ecg_io.sha256_file(RESULTS / "features" / "manifest_test.json"),
        "raw_predictions": "results_shaoxing_raw/test/*/predictions.csv (amendment 7)",
        "n_boot": N_BOOT, "seed": SEED, "versions": {"python": platform.python_version(), "numpy": np.__version__,
                                                      "pandas": pd.__version__, "scikit-learn": sklearn.__version__},
        "platform": platform.platform(), "seconds": round(time.time() - start, 1)}, indent=2) + "\n")
    print((OUT / "model_comparison.md").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
