"""Tests for src/predict_ningbo.py on synthetic labels; the raw-model path is smoke-tested on Shaoxing
development records only (Ningbo is predicted once, never on a subset)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import ecg_io  # noqa: E402
import predict_ningbo as PN  # noqa: E402
import predict_test as PT  # noqa: E402


def synthetic(seed=0, n=900):
    rng = np.random.default_rng(seed)
    y = rng.choice([0, 1, 2, 3, 5], size=n)                   # no AFIB, as at Ningbo
    preds = {}
    for m in PT.ALL_MODELS:
        for T in PT.WINDOWS:
            keep = rng.random(n) < 0.4 + 0.05 * T
            preds[(m, T)] = np.where(keep, y, rng.integers(0, 6, n))
    return y, preds


def test_merge_counts_afib_prediction_as_correct_for_afl():
    y = np.array([5, 5, 5, 3, 3])
    p = np.array([4, 5, 0, 3, 0])                               # AFL->AFIB counts as correct
    m = PN.site_metrics(y, p)
    assert m["recall_AF/AFL"] == pytest.approx(2 / 3)
    assert m["recall_AFL_strict"] == pytest.approx(1 / 3)
    assert m["R3"] == pytest.approx((0.5 + 2 / 3) / 2)
    assert m["R3_strict"] == pytest.approx((0.5 + 1 / 3) / 2)


def test_bootstrap_and_decide(monkeypatch):
    monkeypatch.setattr(PT, "N_BOOT", 20)
    y, preds = synthetic()
    ys, ps = synthetic(1, 400)
    ys = np.where(ys == 5, np.random.default_rng(2).choice([4, 5], size=len(ys)), ys)   # Shaoxing has AFIB
    bs = PN.bootstrap(y, preds, ys, ps)
    assert (bs.lo95 <= bs.estimate + 1e-12).all() and (bs.estimate <= bs.hi95 + 1e-12).all()
    d = PN.decide(bs)
    assert d["part2_SI_vs_AF_AFL_M_feat"]["verdict"] in {"supported", "refuted", "weakened"}
    sg = bs[(bs.quantity == "site_gap") & (bs.model == "M_feat") & (bs["T"] == "10")].iloc[0]
    q = PN.quantities(y, preds, (ys, ps))
    assert sg.estimate == pytest.approx(q[("R3_merged_shaoxing", "M_feat", "10")] - q[("R3", "M_feat", "10")])


DATA = ecg_io.DEFAULT_DATA_ROOT / "ecg-arrhythmia" / "1.0.0" / "WFDBRecords"


@pytest.mark.skipif(not DATA.exists(), reason="raw data folder not present")
def test_raw_models_run_on_shaoxing_dev_records():
    _, simon = PN.check_manifests()
    folds = pd.read_csv(ecg_io.REPO / "results" / "splits" / "shaoxing_dev_folds.csv")
    units = pd.read_csv(ecg_io.REPO / "results" / "splits" / "shaoxing_units.csv")
    parts = ecg_io.read_parts_manifest()
    u = units[units.record.isin(folds.record) & (units.source == "physionet_part1")].head(4).copy()
    u["folder"] = [parts[r]["folder"] for r in u.record]
    scores = PN.predict_raw(u, simon)
    for (m, T), s in scores.items():
        assert s.shape == (4, 6) and np.isfinite(s[:, :]).any()
