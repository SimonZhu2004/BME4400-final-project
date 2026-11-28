"""Tests for src/train_features.py: metric definitions (PRD §7) and MLP class balancing (amendment 7)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import train_features as TF  # noqa: E402


def test_r3_is_mean_recall_of_si_afib_afl():
    y = np.array([3, 3, 4, 4, 5, 5, 0, 1])
    p = np.array([3, 0, 4, 4, 0, 0, 0, 1])         # SI 1/2, AFIB 2/2, AFL 0/2
    m = TF.metrics(y, p)
    assert m["R3"] == pytest.approx((0.5 + 1.0 + 0.0) / 3)


def test_f1_zero_when_class_never_predicted():
    y = np.array([5, 5, 0, 0])
    p = np.array([0, 0, 0, 0])
    m = TF.metrics(y, p)
    assert m["precision_AFL"] == 0.0 and m["f1_AFL"] == 0.0
    assert m["macro_f1"] == pytest.approx(np.mean([m[f"f1_{c}"] for c in ["SR", "AFL"]]) * 2 / 6)


def test_perfect_prediction():
    y = np.arange(6).repeat(3)
    m = TF.metrics(y, y)
    assert m["R3"] == m["F1_3"] == m["macro_recall"] == m["macro_f1"] == m["accuracy"] == 1.0


def test_balance_by_resampling_equalises_classes_and_is_deterministic():
    rng = np.random.default_rng(0)
    y = np.array([0] * 50 + [3] * 7 + [5] * 20)
    X = rng.normal(size=(len(y), 4))
    Xb, yb = TF.balance_by_resampling(X, y)
    assert np.bincount(yb)[[0, 3, 5]].tolist() == [50, 50, 50]
    Xb2, yb2 = TF.balance_by_resampling(X, y)
    assert np.array_equal(Xb, Xb2) and np.array_equal(yb, yb2)
    # Every resampled row is a row of its own class.
    for c in (0, 3, 5):
        rows = {tuple(r) for r in X[y == c]}
        assert all(tuple(r) in rows for r in Xb[yb == c])


def test_grids_match_prd():
    assert [len(g) for _, g in TF.MODELS.values()] == [1, 8, 4, 4, 4, 4]
    assert TF.MODELS["M_HR"][0] == ["hr"] and len(TF.MODELS["M_feat"][0]) == 16
