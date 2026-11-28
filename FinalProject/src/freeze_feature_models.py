"""Steps B1–B2 for the feature-table models (PRD §5 B1, B2; amendments 8, 11). Development set only.

    python src/freeze_feature_models.py

For every model in src/train_features.py (M_HR, M_feat, LR, MLP, RF, SVM) and every T, refit the
configuration selected in Stage A (results/cv/selected_configs.json) on all 7,909 development units,
with the same estimator, seed and class balancing as in CV. Writes:
    results/models/shaoxing_dev/<model>_T<T>.joblib
    results/models/manifest_dev.json     file names, SHA-256, model, T, config, inputs, versions, commit
Commit the manifest before any test-set prediction (B3); src/predict_test.py checks every file
against it. No test-set file is read.
"""
from __future__ import annotations

import json
import platform
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import scipy
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402
import train_features as TF  # noqa: E402

OUT = ecg_io.REPO / "results" / "models"
MODEL_DIR = OUT / "shaoxing_dev"


def fit_final(model: str, cfg: dict, X: np.ndarray, y: np.ndarray):
    if model == "MLP":
        X, y = TF.balance_by_resampling(X, y)
    est = TF.build(model, cfg)
    est.fit(X, y)
    return est


def main() -> int:
    start = time.time()
    tables, _, hashes = TF.load_inputs(TF.F.WINDOWS)
    sel_path = TF.OUT / "selected_configs.json"
    selected = json.loads(sel_path.read_text())
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    entries = {}
    for model, (cols, grid) in TF.MODELS.items():
        for T in TF.F.WINDOWS:
            s = selected[model][f"T{T}"]
            cfg = grid[s["config_index"]]
            assert TF.config_name(cfg) == s["config"], (model, T)
            t = tables[T]
            est = fit_final(model, cfg, t[cols].to_numpy(float), t["code"].to_numpy())
            path = MODEL_DIR / f"{model}_T{T}.joblib"
            joblib.dump(est, path, compress=3)
            entries[f"{model}_T{T}"] = {
                "file": str(path.relative_to(ecg_io.REPO)), "sha256": ecg_io.sha256_file(path),
                "bytes": path.stat().st_size, "model": model, "T": T, "config": s["config"],
                "features": list(cols), "n_train": int(len(t)), "dev_cv_pooled_R3": s["pooled_R3"]}
            print(f"{model:6s} T={T:2d}  {s['config']:50s} {path.stat().st_size / 1e6:6.1f} MB")

    manifest = {
        "step": "PRD §5 B1–B2, Shaoxing development set (7,909 units)",
        "script": "src/freeze_feature_models.py", "seed": TF.SEED,
        "selected_configs_sha256": ecg_io.sha256_file(sel_path),
        "input_sha256": hashes, "git": TF.git_commit(),
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                     "scikit-learn": sklearn.__version__, "joblib": joblib.__version__},
        "platform": platform.platform(), "models": entries}
    (OUT / "manifest_dev.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {len(entries)} models and results/models/manifest_dev.json in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
