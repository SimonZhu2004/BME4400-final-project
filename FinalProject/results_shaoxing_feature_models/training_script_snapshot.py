"""Shaoxing feature models: five-fold grid search, full-development refit, test.

Use the bme4400-raw interpreter (no Torch/NeuroKit2 required):
    python train_shaoxing_feature_models.py --check-data-only
    python train_shaoxing_feature_models.py --jobs 4
Optional separate stages:
    python train_shaoxing_feature_models.py --stage train --jobs 4
    python train_shaoxing_feature_models.py --stage evaluate

Uses the existing 7,909/1,978 split and frozen five folds, never a new split.
At each of 2/4/6/8/10 seconds, tunes logistic regression, random forest,
histogram gradient boosting, PCA+KNN and kernel SVM using the grids below.
Imputation, scaling and PCA are fitted INSIDE each training fold. GridSearchCV
selects by pooled OOF R3 (SI/AFIB/AFL mean recall), matching raw-model selection.
A support-weighted fold contribution makes its five-fold mean exactly pooled
R3. Ordinary fold R3, precision, recall and F1 are also saved for every setting.

Selected models have OOF predictions exported and are refitted on ALL development
rows. ALL pipelines and hashes are saved/frozen before ANY test feature table
is read. A marker prevents accidentally evaluating a run twice. Training never
overwrites a previous run. Defaults save 25 models in results_shaoxing_feature_models.

Metrics: per-class/macro precision, recall, F1, OvR AUROC and AUPRC (average
precision), R3, F1-3, accuracy and confusion matrices. SVM uses decision margins
for ranking and SVC.predict for classes (not argmax of margins). CV AUROC/AP are
fold mean/std; scores from different fitted models are not pooled. Selected CV
values are development estimates, not an independent test result.

The current five-model request supersedes the old model list/control gate.
The old failed heart-rate control remains recorded in its original run folder;
this script neither relabels it as passed nor changes the teammate's PRD.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import time
import warnings
from pathlib import Path

# Each fit uses one core; --jobs controls the number of separate CV workers.
# This also avoids an unnecessary Windows physical-core discovery subprocess.
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "1")
import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix,
                             make_scorer, precision_recall_fscore_support,
                             precision_score, recall_score, f1_score, roc_auc_score)
from sklearn.model_selection import GridSearchCV, ParameterGrid, PredefinedSplit
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from threadpoolctl import threadpool_limits

BASE = Path(__file__).resolve().parent
CLASSES = ["SR", "SB", "ST", "SI", "AFIB", "AFL"]
LABELS = np.arange(6)
MODELS = ["lr", "rf", "gb", "pca_knn", "svm"]
WINDOWS = [2, 4, 6, 8, 10]
SPLIT_HASHES = {
    "shaoxing_units.csv": "b708bacdaa9d986112c9b2c232b798184629202fc15213199c1b345f6372e5a3",
    "shaoxing_test_ids.csv": "2c95db54fdc3d65e611b0a8c8c7ea1f0e867dfdf4d545f982eb30945757c9d8a",
    "shaoxing_dev_folds.csv": "252f3eed531bee991abf774adaa82ecdd924e511bf426ade619fcce006047b28",
}
PINS = {"numpy": "2.3.5", "pandas": "2.3.3", "scipy": "1.16.3",
        "scikit-learn": "1.7.2", "joblib": "1.5.2"}


def log(message):
    print(time.strftime("[%H:%M:%S] ") + message, flush=True)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(jsonable(obj), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def grids(model):
    return {
        "lr": {"model__C": [0.01, 0.1, 1.0, 10.0], "model__class_weight": [None, "balanced"]},
        "rf": {"model__n_estimators": [200, 400], "model__max_depth": [None, 12],
               "model__min_samples_leaf": [1, 3], "model__max_features": ["sqrt", 0.75]},
        "gb": {"model__learning_rate": [0.05, 0.1], "model__max_leaf_nodes": [15, 31],
               "model__max_iter": [200, 400], "model__l2_regularization": [0.0, 1.0]},
        "pca_knn": {"pca__n_components": [0.80, 0.95], "model__n_neighbors": [5, 15, 31],
                    "model__weights": ["uniform", "distance"], "model__p": [1, 2]},
        "svm": [
            {"model__kernel": ["rbf"], "model__C": [0.1, 1.0, 10.0], "model__gamma": ["scale", 0.01, 0.1]},
            {"model__kernel": ["poly"], "model__C": [0.1, 1.0, 10.0], "model__gamma": ["scale"], "model__degree": [2, 3]},
        ],
    }[model]


def build_pipeline(model, seed=4400):
    imputer = SimpleImputer(strategy="median", keep_empty_features=True)
    scaler = StandardScaler()
    if model == "lr":
        learner = LogisticRegression(solver="lbfgs", max_iter=5000, random_state=seed)
        steps = [("imputer", imputer), ("scaler", scaler)]
    elif model == "rf":
        learner = RandomForestClassifier(class_weight="balanced", n_jobs=1, random_state=seed)
        steps = [("imputer", imputer)]
    elif model == "gb":
        learner = HistGradientBoostingClassifier(class_weight="balanced", early_stopping=False, random_state=seed)
        steps = []  # Native support for missing features.
    elif model == "pca_knn":
        learner = KNeighborsClassifier(algorithm="brute", n_jobs=1)
        steps = [("imputer", imputer), ("scaler", scaler), ("pca", PCA(svd_solver="full"))]
    elif model == "svm":
        learner = SVC(class_weight="balanced", probability=False, decision_function_shape="ovr",
                      cache_size=512, random_state=seed)
        steps = [("imputer", imputer), ("scaler", scaler)]
    else:
        raise ValueError(f"Unknown model: {model}")
    return Pipeline(steps + [("model", learner)])


def pooled_r3_contribution(y_true, y_pred, supports, folds=5):
    """Mean over the five folds equals pooled OOF R3 exactly."""
    return float(folds * np.mean([np.count_nonzero((y_true == c) & (y_pred == c)) / supports[c]
                                  for c in (3, 4, 5)]))


def scoring(y):
    return {
        "selection_r3": make_scorer(pooled_r3_contribution, supports=np.bincount(y, minlength=6).tolist()),
        "r3": make_scorer(recall_score, labels=[3, 4, 5], average="macro", zero_division=0),
        "macro_f1": make_scorer(f1_score, labels=LABELS, average="macro", zero_division=0),
        "precision_macro": make_scorer(precision_score, labels=LABELS, average="macro", zero_division=0),
        "recall_macro": make_scorer(recall_score, labels=LABELS, average="macro", zero_division=0),
    }


def predict_scores(model, x):
    if not np.array_equal(model.classes_, LABELS):
        raise ValueError("Unexpected model class order")
    pred = model.predict(x).astype(int)
    if isinstance(model.named_steps["model"], SVC):
        scores, kind = model.decision_function(x), "svm_ovr_decision_margin"
    else:
        scores, kind = model.predict_proba(x), "class_probability"
        if not np.allclose(scores.sum(axis=1), 1.0) or np.any(scores < 0):
            raise ValueError("Invalid probabilities")
    if scores.shape != (len(x), 6) or not np.isfinite(scores).all():
        raise ValueError("Invalid ranking scores")
    # SVC.predict uses pairwise voting; argmax of OVR margins can differ.
    return pred, scores, kind


def evaluate(y_true, y_pred, scores=None):
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    if y_true.shape != y_pred.shape or not np.isin(y_pred, LABELS).all():
        raise ValueError("Invalid class predictions")
    if scores is not None and (scores.shape != (len(y_true), 6) or not np.isfinite(scores).all()):
        raise ValueError("Invalid ranking scores")
    precision, recall, f1, support = precision_recall_fscore_support(y_true, y_pred, labels=LABELS, zero_division=0)
    metrics = dict(precision_macro=float(precision.mean()), recall_macro=float(recall.mean()),
                   macro_f1=float(f1.mean()), r3=float(recall[3:].mean()), f1_3=float(f1[3:].mean()),
                   accuracy=float(accuracy_score(y_true, y_pred)))
    rows = []
    for c, name in enumerate(CLASSES):
        row = dict(class_name=name, label=c, support=int(support[c]), precision=float(precision[c]),
                   recall=float(recall[c]), f1=float(f1[c]))
        if scores is not None:
            binary = (y_true == c).astype(int)
            if not 0 < binary.sum() < len(binary):
                raise ValueError(f"AUROC/AP requires positives and negatives: {name}")
            row.update(auroc_ovr=float(roc_auc_score(binary, scores[:, c])),
                       auprc_ap_ovr=float(average_precision_score(binary, scores[:, c])))
        rows.append(row)
    if scores is not None:
        metrics.update(auroc_macro_ovr=float(np.mean([r["auroc_ovr"] for r in rows])),
                       auprc_macro_ap_ovr=float(np.mean([r["auprc_ap_ovr"] for r in rows])))
    return metrics, rows


def check_environment():
    found = {name: importlib.metadata.version(name) for name in PINS}
    if found != PINS:
        raise ValueError(f"Use bme4400-raw or requirements_shaoxing_features.txt. Found: {found}")
    return found


def read_splits(split_dir):
    for name, expected in SPLIT_HASHES.items():
        if sha(split_dir / name) != expected:
            raise ValueError(f"Frozen split checksum mismatch: {name}")
    dev = pd.read_csv(split_dir / "shaoxing_dev_folds.csv").sort_values("record").reset_index(drop=True)
    test = pd.read_csv(split_dir / "shaoxing_test_ids.csv").sort_values("record").reset_index(drop=True)
    units = pd.read_csv(split_dir / "shaoxing_units.csv").sort_values("record").reset_index(drop=True)
    if len(dev) != 7909 or len(test) != 1978 or len(units) != 9887:
        raise ValueError("Frozen split sizes differ")
    if not all(t.record.is_unique for t in (dev, test, units)):
        raise ValueError("Duplicate record IDs")
    if set(dev.record) & set(test.record) or set(dev.record) | set(test.record) != set(units.record):
        raise ValueError("Development/test overlap or incomplete cohort")
    for table in (dev, test):
        if not (table.label == table.code.map(dict(enumerate(CLASSES)))).all():
            raise ValueError("Frozen class coding differs")
        if not table[["record", "label", "code"]].equals(
                units.set_index("record").loc[table.record, ["label", "code"]].reset_index()):
            raise ValueError("Split and cohort labels differ")
    if set(dev.fold) != set(range(5)):
        raise ValueError("Expected five existing folds labelled 0-4")
    for fold in range(5):
        if set(dev.loc[dev.fold == fold, "code"]) != set(LABELS):
            raise ValueError("A fold is missing a class")
    return dev, test


def load_table(features_dir, split, seconds, reference, names, manifest):
    path = features_dir / "tables" / f"features_{split}_T{seconds}.csv"
    if sha(path) != manifest["files"][f"T{seconds}"]["sha256"]:
        raise ValueError(f"Feature manifest checksum mismatch: {path.name}")
    frame = pd.read_csv(path).sort_values("record").reset_index(drop=True)
    key = ["record", "label", "code"] + (["fold"] if split == "dev" else [])
    if len(frame) != len(reference) or not frame.record.is_unique or not frame[key].equals(reference[key]):
        raise ValueError(f"Feature identities, labels or folds differ: {path.name}")
    if list(frame.columns) != key + ["meta_n_rpeaks"] + names:
        raise ValueError(f"Feature schema/order differs: {path.name}")
    x = frame[names].to_numpy(dtype=float)
    if np.isinf(x).any():
        raise ValueError(f"Infinite features: {path.name}")
    return x, {"path": str(path.resolve()), "sha256": sha(path), "rows": len(frame),
               "nan_counts": {name: int(np.isnan(x[:, i]).sum()) for i, name in enumerate(names)}}


def audit_development(args):
    packages = check_environment()
    dev, test = read_splits(args.split_dir)
    names_file = args.features_dir / "feature_list.json"
    definitions = json.loads(names_file.read_text(encoding="utf-8"))
    names = definitions["features"]
    if len(names) != 16 or len(set(names)) != 16 or definitions["fs"] != 500 or definitions["crop"] != "first T s, samples [0, 500*T)":
        raise ValueError("Expected the fixed 16-feature schema and first-T-second crops")
    manifest = json.loads((args.features_dir / "manifest_dev.json").read_text())
    if manifest["split"] != "dev" or manifest["units"] != len(dev):
        raise ValueError("Development manifest split or row count differs")
    arrays, checks = {}, {}
    for t in args.durations:
        arrays[t], checks[str(t)] = load_table(args.features_dir, "dev", t, dev, names, manifest)
    audit = {"packages": packages, "development_tables": checks, "split_hashes": SPLIT_HASHES,
             "feature_names": names, "feature_list_sha256": sha(names_file), "development_rows": len(dev),
             "held_out_rows": len(test), "test_feature_tables_read": False, "class_order": CLASSES,
             "development_test_overlap": 0}
    qc = args.features_dir / "qc_dev.json"
    if qc.exists():
        audit["extraction_heart_rate_qc"] = json.loads(qc.read_text())["hr_check"]
    return dev, arrays, names, audit


def save_predictions(folder, frame, pred, scores, kind):
    result = frame.copy()
    result["pred_code"], result["pred_class"] = pred, [CLASSES[c] for c in pred]
    result["score_type"] = kind
    for c, name in enumerate(CLASSES):
        result[f"score_{name}"] = scores[:, c]
    result.to_csv(folder / "predictions.csv", index=False)
    pd.DataFrame(confusion_matrix(frame.code.to_numpy(), pred, labels=LABELS), index=CLASSES,
                 columns=CLASSES).to_csv(folder / "confusion_matrix.csv", index_label="true_class")


def selected_oof(pipeline, x, dev, folder):
    folder.mkdir(parents=True)
    y = dev.code.to_numpy(dtype=int)
    predictions, scores = np.full(len(y), -1), np.full((len(y), 6), np.nan)
    seen = np.zeros(len(y), dtype=int)
    fold_rows, class_rows = [], []
    for fold, (train, valid) in enumerate(PredefinedSplit(dev.fold.to_numpy()).split()):
        if np.intersect1d(train, valid).size:
            raise ValueError("CV training/validation overlap")
        fitted = clone(pipeline).fit(x[train], y[train])
        pred, rank, kind = predict_scores(fitted, x[valid])
        metrics, rows = evaluate(y[valid], pred, rank)
        fold_rows.append({"fold": fold, **metrics})
        class_rows.extend({"fold": fold, **r} for r in rows)
        predictions[valid], scores[valid] = pred, rank
        seen[valid] += 1
    if not (seen == 1).all() or (predictions < 0).any():
        raise ValueError("Incomplete OOF predictions")
    pooled, rows = evaluate(y, predictions)
    for metric in ["auroc_macro_ovr", "auprc_macro_ap_ovr"]:
        values = [r[metric] for r in fold_rows]
        pooled[metric + "_fold_mean"] = float(np.mean(values))
        pooled[metric + "_fold_std"] = float(np.std(values, ddof=1))
    for row in rows:
        for metric in ["auroc_ovr", "auprc_ap_ovr"]:
            values = [r[metric] for r in class_rows if r["label"] == row["label"]]
            row[metric + "_fold_mean"] = float(np.mean(values))
            row[metric + "_fold_std"] = float(np.std(values, ddof=1))
    save_predictions(folder, dev[["record", "label", "code", "fold"]], predictions, scores, kind)
    pd.DataFrame(fold_rows).to_csv(folder / "fold_metrics.csv", index=False)
    pd.DataFrame(class_rows).to_csv(folder / "fold_per_class_metrics.csv", index=False)
    pd.DataFrame(rows).to_csv(folder / "pooled_per_class_metrics.csv", index=False)
    write_json(folder / "metrics.json", {"pooled_classification_and_fold_ranking": pooled})
    return pooled, rows


def grid_search(model, x, dev, seed, jobs, folder, param_grid=None, verbose=1):
    folder.mkdir(parents=True, exist_ok=True)
    pipeline = build_pipeline(model, seed)
    search = GridSearchCV(pipeline, grids(model) if param_grid is None else param_grid,
                          scoring=scoring(dev.code.to_numpy(dtype=int)), cv=PredefinedSplit(dev.fold.to_numpy()),
                          refit=False, n_jobs=jobs, pre_dispatch=jobs, error_score="raise",
                          return_train_score=False, verbose=verbose)
    log(f"Grid search {model}: {len(list(ParameterGrid(search.param_grid)))} settings x 5 frozen folds")
    search.fit(x, dev.code.to_numpy(dtype=int))
    pd.DataFrame(search.cv_results_).to_csv(folder / "grid_search_results.csv", index=False)
    values = search.cv_results_["mean_test_selection_r3"]
    if not np.isfinite(values).all():
        raise ValueError("Invalid grid search scores")
    winner = int(np.argmax(values))  # First candidate wins an exact tie.
    params = search.cv_results_["params"][winner]
    return pipeline.set_params(**params), params, float(values[winner])


def freeze_models(output, entries):
    if not entries:
        raise ValueError("Cannot freeze an empty collection")
    for item in entries.values():
        if sha(output / item["path"]) != item["sha256"]:
            raise ValueError("Model changed before freezing")
    write_json(output / "model_manifest.json", entries)
    write_json(output / "FROZEN_READY.json", {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "model_count": len(entries),
        "model_manifest_sha256": sha(output / "model_manifest.json"),
        "run_config_sha256": sha(output / "run_config.json"), "script_sha256": sha(__file__),
        "test_feature_tables_read": False})


def verify_frozen(output):
    frozen = json.loads((output / "FROZEN_READY.json").read_text())
    if frozen["script_sha256"] != sha(__file__):
        raise ValueError("Script changed after freezing")
    for file, field in [("model_manifest.json", "model_manifest_sha256"), ("run_config.json", "run_config_sha256")]:
        if sha(output / file) != frozen[field]:
            raise ValueError(f"Frozen {file} changed")
    entries = json.loads((output / "model_manifest.json").read_text())
    if len(entries) != frozen["model_count"]:
        raise ValueError("Frozen model count differs")
    for item in entries.values():
        path = (output / item["path"]).resolve()
        if not path.is_relative_to(output.resolve()) or sha(path) != item["sha256"]:
            raise ValueError("Frozen model changed or escapes run directory")
    return entries


def train_development(args):
    dev, tables, names, audit = audit_development(args)
    log("Development audit passed; test feature tables remain unopened")
    if args.check_data_only:
        print(json.dumps(jsonable(audit), indent=2))
        return
    if args.output_dir.exists():
        raise FileExistsError(f"Output already exists; choose a new --output-dir: {args.output_dir}")
    args.output_dir.mkdir(parents=True)
    start = time.monotonic()
    write_json(args.output_dir / "input_audit.json", audit)
    write_json(args.output_dir / "run_config.json", {
        "arguments": vars(args), "python": sys.version, "platform": platform.platform(), "packages": audit["packages"],
        "script_sha256": sha(__file__), "grids": {m: grids(m) for m in args.models}, "input_audit": audit,
        "selection_metric": "pooled_oof_r3", "tie_break": "first candidate in declared grid order",
        "request_scope": "User-requested five-model suite supersedes the previous model/control gate",
        "cv_ranking_metrics": "Fold mean/std; ranking scores from different fits are not pooled",
        "test_policy": "Load test tables after ALL models are frozen; one evaluation per run",
        "auprc_definition": "Macro average of per-class one-vs-rest average precision (AP)",
        "class_balance": "LR class_weight tuned; RF/GB/SVM balanced; KNN uniform/distance neighbor voting"})
    (args.output_dir / "training_script_snapshot.py").write_bytes(Path(__file__).read_bytes())
    frozen_inputs = args.output_dir / "frozen_inputs"
    frozen_inputs.mkdir()
    for name in SPLIT_HASHES:
        (frozen_inputs / name).write_bytes((args.split_dir / name).read_bytes())
    for name in ["feature_list.json", "manifest_dev.json"]:
        (frozen_inputs / name).write_bytes((args.features_dir / name).read_bytes())
    summaries, classes, selections, models = [], [], {}, {}
    y = dev.code.to_numpy(dtype=int)
    for t in args.durations:
        for model in args.models:
            key = f"{model}_{t}s"
            folder = args.output_dir / "cv" / f"{t}s" / model
            # Parallelism across CV jobs, with one native thread per fit.
            with joblib.parallel_config(backend="loky", inner_max_num_threads=1), threadpool_limits(limits=1):
                pipeline, best, score = grid_search(model, tables[t], dev, args.seed, args.jobs, folder)
                # Selected OOF/final fits must converge; iterations are never
                # silently increased in response to model results.
                with warnings.catch_warnings():
                    warnings.simplefilter("error", ConvergenceWarning)
                    metrics, per_class = selected_oof(pipeline, tables[t], dev, folder / "selected_oof")
                    if not np.isclose(metrics["r3"], score, atol=1e-10, rtol=0):
                        raise ValueError("Selected OOF R3 differs from grid selection score")
                    log(f"Refitting {key} on ALL {len(y)} development rows")
                    pipeline.fit(tables[t], y)
                    path = args.output_dir / "models" / f"{key}.joblib"
                    path.parent.mkdir(exist_ok=True)
                    joblib.dump(pipeline, path, compress=3)
                    before = predict_scores(pipeline, tables[t][:24])
                    after = predict_scores(joblib.load(path), tables[t][:24])
                    if not np.array_equal(before[0], after[0]) or not np.array_equal(before[1], after[1]):
                        raise ValueError("Serialization changed predictions")
            selections[key] = {"parameters": best, "pooled_oof_r3": score}
            models[key] = {"path": path.relative_to(args.output_dir).as_posix(), "sha256": sha(path),
                           "model": model, "seconds": t, "best_parameters": best, "features": names,
                           "classes": CLASSES, "development_rows": len(y)}
            summaries.append({"model": model, "seconds": t, **metrics})
            classes.extend({"model": model, "seconds": t, **row} for row in per_class)
            write_json(args.output_dir / "selected_configs.json", selections)
            pd.DataFrame(summaries).to_csv(args.output_dir / "cv_summary.csv", index=False)
            pd.DataFrame(classes).to_csv(args.output_dir / "cv_per_class_metrics.csv", index=False)
    freeze_models(args.output_dir, models)
    write_json(args.output_dir / "TRAINING_COMPLETE.json", {"models": len(models), "development_rows": len(y),
               "elapsed_seconds": time.monotonic() - start, "test_feature_tables_read": False})
    log(f"Frozen {len(models)} pipelines; development training complete")


def evaluate_frozen(args):
    output = args.output_dir
    entries = verify_frozen(output)  # Verify ALL models before reading test features.
    config = json.loads((output / "run_config.json").read_text())
    if check_environment() != config["packages"]:
        raise ValueError("Evaluation packages differ from frozen training environment")
    features_dir, split_dir = (Path(config["arguments"][k]) for k in ["features_dir", "split_dir"])
    _, test = read_splits(split_dir)
    names = config["input_audit"]["feature_names"]
    if sha(features_dir / "feature_list.json") != config["input_audit"]["feature_list_sha256"]:
        raise ValueError("Feature definitions changed after training")
    manifest_path = features_dir / "manifest_test.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest["split"] != "test" or manifest["units"] != len(test):
        raise ValueError("Test manifest split or size differs")
    durations = sorted({item["seconds"] for item in entries.values()})
    for t in durations:
        if not (features_dir / "tables" / f"features_test_T{t}.csv").is_file():
            raise FileNotFoundError(f"Missing test table at {t}s")
    with (output / "TEST_EVALUATION_STARTED.json").open("x", encoding="utf-8") as stream:
        json.dump({"timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "model_manifest_sha256": sha(output / "model_manifest.json"),
                   "test_manifest_sha256": sha(manifest_path)}, stream, indent=2)
    arrays, audit = {}, {}
    for t in durations:
        arrays[t], audit[str(t)] = load_table(features_dir, "test", t, test, names, manifest)
    write_json(output / "test_input_audit.json", audit)
    summaries, classes = [], []
    y = test.code.to_numpy(dtype=int)
    for key, item in entries.items():
        log(f"Evaluating frozen model: {key}")
        with threadpool_limits(limits=1):
            fitted = joblib.load(output / item["path"])
            pred, scores, kind = predict_scores(fitted, arrays[item["seconds"]])
            metrics, per_class = evaluate(y, pred, scores)
        folder = output / "test" / key
        folder.mkdir(parents=True)
        save_predictions(folder, test[["record", "label", "code"]], pred, scores, kind)
        write_json(folder / "metrics.json", {"summary": metrics, "per_class": per_class, "score_type": kind})
        summaries.append({"model": item["model"], "seconds": item["seconds"], **metrics})
        classes.extend({"model": item["model"], "seconds": item["seconds"], **row} for row in per_class)
        pd.DataFrame(summaries).to_csv(output / "test_summary.csv", index=False)
        pd.DataFrame(classes).to_csv(output / "test_per_class_metrics.csv", index=False)
    report = ["Shaoxing feature models: frozen development selection and held-out test", "",
              "Selection: pooled OOF R3 (SI/AFIB/AFL mean recall). Selected CV values are development estimates.",
              "AUROC: macro OvR. AUPRC: macro OvR average precision. SVM ranking scores are decision margins.",
              "Previous heart-rate QC/control failures remain documented in their original artifacts.", "",
              "Held-out test summary:", pd.DataFrame(summaries).to_string(index=False), "",
              "Per-class test metrics:", pd.DataFrame(classes).to_string(index=False)]
    (output / "evaluation_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    write_json(output / "RUN_COMPLETE.json", {"test_records": len(y), "models": len(entries),
               "model_manifest_sha256": sha(output / "model_manifest.json"), "test_evaluated": True})
    log(f"Finished. Results: {output}")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--features-dir", type=Path, default=BASE / "features")
    parser.add_argument("--split-dir", type=Path, default=BASE / "physionet data" / "split")
    parser.add_argument("--output-dir", type=Path, default=BASE / "results_shaoxing_feature_models")
    parser.add_argument("--models", nargs="+", choices=MODELS, default=MODELS)
    parser.add_argument("--durations", nargs="+", type=int, choices=WINDOWS, default=WINDOWS)
    parser.add_argument("--stage", choices=["all", "train", "evaluate"], default="all")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--seed", type=int, default=4400)
    parser.add_argument("--check-data-only", action="store_true")
    args = parser.parse_args()
    if args.jobs < 1 or args.seed != 4400:
        parser.error("Use positive --jobs and the fixed seed 4400")
    if len(set(args.models)) != len(args.models) or len(set(args.durations)) != len(args.durations):
        parser.error("Do not repeat models or durations")
    if args.check_data_only and args.stage == "evaluate":
        parser.error("--check-data-only audits development inputs; use --stage train or all")
    args.features_dir, args.split_dir, args.output_dir = (p.resolve() for p in
                                                       [args.features_dir, args.split_dir, args.output_dir])
    return args


def main():
    args = parse_args()
    if args.stage != "evaluate":
        train_development(args)
    if not args.check_data_only and args.stage != "train":
        evaluate_frozen(args)


if __name__ == "__main__":
    main()
