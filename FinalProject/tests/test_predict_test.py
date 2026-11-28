"""Tests for src/predict_test.py on synthetic predictions (no test-set data is read)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import predict_test as PT  # noqa: E402
import train_features as TF  # noqa: E402


def synthetic(seed=0, n=600):
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 6, n)
    preds = {}
    for m in PT.ALL_MODELS:
        for T in PT.WINDOWS:
            acc = 0.4 + 0.05 * T                      # accuracy grows with T
            keep = rng.random(n) < acc
            preds[(m, T)] = np.where(keep, y, rng.integers(0, 6, n))
    return y, preds


def test_quantities_match_metrics():
    y, preds = synthetic()
    q = PT.quantities(y, preds)
    for (m, T), p in list(preds.items())[:6]:
        ref = TF.metrics(y, p)
        assert q[("R3", m, str(T))] == pytest.approx(ref["R3"])
        assert q[("F1_3", m, str(T))] == pytest.approx(ref["F1_3"])
        assert q[("macro_f1", m, str(T))] == pytest.approx(ref["macro_f1"])
    assert q[("L", "M_feat", "2")] == pytest.approx(q[("R3", "M_feat", "10")] - q[("R3", "M_feat", "2")])
    g2 = q[("R3", "M_raw", "2")] - q[("R3", "M_feat", "2")]
    g10 = q[("R3", "M_raw", "10")] - q[("R3", "M_feat", "10")]
    assert q[("dG", "M_raw-M_feat", "2-10")] == pytest.approx(g2 - g10)


def test_bootstrap_decide_and_report(monkeypatch):
    monkeypatch.setattr(PT, "N_BOOT", 30)
    y, preds = synthetic()
    bs = PT.bootstrap(y, preds)
    assert (bs["lo95"] <= bs["estimate"] + 1e-12).all() and (bs["estimate"] <= bs["hi95"] + 1e-12).all()
    # class-stratified: L(10) is 0 in every resample
    l10 = bs[(bs.quantity == "L") & (bs["T"] == "10")]
    assert (l10[["estimate", "lo95", "hi95"]].abs().to_numpy() < 1e-12).all()
    d = PT.decide(bs)
    assert d["part1_window_loss"]["verdict"] in {"supported", "refuted", "weakened"}
    test_m = pd.DataFrame([{"model": m, "T": T, "metric": k, "value": v}
                           for (m, T), p in preds.items() for k, v in TF.metrics(y, p).items()])
    dev = test_m.pivot_table(index=["model", "T"], columns="metric", values="value").reset_index()
    cmp = PT.comparison(bs, dev, test_m)
    assert len(cmp) == len(PT.ALL_MODELS) * len(PT.WINDOWS)
    md = PT.markdown(cmp, d)
    assert "M_feat" in md and "Decision rule" in md


def test_bootstrap_is_deterministic(monkeypatch):
    monkeypatch.setattr(PT, "N_BOOT", 10)
    y, preds = synthetic()
    assert PT.bootstrap(y, preds).equals(PT.bootstrap(y, preds))


def test_dev_cv_metrics_reads_all_models():
    dev = PT.dev_cv_metrics()
    assert set(dev.model) == set(PT.ALL_MODELS) and len(dev) == len(PT.ALL_MODELS) * len(PT.WINDOWS)
    # CNN dev R3 equals the score the raw run selected on
    import json
    sel = json.loads((PT.RAW / "selected_configs.json").read_text())
    r = dev[(dev.model == "M_raw") & (dev["T"] == 10)].iloc[0]
    assert r["R3"] == pytest.approx(sel["cnn_10s"]["development_selection_score"])
