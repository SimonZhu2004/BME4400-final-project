"""Step C5: predict Ningbo once with the Stage B models (PRD §5 C5; amendments 13, 14).

    python src/predict_ningbo.py            # once; refuses if results/ningbo/predictions.csv exists

Models (all frozen on the 7,909 Shaoxing development units, the same models that predicted the Shaoxing test set):
  * model_jinze: M_HR, M_feat, LR, MLP, RF, SVM          results/models/manifest_dev.json
  * model_simon (raw signal): M_raw (CNN), MiniRocket   results_shaoxing_raw/model_manifest.json
    preprocessing and architecture imported unchanged from train_shaoxing_raw_models.py; CPU.
Every model file's SHA-256 is checked against its manifest first.

Evaluation (amendments 14, 15): AFIB has 0 Ningbo units. AFIB and AFL are combined into one class AF/AFL: a prediction
of AFIB or AFL is correct for an AFL-labelled unit (predictions and labels are mapped AFIB -> AFL before scoring).
Primary R3 = mean recall of SI and AF/AFL; F1-3, macro F1 (five classes), parts 1-3 and the gap G on the merged classes.
Site gap: the same merge at both sites, R3_merged(Shaoxing test) - R3(Ningbo). Secondary: R3_strict = mean recall of SI
and AFL without merging (amendment 14). Paired, class-stratified bootstrap, 2,000 resamples, seed 4400.

Writes results/ningbo/: predictions.csv (one column per model and T), scores.npz (probabilities / margins),
metrics.csv, confusion_matrices.csv, bootstrap.csv, decision.json, model_comparison.csv/.md, run_info.json.
"""
from __future__ import annotations

import importlib.util
import json
import platform
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combine_runs as CR  # noqa: E402
import ecg_io  # noqa: E402
import predict_test as PT  # noqa: E402
import train_features as TF  # noqa: E402

RES = ecg_io.REPO / "results"
OUT = RES / "ningbo"
CLASSES, W, SEED = TF.CLASSES, PT.WINDOWS, PT.SEED
SI, AFIB, AFL = 3, 4, 5
CHUNK = 1024


# ---------------------------------------------------------------------------- models

def check_manifests():
    ours = PT.check_models()                       # committed, clean, every SHA-256 equal
    simon = json.loads((PT.RAW / "model_manifest.json").read_text())
    for key, e in simon.items():
        path = PT.RAW / "models" / Path(e["path"].replace("\\", "/")).name
        if ecg_io.sha256_file(path) != e["sha256"]:
            raise SystemExit(f"{path}: SHA-256 differs from results_shaoxing_raw/model_manifest.json")
        e["local_path"] = path
    return ours, simon


