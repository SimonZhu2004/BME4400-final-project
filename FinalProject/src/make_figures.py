"""Report figures (PRD §10). Reads committed result tables only; no model, signal or feature table.

    python src/make_figures.py

Writes results/figures/:
    fig1_r3_vs_T_main.png        R3 vs T, M_feat and M_raw (+ M_HR floor): development CV, Shaoxing test[, Ningbo]
    fig1b_r3_vs_T_all_runs.png   R3 vs T on the Shaoxing test set, every model, one panel per run
    fig2_recall_by_class.png     per-class recall vs T, M_feat and M_raw, Shaoxing test[, Ningbo]
    fig3_confusion.png           confusion matrices (row-normalised recall) at 2 s and 10 s, M_feat and M_raw
    fig4_gap.png                 G(T) = R3(M_raw) - R3(M_feat) with 95% intervals, and ΔG
Ningbo panels are added automatically once results/ningbo/ holds the C5 outputs.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402

RES = ecg_io.REPO / "results"
OUT = RES / "figures"
W = [2, 4, 6, 8, 10]
CLASSES = ["SR", "SB", "ST", "SI", "AFIB", "AFL"]

# Reference categorical palette (dataviz skill, light mode), fixed order by model family. M_HR is the floor: gray.
FAMILY_COLOR = {"GB": "#257de0", "CNN": "#f47230", "LR": "#00b894", "MLP": "#f2a600", "RF": "#ee7fac",
                "SVM": "#008a17", "MiniRocket": "#6a4ce2", "PCA+KNN": "#ec4647", "HR": "#8c8c8c"}
FAMILY = {"M_feat": "GB", "GB": "GB", "M_raw": "CNN", "LR": "LR", "MLP": "MLP", "RF": "RF", "SVM": "SVM",
          "MiniRocket": "MiniRocket", "PCA+KNN": "PCA+KNN", "M_HR": "HR"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": "#bdbdbd", "axes.linewidth": 0.8,
    "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.titlecolor": TEXT, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "legend.frameon": False,
    "figure.dpi": 150, "savefig.dpi": 200, "savefig.bbox": "tight", "figure.facecolor": "white"})


def color(model: str) -> str:
    return FAMILY_COLOR[FAMILY[model]]


def style_axes(ax, ylabel=None, ylim=(0, 1)):
    ax.set_xticks(W)
    ax.set_xticklabels([f"{t} s" for t in W])
    ax.set_xlim(1.5, 10.5)
    if ylim:
        ax.set_ylim(*ylim)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.set_xlabel("Window T (first T seconds)")


def line(ax, x, y, model, lo=None, hi=None, label=None, dashed=False, end_label=True):
    c = color(model)
    if lo is not None:
        ax.fill_between(x, lo, hi, color=c, alpha=0.13, linewidth=0)
    ax.plot(x, y, color=c, linewidth=2, linestyle="--" if dashed else "-", marker="o", markersize=5.5,
            markeredgecolor="white", markeredgewidth=1.2, label=label or model, zorder=3)
    if end_label:
        ax.annotate(label or model, (x[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=TEXT)


def load():
    allr = pd.read_csv(RES / "shaoxing_test" / "all_runs_comparison.csv")
    conf = pd.read_csv(RES / "shaoxing_test" / "confusion_matrices.csv")
    bs = pd.read_csv(RES / "shaoxing_test" / "bootstrap.csv", dtype={"T": str})
    nb = None
    nb_path = RES / "ningbo" / "model_comparison.csv"
    if nb_path.exists():
        nb = {"cmp": pd.read_csv(nb_path),
              "conf": pd.read_csv(RES / "ningbo" / "confusion_matrices.csv"),
              "bs": pd.read_csv(RES / "ningbo" / "bootstrap.csv", dtype={"T": str})}
    return allr, conf, bs, nb


def sel(df, run, model):
    return df[(df.run_label == run) & (df.model == model)].sort_values("T")


def fig1(allr, nb):
    main = [("model_jinze", "M_feat"), ("model_simon (raw signal)", "M_raw"), ("model_jinze", "M_HR")]
    panels = ["Development CV (pooled out-of-fold)", "Shaoxing test set"] + (["Ningbo (external)"] if nb else [])
    fig, axes = plt.subplots(1, len(panels), figsize=(4.6 * len(panels), 4.2), sharey=True)
    for ax, title in zip(axes, panels):
        for run, m in main:
            r = sel(allr, run, m)
            if title.startswith("Development"):
                line(ax, W, r.dev_R3.to_numpy(), m, end_label=False)
            elif title.startswith("Shaoxing"):
                line(ax, W, r.test_R3.to_numpy(), m, r.test_R3_lo95.to_numpy(), r.test_R3_hi95.to_numpy(), end_label=False)
            else:
                n = nb["cmp"][nb["cmp"].model == m].sort_values("T")
                line(ax, W, n.R3.to_numpy(), m, n.R3_lo95.to_numpy(), n.R3_hi95.to_numpy(), end_label=False)
        ax.set_title(title + ("\nR3 over SI and AF/AFL (AFIB, AFL combined)" if title.startswith("Ningbo") else ""), loc="left")
        if ax is axes[0]:
            ax.legend(loc="lower right", fontsize=9)
        style_axes(ax, "R3 (mean recall of SI, AFIB, AFL)" if ax is axes[0] else None)
    fig.suptitle("R3 by window length: main feature model (M_feat) vs main raw-signal model (M_raw)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.text(0.01, -0.02, "Bands: 95% paired, class-stratified bootstrap over test units (2,000 resamples). "
             "M_HR = heart-rate-only floor. Development CV decides nothing (PRD §9).", fontsize=8.5, color=TEXT2)
    fig.tight_layout()
    fig.savefig(OUT / "fig1_r3_vs_T_main.png")
    plt.close(fig)


def fig1b(allr):
    runs = [("model_jinze", ["M_feat", "LR", "MLP", "RF", "SVM", "M_HR"]),
            ("model_simon (raw signal)", ["M_raw", "MiniRocket"]),
            ("model_simon (features)", ["GB", "LR", "RF", "SVM", "PCA+KNN"])]
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.4), sharey=True)
    for ax, (run, models) in zip(axes, runs):
        for m in models:
            r = sel(allr, run, m)
            line(ax, W, r.test_R3.to_numpy(), m, end_label=False)
        ax.set_title(run, loc="left")
        style_axes(ax, "Shaoxing test R3" if ax is axes[0] else None)
        ax.legend(loc="lower right", fontsize=8.5, ncol=2)
    fig.suptitle("Shaoxing test R3 for every model, by run (three separate runs on the same 1,978 test units)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.text(0.01, -0.02, "Colour = model family, the same across runs (M_feat and GB are both gradient boosting). "
             "Intervals for every point: results/shaoxing_test/all_runs_comparison.md.", fontsize=8.5, color=TEXT2)
    fig.tight_layout()
    fig.savefig(OUT / "fig1b_r3_vs_T_all_runs.png")
    plt.close(fig)


def fig2(allr, nb):
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.2), sharex=True, sharey=True)
    for ax, c in zip(axes.flat, CLASSES):
        for run, m in [("model_jinze", "M_feat"), ("model_simon (raw signal)", "M_raw")]:
            r = sel(allr, run, m)
            line(ax, W, r[f"test_recall_{c}"].to_numpy(), m, label=f"{m}, Shaoxing", end_label=False)
            if nb is not None:
                n = nb["cmp"][nb["cmp"].model == m].sort_values("T")
                col = {"AFL": "recall_AF/AFL", "AFIB": None}.get(c, f"recall_{c}")
                if col is not None:
                    line(ax, W, n[col].to_numpy(), m, label=f"{m}, Ningbo", dashed=True, end_label=False)
        title = c + ("  (in R3)" if c in ("SI", "AFIB", "AFL") else "")
        if nb is not None and c == "AFL":
            title += "\nNingbo dashed: AF/AFL combined"
        if nb is not None and c == "AFIB":
            title += "\nNingbo: 0 units"
        ax.set_title(title, loc="left")
        style_axes(ax, "Recall" if c in ("SR", "SI") else None)
        if c not in ("SI", "AFIB", "AFL"):
            ax.set_xlabel("")
    axes.flat[0].legend(loc="lower right", fontsize=8.5, handlelength=3.5, numpoints=1)
    fig.suptitle("Per-class recall by window length, main models" + (" (solid: Shaoxing test, dashed: Ningbo)" if nb else ", Shaoxing test set"),
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.tight_layout()
    fig.savefig(OUT / "fig2_recall_by_class.png")
    plt.close(fig)


def fig3(conf, nb):
    sites = [("Shaoxing test", conf)] + ([("Ningbo", nb["conf"])] if nb else [])
    cols = [(site, m, T) for site, _ in sites for m in ("M_feat", "M_raw") for T in (2, 10)]
    fig, axes = plt.subplots(len(sites), 4, figsize=(15, 4.0 * len(sites)), squeeze=False)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blue", ["#ffffff", "#cfe3fa", "#257de0", "#0b3d7a"])
    for row, (site, cdf) in enumerate(sites):
        for col, (m, T) in enumerate([(m, T) for m in ("M_feat", "M_raw") for T in (2, 10)]):
            ax = axes[row, col]
            g = cdf[(cdf.model == m) & (cdf["T"] == T)]
            mat = g.pivot(index="true", columns="pred", values="n").loc[CLASSES, CLASSES].to_numpy()
            with np.errstate(invalid="ignore", divide="ignore"):
                rec = mat / mat.sum(axis=1, keepdims=True)
            ax.imshow(np.nan_to_num(rec), cmap=cmap, vmin=0, vmax=1)
            for i in range(6):
                for j in range(6):
                    if mat[i].sum() == 0:
                        continue
                    v = rec[i, j]
                    ax.text(j, i, f"{v:.2f}\n({mat[i, j]})", ha="center", va="center", fontsize=6.8,
                            color="white" if v > 0.55 else TEXT)
            ax.set_xticks(range(6), CLASSES, fontsize=8)
            ax.set_yticks(range(6), CLASSES, fontsize=8)
            ax.grid(False)
            ax.set_title(f"{site}: {m}, {T} s", loc="left", fontsize=10)
            ax.set_xlabel("Predicted")
            if col == 0:
                ax.set_ylabel("True")
    fig.suptitle("Confusion matrices at 2 s and 10 s (cell = share of the true class, count in brackets)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_confusion.png")
    plt.close(fig)


def fig4(bs, nb):
    sites = [("Shaoxing test", bs)] + ([("Ningbo", nb["bs"])] if nb else [])
    fig, axes = plt.subplots(1, len(sites), figsize=(5.6 * len(sites), 4.2), sharey=True, squeeze=False)
    for ax, (site, b) in zip(axes[0], sites):
        g = b[(b.quantity == "G") & (b.model == "M_raw-M_feat")].copy()
        g["Tn"] = g["T"].astype(int)
        g = g.sort_values("Tn")
        ax.axhline(0, color="#9e9e9e", linewidth=1, zorder=1)
        ax.errorbar(g.Tn, g.estimate, yerr=[g.estimate - g.lo95, g.hi95 - g.estimate], fmt="o", color=TEXT,
                    ecolor=TEXT2, elinewidth=1.5, capsize=4, markersize=6, zorder=3)
        d = b[(b.quantity == "dG") & (b.model == "M_raw-M_feat")].iloc[0]
        ax.set_title(f"{site}\nΔG = G(2 s) − G(10 s) = {d.estimate:.3f}  (95%: {d.lo95:.3f} to {d.hi95:.3f})",
                     loc="left")
        style_axes(ax, "G(T) = R3(M_raw) − R3(M_feat)" if site.startswith("Shaoxing") else None, ylim=None)
    fig.suptitle("Raw − feature gap by window length", x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.text(0.01, -0.02, "Above 0: the raw-signal CNN has higher R3. Bars: 95% paired bootstrap intervals. "
             "M_raw carries the deviations of PRD amendment 7 (single seed).", fontsize=8.5, color=TEXT2)
    fig.tight_layout()
    fig.savefig(OUT / "fig4_gap.png")
    plt.close(fig)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    allr, conf, bs, nb = load()
    fig1(allr, nb)
    fig1b(allr)
    fig2(allr, nb)
    fig3(conf, nb)
    fig4(bs, nb)
    print("wrote", sorted(p.name for p in OUT.glob("*.png")), "| Ningbo panels:", nb is not None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
