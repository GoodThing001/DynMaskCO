"""Plot paired factorial effects and case-bootstrap intervals."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent / "data/supplementary/factorial_confirm01"
OUT = Path(__file__).resolve().parent.parent / "overleaf/figures"


def read_csv(name):
    with (HERE / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def interval(ax, row, y, color, marker="o", label=None):
    value, lo, hi = (float(row[k]) for k in ("U", "lo", "hi"))
    ax.errorbar(value, y, xerr=[[value - lo], [hi - value]], fmt=marker,
                markersize=4.5, capsize=2.5, linewidth=1.2, color=color, label=label)


def main():
    summary = {r["contrast"]: r for r in read_csv("summary.csv")}
    sources = {(r["contrast"], r["source"]): r for r in read_csv("source_contrasts.csv")}
    plt.rcParams.update({"font.family": "serif", "font.serif": ["DejaVu Serif"],
                         "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 10,
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none"})
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.7), gridspec_kw={"width_ratios": [1.25, 1]})
    for ax in axes:
        ax.axvline(0, color="0.55", linewidth=.7, linestyle="--", zorder=0)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("Paired net-benefit difference (U)")
        ax.grid(axis="x", color="0.92", linewidth=.5)
    names = ("Equal-source mean", "VRPPDL", "XTW", "RWVRP")
    for i, source in enumerate(names):
        for contrast, shift, color, marker, label in (
                ("C_split_learned", -.12, "#2166ac", "o", "Split with learning (C)"),
                ("D_split_distance", .12, "#b35806", "s", "Split with distance (D)")):
            row = summary[contrast] if i == 0 else sources[contrast, source]
            interval(axes[0], row, i + shift, color, marker, label if i == 0 else None)
    axes[0].set_yticks(range(4), names)
    axes[0].set_ylim(3.5, -.55)
    axes[0].set_title("(a) Split combination", loc="left", pad=12)
    axes[0].legend(loc="lower center", bbox_to_anchor=(.5, -0.40), frameon=False, fontsize=8)
    for y, contrast in enumerate(("A_learning_without_split", "B_learning_with_split", "interaction")):
        interval(axes[1], summary[contrast], y, "#333333")
    axes[1].set_yticks(range(3), ("Learning, no Split (A)", "Learning, with Split (B)", "Interaction (B − A)"))
    axes[1].set_ylim(2.5, -.55)
    axes[1].set_title("(b) Learning and interaction", loc="left", pad=12)
    fig.subplots_adjust(left=.16, right=.98, top=.88, bottom=.29, wspace=.85)
    for extension in ("pdf", "svg", "png"):
        fig.savefig(OUT / f"factorial_effects.{extension}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    (OUT / "FACTORIAL_CAPTION.md").write_text(
        "Paired effects of the frozen Split combination and learned guidance on 26 external cases. "
        "Panel (a) shows Split effects with learned guidance (C) and distance guidance (D), by source "
        "and with equal source weighting. Panel (b) shows the equal-source learning increments and "
        "their interaction. Points are case-averaged effects over three paired search seeds; bars are "
        "descriptive 95% intervals from 10,000 case-bootstrap draws stratified by source. All four "
        "arms use a shared initializer, 60 s, the same physical core within each case, and rotating "
        "arm order. Positive values indicate increased net benefit. The Split combination includes "
        "route grouping, order proposals and economic dynamic-programming partitioning.\n", encoding="utf8")


if __name__ == "__main__":
    main()