def simon_module():
    """train_shaoxing_raw_models.py, unchanged; its main() normally sets these globals."""
    import torch
    from scipy.io import loadmat
    from scipy.signal import decimate
    from torch import nn
    spec = importlib.util.spec_from_file_location("shaoxing_raw", ecg_io.REPO / "train_shaoxing_raw_models.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.np, mod.pd, mod.loadmat, mod.decimate, mod.torch, mod.nn = np, pd, loadmat, decimate, torch, nn
    return mod


def predict_raw(units: pd.DataFrame, simon: dict) -> dict:
    import torch
    torch.set_num_threads(8)
    mod = simon_module()
    cnn, mr = {}, {}
    for T in W:
        ck = torch.load(simon[f"cnn_{T}s"]["local_path"], map_location="cpu", weights_only=True)
        m = mod.build_cnn()
        m.load_state_dict(ck["state_dict"])
        m.eval()
        cnn[T] = m
        mr[T] = joblib.load(simon[f"minirocket_{T}s"]["local_path"])
    scores = {(k, T): [] for k in ("M_raw", "MiniRocket") for T in W}
    t0 = time.time()
    for start in range(0, len(units), CHUNK):
        part = units.iloc[start:start + CHUNK]
        sigs = []
        for r in part.itertuples():
            s = ecg_io.load_part1_signal(ecg_io.DEFAULT_DATA_ROOT, r.record, r.folder)
            if ecg_io.signal_sha256(s) != r.signal_sha256:
                raise SystemExit(f"{r.record}: signal hash differs from results/ningbo/units.csv")
            sigs.append(s)
        for T in W:
            x = np.stack([mod.preprocess_crop(s, T) for s in sigs])
            with torch.no_grad():
                p = torch.softmax(cnn[T](torch.from_numpy(x)), dim=1).numpy()
            scores[("M_raw", T)].append(p)
            margin = np.asarray(mr[T].decision_function(np.ascontiguousarray(x)))
            sc = np.full((len(x), 6), -np.inf)
            sc[:, mr[T].classes_] = margin
            scores[("MiniRocket", T)].append(sc)
        print(f"  raw models: {min(start + CHUNK, len(units))}/{len(units)} units, {time.time() - t0:.0f} s", flush=True)
    return {k: np.concatenate(v) for k, v in scores.items()}


def predict_features(units: pd.DataFrame, ours: dict) -> dict:
    man = json.loads((RES / "features" / "manifest_ningbo.json").read_text())
    tables = {}
    for T in W:
        path = TF.TABLES / f"features_ningbo_T{T}.csv"
        TF.check_hash(path, man["files"][f"T{T}"]["sha256"])
        t = pd.read_csv(path)
        if list(t["record"]) != list(units["record"]) or not (t["code"].to_numpy() == units["code"].to_numpy()).all():
            raise SystemExit(f"{path.name}: records or labels differ from results/ningbo/units.csv")
        tables[T] = t
    scores = {}
    for e in ours["models"].values():
        est = joblib.load(ecg_io.REPO / e["file"])
        p = np.zeros((len(units), 6))
        p[:, est.classes_] = est.predict_proba(tables[e["T"]][e["features"]].to_numpy(float))
        scores[(e["model"], e["T"])] = p
    return scores


# ---------------------------------------------------------------------------- metrics (amendment 14)

def merge(v: np.ndarray) -> np.ndarray:
    """AFIB -> AFL: one class AF/AFL (amendment 15)."""
    return np.where(v == AFIB, AFL, v)


R3M = [SI, AFL]          # R3 classes after the merge: SI and AF/AFL


def site_metrics(y: np.ndarray, pred: np.ndarray) -> dict:
    ym, pm = merge(y), merge(pred)
    rec, f1 = PT.recall_f1(ym, pm)
    rs, _ = PT.recall_f1(y, pred)
    present = [c for c in range(6) if np.sum(ym == c) > 0]
    out = {"R3": float(np.mean(rec[R3M])), "F1_3": float(np.mean(f1[R3M])), "macro_f1": float(np.mean(f1[present])),
           "macro_recall": float(np.mean(rec[present])), "accuracy": float(np.mean(ym == pm)),
           "R3_strict": float(np.mean(rs[R3M]))}
    for c, name in enumerate(CLASSES):
        if c == AFIB:
            continue
        key = "AF/AFL" if c == AFL else name
        out[f"recall_{key}"] = float(rec[c]) if c in present else float("nan")
        out[f"f1_{key}"] = float(f1[c]) if c in present else float("nan")
    out["recall_AFL_strict"] = float(rs[AFL])
    return out


def quantities(y, preds, shx=None) -> dict:
    """Bootstrapped quantities for one (re)sample, on the merged classes. shx = (y, preds) of the Shaoxing test set."""
    q, per = {}, {}
    ym = merge(y)
    for (m, T), p in preds.items():
        rec, f1 = PT.recall_f1(ym, merge(p))
        rs, _ = PT.recall_f1(y, p)
        per[(m, T)] = (rec, f1)
        q[("R3", m, str(T))] = rec[R3M].mean()
        q[("F1_3", m, str(T))] = f1[R3M].mean()
        q[("R3_strict", m, str(T))] = rs[R3M].mean()
        q[("recall_SI", m, str(T))] = rec[SI]
        q[("recall_AF/AFL", m, str(T))] = rec[AFL]
    for m in PT.ALL_MODELS:
        for kind, base, idx in (("", "R3", 0), ("_F1", "F1_3", 1)):
            for T in W:
                q[(f"L{kind}", m, str(T))] = q[(base, m, "10")] - q[(base, m, str(T))]
            for c, name in ((SI, "SI"), (AFL, "AF/AFL")):
                q[(f"drop{kind}_{name}", m, "10-2")] = per[(m, 10)][idx][c] - per[(m, 2)][idx][c]
            q[(f"drop{kind}_SI_minus_AF/AFL", m, "10-2")] = q[(f"drop{kind}_SI", m, "10-2")] - q[(f"drop{kind}_AF/AFL", m, "10-2")]
    for kind, base in (("", "R3"), ("_F1", "F1_3")):
        for T in W:
            q[(f"G{kind}", "M_raw-M_feat", str(T))] = q[(base, "M_raw", str(T))] - q[(base, "M_feat", str(T))]
        q[(f"dG{kind}", "M_raw-M_feat", "2-10")] = q[(f"G{kind}", "M_raw-M_feat", "2")] - q[(f"G{kind}", "M_raw-M_feat", "10")]
    if shx is not None:
        ys, ps = shx
        for (m, T), p in ps.items():
            rec, _ = PT.recall_f1(merge(ys), merge(p))
            q[("R3_merged_shaoxing", m, str(T))] = rec[R3M].mean()
            q[("site_gap", m, str(T))] = rec[R3M].mean() - q[("R3", m, str(T))]
    return q


def bootstrap(y, preds, ys, ps) -> pd.DataFrame:
    point = quantities(y, preds, (ys, ps))
    rng = np.random.default_rng(SEED)
    by_class = [np.flatnonzero(y == c) for c in range(6) if np.sum(y == c) > 0]
    shx_resamples = CR.resamples(ys)                 # the Shaoxing-test resamples of predict_test.py, b paired with b
    draws = {k: np.empty(PT.N_BOOT) for k in point}
    for b in range(PT.N_BOOT):
        idx = np.concatenate([rng.choice(ix, size=len(ix), replace=True) for ix in by_class])
        sidx = next(shx_resamples)
        qb = quantities(y[idx], {k: p[idx] for k, p in preds.items()},
                        (ys[sidx], {k: p[sidx] for k, p in ps.items()}))
        for k, v in qb.items():
            draws[k][b] = v
        if (b + 1) % 500 == 0:
            print(f"  bootstrap {b + 1}/{PT.N_BOOT}", flush=True)
    return pd.DataFrame([{"quantity": k[0], "model": k[1], "T": k[2], "estimate": point[k],
                          "lo95": float(np.nanpercentile(draws[k], 2.5)), "hi95": float(np.nanpercentile(draws[k], 97.5))}
                         for k in point])


def decide(bs: pd.DataFrame) -> dict:
    g = bs.set_index(["quantity", "model", "T"])
    v = lambda q, m, T, c="estimate": float(g.loc[(q, m, str(T)), c])  # noqa: E731
    order = [10, 8, 6, 4, 2]

    def part1(models, metric="R3", L="L"):
        mono = {m: all(v(metric, m, a) >= v(metric, m, b) for a, b in zip(order, order[1:])) for m in models}
        above = {m: v(L, m, 2, "lo95") > 0 for m in models}
        verdict = ("supported" if all(mono.values()) and all(above.values())
                   else "refuted" if all(v(L, m, 2) <= 0 for m in models) else "weakened")
        return {"verdict": verdict, "non_increasing_10_to_2": mono, "L2_ci_above_0": above,
                **{f"{L}(2)_{m}": [v(L, m, 2), v(L, m, 2, "lo95"), v(L, m, 2, "hi95")] for m in models}}

    def part2(kind=""):
        d = {c: v(f"drop{kind}_{c}", "M_feat", "10-2") for c in ("SI", "AF/AFL")}
        k = f"drop{kind}_SI_minus_AF/AFL"
        verdict = ("supported" if d["SI"] > d["AF/AFL"] else
                   "refuted" if v(k, "M_feat", "10-2", "hi95") < 0 else "weakened")
        return {"verdict": verdict, "drops": d, "SI_minus_AF/AFL": [v(k, "M_feat", "10-2"), v(k, "M_feat", "10-2", "lo95"), v(k, "M_feat", "10-2", "hi95")],
                "note": "AFIB and AFL combined (amendment 15): judged as drop_SI > drop_AF/AFL"}

    def part3(kind=""):
        e, lo, hi = (v("dG" + kind, "M_raw-M_feat", "2-10", c) for c in ("estimate", "lo95", "hi95"))
        return {"verdict": "supported" if lo > 0 else ("refuted" if e <= 0 else "weakened"), "dG": [e, lo, hi],
                "G_by_T": {T: v("G" + kind, "M_raw-M_feat", T) for T in W}}

    return {"site": "Ningbo (31,368 units; R3 over SI and AF/AFL, AFIB and AFL combined, amendment 15)",
            "part1_window_loss": part1(["M_feat", "M_raw"]),
            "part2_SI_vs_AF_AFL_M_feat": part2(), "part3_raw_vs_features": part3(),
            "F1_check (does not decide)": {"part1": part1(["M_feat", "M_raw"], "F1_3", "L_F1")["verdict"],
                                           "part2": part2("_F1")["verdict"], "part3": part3("_F1")["verdict"]},
            "secondary_and_exploratory_part1 (do not decide)": {m: part1([m])["verdict"] for m in PT.ALL_MODELS
                                                                if m not in ("M_feat", "M_raw")},
            "caveats": ["Models trained on the 7,909 Shaoxing development units (amendment 13), not all 9,887.",
                        "Ningbo has no AFIB-coded record; its AFL code very likely includes atrial fibrillation, so AFIB and AFL are combined (amendments 14, 15).",
                        "M_raw carries the deviations of amendment 7 (single seed, fixed final epochs)."]}


def markdown(cmp: pd.DataFrame, decision: dict, check: dict) -> str:
    f = lambda x: "–" if pd.isna(x) else f"{x:.3f}"  # noqa: E731
    head = "| Model | " + " | ".join(f"{T} s" for T in W) + " |\n|---|" + "---|" * len(W)
    L = ["# Ningbo (external site): every model", "",
         f"Generated by `src/predict_ningbo.py`. {check['units']:,} Ningbo units "
         f"({', '.join(f'{k} {v:,}' for k, v in check['counts_per_class'].items())}). Models are the Stage B models frozen on the "
         "7,909 Shaoxing development units (amendment 13): model_jinze feature models and model_simon (raw signal). "
         "AFIB has 0 Ningbo units; **AFIB and AFL are combined into one class AF/AFL** (a prediction of AFIB or AFL is correct "
         "for an AFL-labelled unit; amendment 15). **R3 = mean recall of SI and AF/AFL.** Intervals: paired, class-stratified "
         "bootstrap, 2,000 resamples, seed 4400.", ""]
    for title, col, ci in (("R3 (SI, AF/AFL), 95% interval", "R3", True),
                           ("Secondary: R3_strict (SI, AFL; AFIB predictions count as wrong)", "R3_strict", True),
                           ("F1-3 (SI, AF/AFL)", "F1_3", False), ("Macro F1 (SR, SB, ST, SI, AF/AFL)", "macro_f1", False),
                           ("Accuracy (AF/AFL combined)", "accuracy", False),
                           ("Site gap: R3(SI, AF/AFL) Shaoxing test − Ningbo, 95% interval", "site_gap", True)):
        L += [f"## {title}", "", head]
        for m in PT.ALL_MODELS:
            c = cmp[cmp.model == m].set_index("T")
            L.append(f"| {m} | " + " | ".join(
                f"{f(c.loc[T, col])} ({f(c.loc[T, col + '_lo95'])}–{f(c.loc[T, col + '_hi95'])})" if ci else f(c.loc[T, col])
                for T in W) + " |")
        L.append("")
    rc = ["SR", "SB", "ST", "SI", "AF/AFL"]
    L += ["## Per-class recall at 2 s and 10 s", "", "| Model | T | " + " | ".join(rc) + " | AFL strict |",
          "|---|---|" + "---|" * 6]
    for m in PT.ALL_MODELS:
        for T in (2, 10):
            r = cmp[(cmp.model == m) & (cmp["T"] == T)].iloc[0]
            L.append(f"| {m} | {T} s | " + " | ".join(f(r[f'recall_{c}']) for c in rc) + f" | {f(r.recall_AFL_strict)} |")
    L += ["", "## Decision rule (PRD §9) at Ningbo", "",
          f"- Part 1, window loss (M_feat and M_raw): **{decision['part1_window_loss']['verdict']}**",
          f"- Part 2, SI loses more than AF/AFL (M_feat): **{decision['part2_SI_vs_AF_AFL_M_feat']['verdict']}**",
          f"- Part 3, raw loses less than features (ΔG): **{decision['part3_raw_vs_features']['verdict']}**",
          f"- F1 check (does not decide): {decision['F1_check (does not decide)']}", "", "Caveats:", ""]
    L += [f"- {c}" for c in decision["caveats"]] + [""]
    return "\n".join(L)


# ---------------------------------------------------------------------------- main

def main() -> int:
    start = time.time()
    if (OUT / "predictions.csv").exists():
        raise SystemExit("results/ningbo/predictions.csv exists: Ningbo is predicted once (PRD §14)")
    ours, simon = check_manifests()
    units = pd.read_csv(OUT / "units.csv")
    check = json.loads((OUT / "unit_check.json").read_text())
    if ecg_io.sha256_file(OUT / "units.csv") != check["units_csv_sha256"]:
        raise SystemExit("results/ningbo/units.csv differs from unit_check.json")
    y = units["code"].to_numpy()
    print(f"Ningbo units {len(y)}; R3 classes SI and AF/AFL (amendment 15)")

    scores = predict_features(units, ours)
    print(f"feature models done, {time.time() - start:.0f} s")
    scores.update(predict_raw(units, simon))
    preds = {k: s.argmax(axis=1) for k, s in scores.items()}

    ids = pd.read_csv(RES / "splits" / "shaoxing_test_ids.csv")
    ys = ids["code"].to_numpy()
    sp = pd.read_csv(RES / "shaoxing_test" / "predictions.csv")
    ps = {(m, T): g.set_index("record").loc[ids["record"], "pred"].to_numpy() for (m, T), g in sp.groupby(["model", "T"])}
    ps.update(PT.load_raw_predictions(ids))

    met, conf, rows = [], [], []
    for m in PT.ALL_MODELS:
        for T in W:
            p = preds[(m, T)]
            sm = site_metrics(y, p)
            met += [{"model": m, "T": T, "metric": k, "value": v} for k, v in sm.items()]
            cm = np.bincount(y * 6 + p, minlength=36).reshape(6, 6)
            conf += [{"model": m, "T": T, "true": CLASSES[a], "pred": CLASSES[b], "n": int(cm[a, b])}
                     for a in range(6) for b in range(6)]
            rows.append({"model": m, "T": T, **sm})
    print("bootstrap ...")
    bs = bootstrap(y, preds, ys, ps)
    decision = decide(bs)
    g = bs.set_index(["quantity", "model", "T"])
    cmp = pd.DataFrame(rows)
    for col, q in (("R3", "R3"), ("R3_strict", "R3_strict"), ("site_gap", "site_gap")):
        if col == "site_gap":
            cmp["site_gap"] = [g.loc[(q, r.model, str(r.T)), "estimate"] for r in cmp.itertuples()]
        cmp[f"{col}_lo95"] = [g.loc[(q, r.model, str(r.T)), "lo95"] for r in cmp.itertuples()]
        cmp[f"{col}_hi95"] = [g.loc[(q, r.model, str(r.T)), "hi95"] for r in cmp.itertuples()]
    md = markdown(cmp, decision, check)

    wide = units[["record", "label", "code"]].copy()
    for m in PT.ALL_MODELS:
        for T in W:
            wide[f"{m}_T{T}"] = preds[(m, T)]
    wide.to_csv(OUT / "predictions.csv", index=False)
    np.savez_compressed(OUT / "scores.npz", records=units["record"].to_numpy(),
                        **{f"{m}_T{T}": s.astype(np.float32) for (m, T), s in scores.items()})
    pd.DataFrame(met).to_csv(OUT / "metrics.csv", index=False, float_format="%.6g")
    pd.DataFrame(conf).to_csv(OUT / "confusion_matrices.csv", index=False)
    bs.to_csv(OUT / "bootstrap.csv", index=False, float_format="%.6g")
    (OUT / "decision.json").write_text(json.dumps(decision, indent=2, default=float) + "\n")
    cmp.to_csv(OUT / "model_comparison.csv", index=False, float_format="%.4f")
    (OUT / "model_comparison.md").write_text(md)
    import torch
    (OUT / "run_info.json").write_text(json.dumps({
        "script": "src/predict_ningbo.py", "step": "PRD §5 C5 (amendments 13, 14, 15)", "git": TF.git_commit(),
        "models": {"model_jinze": "results/models/manifest_dev.json", "model_simon (raw signal)": "results_shaoxing_raw/model_manifest.json"},
        "r3_classes": ["SI", "AF/AFL (AFIB and AFL combined)"], "n_boot": PT.N_BOOT, "seed": SEED,
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                     "scikit-learn": sklearn.__version__, "torch": torch.__version__},
        "device": "cpu", "platform": platform.platform(), "seconds": round(time.time() - start, 1)}, indent=2) + "\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
