"""Put every Shaoxing test-set result of the project in one table, labelled by run (PRD amendment 12).

    python src/combine_runs.py

Three separate runs predicted the same 1,978 Shaoxing test units:
    model_jinze               src/train_features.py + predict_test.py  M_HR, M_feat, LR, MLP, RF, SVM  results/shaoxing_test/
    model_simon (raw signal)  train_shaoxing_raw_models.py             CNN (M_raw), MiniRocket         results_shaoxing_raw/
    model_simon (features)    Simon's feature-model run                lr, rf, gb, pca_knn, svm        results_shaoxing_feature_models/
The first two are the PRD B3 results (amendments 7, 9, 11). model_simon (features) is a separate run on the same 16 features
with its own grids and its own copy of the test tables; it is reported beside them and decides nothing.

Reads only committed prediction files (no model, no signal, no feature table). Intervals: the same paired,
class-stratified bootstrap as src/predict_test.py (2,000 resamples, seed 4400, same resamples).
Writes results/shaoxing_test/all_runs_comparison.csv and .md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402
import predict_test as PT  # noqa: E402
import train_features as TF  # noqa: E402

RUN3 = ecg_io.REPO / "results_shaoxing_feature_models"
RUN3_NAMES = {"gb": "GB", "lr": "LR", "rf": "RF", "svm": "SVM", "pca_knn": "PCA+KNN"}
RUN_LABEL = {1: "model_jinze", 2: "model_simon (raw signal)", 3: "model_simon (features)"}


def load_predictions(y: np.ndarray, records: pd.Series) -> tuple[dict, dict]:
    """(run, model, T) -> predicted codes; (run, model, T) -> dev-CV pooled R3."""
    preds, dev = {}, {}
    p1 = pd.read_csv(TF.RESULTS / "shaoxing_test" / "predictions.csv")
    for (m, T), g in p1.groupby(["model", "T"]):
        g = g.set_index("record").loc[records]
        preds[(1, m, T)] = g["pred"].to_numpy()
    sel1 = json.loads((TF.OUT / "selected_configs.json").read_text())
    for m in TF.MODELS:
        for T in PT.WINDOWS:
            dev[(1, m, T)] = sel1[m][f"T{T}"]["pooled_R3"]
    raw = PT.load_raw_predictions(pd.DataFrame({"record": records, "code": y}))
    sel2 = json.loads((PT.RAW / "selected_configs.json").read_text())
    for (m, T), p in raw.items():
        preds[(2, m, T)] = p
        dev[(2, m, T)] = sel2[f"{PT.RAW_MODELS[m]}_{T}s"]["development_selection_score"]
    sel3 = json.loads((RUN3 / "selected_configs.json").read_text())
    for name, m in RUN3_NAMES.items():
        for T in PT.WINDOWS:
            g = pd.read_csv(RUN3 / "test" / f"{name}_{T}s" / "predictions.csv").set_index("record").loc[records]
            if not (g["code"].to_numpy() == y).all():
                raise SystemExit(f"run 3 {name}_{T}s: labels differ from shaoxing_test_ids.csv")
            preds[(3, m, T)] = g["pred_code"].to_numpy()
            dev[(3, m, T)] = sel3[f"{name}_{T}s"]["pooled_oof_r3"]
    return preds, dev


def resamples(y: np.ndarray):
    """Exactly the resamples of predict_test.bootstrap (same generator, same order of draws)."""
    rng = np.random.default_rng(PT.SEED)
    by_class = [np.flatnonzero(y == c) for c in range(6)]
    for _ in range(PT.N_BOOT):
        yield np.concatenate([rng.choice(ix, size=len(ix), replace=True) for ix in by_class])


def main() -> int:
    ids = pd.read_csv(TF.RESULTS / "splits" / "shaoxing_test_ids.csv")
    y = ids["code"].to_numpy()
    preds, dev = load_predictions(y, ids["record"])

    draws = {k: [] for k in preds}
    for idx in resamples(y):
        for k, p in preds.items():
            rec, f1 = PT.recall_f1(y[idx], p[idx])
            draws[k].append((np.nanmean(rec[TF.R3_CLASSES]), f1[TF.R3_CLASSES].mean()))
    rows = []
    for (run, m, T), p in preds.items():
        met = TF.metrics(y, p)
        d = np.array(draws[(run, m, T)])
        rows.append({"run": run, "run_label": RUN_LABEL[run], "model": m, "T": T, "dev_R3": dev[(run, m, T)],
                     "test_R3": met["R3"], "test_R3_lo95": np.percentile(d[:, 0], 2.5), "test_R3_hi95": np.percentile(d[:, 0], 97.5),
                     "test_F1_3": met["F1_3"], "test_F1_3_lo95": np.percentile(d[:, 1], 2.5), "test_F1_3_hi95": np.percentile(d[:, 1], 97.5),
                     "test_macro_f1": met["macro_f1"], "test_accuracy": met["accuracy"],
                     **{f"test_recall_{c}": met[f"recall_{c}"] for c in TF.CLASSES}})
    out = pd.DataFrame(rows).sort_values(["run", "model", "T"])

    # The run 1 / run 2 intervals must equal results/shaoxing_test/bootstrap.csv (same resamples).
    bs = pd.read_csv(TF.RESULTS / "shaoxing_test" / "bootstrap.csv")
    bs = bs[bs.quantity == "R3"].set_index(["model", "T"])
    for r in out[out.run < 3].itertuples():
        b = bs.loc[(r.model, str(r.T)) if isinstance(bs.index[0][1], str) else (r.model, r.T)]
        if not np.isclose([r.test_R3_lo95, r.test_R3_hi95], [b.lo95, b.hi95], atol=1e-6).all():
            raise SystemExit(f"bootstrap mismatch for {r.model} T={r.T}")

    dest = TF.RESULTS / "shaoxing_test"
    out.to_csv(dest / "all_runs_comparison.csv", index=False, float_format="%.4f")
    (dest / "all_runs_comparison.md").write_text(markdown(out))
    print((dest / "all_runs_comparison.md").read_text())
    return 0


def markdown(out: pd.DataFrame) -> str:
    f = lambda x: f"{x:.3f}"  # noqa: E731
    order = [(1, "M_feat"), (1, "M_HR"), (1, "LR"), (1, "MLP"), (1, "RF"), (1, "SVM"),
             (2, "M_raw"), (2, "MiniRocket"),
             (3, "GB"), (3, "LR"), (3, "RF"), (3, "SVM"), (3, "PCA+KNN")]
    W = PT.WINDOWS
    head = "| Run | Model | " + " | ".join(f"{T} s" for T in W) + " |\n|---|---|" + "---|" * len(W)
    L = ["# All Shaoxing test-set results, by run", "",
         "Every result in this project on the same 1,978 Shaoxing test units, from **three separate runs**:", "",
         "- **model_jinze** (`src/train_features.py`, `src/predict_test.py`): feature models; PRD B3. M_feat is the "
         "main feature model, M_HR the floor, LR and MLP secondary, RF and SVM exploratory (amendment 11).",
         "- **model_simon (raw signal)** (`train_shaoxing_raw_models.py`, `results_shaoxing_raw/`): PRD B3 under "
         "amendment 7. M_raw (CNN) is the main raw model, MiniRocket secondary.",
         "- **model_simon (features)** (`results_shaoxing_feature_models/`): the same 16 features and split, its own "
         "grids, model selection and copy of the test tables; a separate run, reported beside the others, decides "
         "nothing (amendment 12). GB is the same model family as M_feat.", "",
         "The PRD §9 decision uses M_feat from model_jinze and M_raw from model_simon (raw signal) only "
         "(`model_comparison.md`, `decision.json`). "
         "R3 = mean recall of SI, AFIB, AFL. Intervals: paired, class-stratified bootstrap over test units, "
         "2,000 resamples, seed 4400, the same resamples for every run.", ""]

    def section(title, fn):
        L.extend([f"## {title}", "", head])
        for run, m in order:
            c = out[(out.run == run) & (out.model == m)].set_index("T")
            L.append(f"| {RUN_LABEL[run]} | {m} | " + " | ".join(fn(c.loc[T]) for T in W) + " |")
        L.append("")

    section("Test R3 (95% interval)", lambda r: f"{f(r.test_R3)} ({f(r.test_R3_lo95)}–{f(r.test_R3_hi95)})")
    section("Test F1-3 (95% interval)", lambda r: f"{f(r.test_F1_3)} ({f(r.test_F1_3_lo95)}–{f(r.test_F1_3_hi95)})")
    section("Test macro F1 (six classes)", lambda r: f(r.test_macro_f1))
    section("Test accuracy", lambda r: f(r.test_accuracy))
    section("Development CV R3 (pooled OOF, selected configuration)", lambda r: f(r.dev_R3))
    L.extend(["## Per-class test recall at 2 s and 10 s", "",
              "| Run | Model | T | " + " | ".join(TF.CLASSES) + " |", "|---|---|---|" + "---|" * 6])
    for run, m in order:
        for T in (2, 10):
            r = out[(out.run == run) & (out.model == m) & (out["T"] == T)].iloc[0]
            L.append(f"| {RUN_LABEL[run]} | {m} | {T} s | " + " | ".join(f(r[f'test_recall_{c}']) for c in TF.CLASSES) + " |")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
