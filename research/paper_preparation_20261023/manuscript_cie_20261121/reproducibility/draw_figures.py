"""Draw the manuscript figures from the archived paired experiment."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.ticker import FuncFormatter, NullLocator
import numpy as np


HERE = Path(__file__).resolve().parent
OUT = HERE / "reproduced"
SOURCES = ("VRPPDL-p100", "XTW-p100", "RWVRP-p100")
SHORT = ("VRPPDL", "XTW", "RWVRP")
INK, MUTED, RULE = "#182d3a", "#4c6270", "#dbe2e4"
BLUE, ORANGE = "#156284", "#a04a18"
COLORS = (BLUE, ORANGE)

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "axes.edgecolor": RULE, "axes.linewidth": .65, "xtick.major.size": 3,
    "xtick.major.width": .65, "ytick.major.size": 0, "pdf.fonttype": 42,
    "svg.fonttype": "none", "savefig.facecolor": "white", "figure.facecolor": "white",
    "axes.unicode_minus": True,
})


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def signed(x):
    return f"{x:+.2f}".replace("-", "−")


def plot_axes(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="both", labelsize=8)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color=RULE, linewidth=.5)


def heading(ax, text):
    ax.set_title(text, loc="left", fontsize=10, fontweight="bold", pad=12)


def save(fig, name):
    fig.savefig(OUT / (name + ".pdf"), metadata={"Title": name.replace("_", " ")})
    plt.close(fig)


def mechanism():
    fig = plt.figure(figsize=(7.0, 2.73))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    bounds = [(.025, .281), (.345, .645), (.716, .974)]
    headers = ["Mask a route block", "Propose a visit order", "Split for net benefit"]
    for ix, ((left, right), lab) in enumerate(zip(bounds, headers)):
        ax.plot([left, right], [.950, .950], color=[BLUE, BLUE, ORANGE][ix], lw=1.8)
        ax.text(left, .865, lab, fontsize=10.1, fontweight="bold")
    for start, end in ((.284, .328), (.654, .696)):
        ax.add_patch(FancyArrowPatch((start, .545), (end, .545), arrowstyle="-|>",
                                     mutation_scale=10, color=MUTED, lw=.9))

    def chain(xs, y, letters):
        ax.plot([xs[0], xs[-1]], [y, y], color=MUTED, lw=1.4, zorder=1)
        for x, letter in zip(xs, letters):
            origin1 = letter in "ABC"
            ax.scatter(x, y, s=128, marker="o" if origin1 else "s", linewidth=.85,
                       facecolors="#e5f3f8" if origin1 else "#f8eade",
                       edgecolors=BLUE if origin1 else ORANGE, zorder=2)
            ax.text(x, y, letter, ha="center", va="center", fontsize=8,
                    fontweight="bold", color=INK, zorder=3)

    ax.text(.025, .742, "Two incumbent routes", fontsize=9, color=MUTED)
    chain([.069, .139, .209], .605, "ABC")
    chain([.069, .139, .209], .414, "DEF")
    ax.text(.025, .223, "Hide a 40-customer pool\nincluding the selected block.", fontsize=8.4,
            linespacing=1.38, va="center")

    ax.text(.345, .742, "Frozen MaskCO edge scores", fontsize=9, color=MUTED)
    ax.text(.345, .620, "One candidate", fontsize=8.4, color=MUTED)
    chain(np.linspace(.365, .622, 6), .505, "ABEDCF")
    ax.text(.345, .223, "Reuse scores for order proposals\nand greedy or regret repair.", fontsize=8.4,
            linespacing=1.38, va="center")

    ax.text(.716, .742, "Feasible contiguous segments", fontsize=8.7, color=MUTED)
    chain([.755, .821, .887], .605, "ABE")
    chain([.755, .821, .887], .414, "DCF")
    ax.text(.716, .223, "Find the best cuts for this order\nunder the cold-chain objective.", fontsize=8.4,
            linespacing=1.38, va="center")
    ax.plot([.025, .974], [.099, .099], lw=.7, color=RULE)
    ax.text(.025, .025, "Block search: 2–4 nearby routes, at most 24 customers.", fontsize=8.15, color=MUTED)
    save(fig, "mechanism")


def paired_effects(panels):
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.02), sharey=True)
    fig.subplots_adjust(left=.143, right=.979, top=.79, bottom=.31, wspace=.37)
    titles = ["a   Best external comparator", "b   Matched-distance comparator"]
    for col, (ax, color) in enumerate(zip(axes, COLORS)):
        plot_axes(ax)
        ax.axvline(0, color=MUTED, lw=.9, ls=(0, (3, 2)))
        ax.set_title(titles[col], loc="left", fontsize=8.95, fontweight="bold", pad=12)
        for index, source in enumerate(SOURCES):
            row = 2 - index
            panel = panels[source]
            method = panel["strongest_external"] if col == 0 else "ORDER_SPLIT_D"
            stat = panel["contrasts"][method]
            sample = sorted(stat["by_geometry"].values())
            offsets = .19 + np.asarray([i % 3 for i in range(len(sample))]) * .061
            ax.scatter(sample, row + offsets, s=12, color="white", edgecolors=color,
                       linewidths=.55, zorder=3)
            lo, hi = stat["ci95"]
            ax.plot([lo, hi], [row, row], color=color, linewidth=1.7)
            ax.scatter(stat["mean"], row, s=35, marker="D", facecolors=color, edgecolors="white",
                       linewidths=.55, zorder=4)
            ax.annotate(signed(stat["mean"]), (stat["mean"], row), xytext=(0, -8),
                        textcoords="offset points", ha="center", va="top", fontsize=8,
                        color=color, fontweight="bold")
        ax.set_ylim(-.52, 2.52)
        ax.set_xlabel("Paired net-benefit difference (U)", fontsize=8.6, labelpad=4)
    axes[0].set_yticks([2, 1, 0], ["VRPPDL\n10 days", "XTW\n8 geometries", "RWVRP\n8 cities"])
    axes[0].tick_params(axis="y", pad=7)
    axes[0].set_xlim(-51, 418)
    axes[0].set_xticks([0, 100, 200, 300, 400])
    axes[1].set_xlim(-61, 237)
    axes[1].set_xticks([-50, 0, 50, 100, 150, 200])
    handles = [Line2D([0], [0], ls="", marker="o", mfc="white", mec=MUTED, markersize=4,
                      label="One evaluation unit"),
               Line2D([0], [0], color=INK, marker="D", markersize=4.5, linewidth=1.45,
                      label="Mean and 95% bootstrap interval")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.55, .032), ncol=2,
               frameon=False, fontsize=8.0, handlelength=1.8, columnspacing=2)
    save(fig, "paired_effects")


def benchmark_ranks(panels, cross):
    ranks = [panels[s]["external_plus_candidate_ranks"] for s in SOURCES]
    names = ["ORDER_SPLIT"] + sorted(cross,
                                    key=lambda n: cross[n]["mean_U"])
    names = [n for n in names if n in ranks[0]]
    n = len(names)
    fig = plt.figure(figsize=(7.0, 4.49))
    left = fig.add_axes([.229, .115, .302, .719])
    right = fig.add_axes([.602, .115, .245, .719])
    left.set_title("a   Source rank", loc="left", fontweight="bold", fontsize=10, pad=34)
    right.set_title("b   Three-source advantage", loc="left", fontweight="bold", fontsize=10, pad=34)
    matrix = np.asarray([[r[name] for r in ranks] for name in names])
    colors = LinearSegmentedColormap.from_list("rank", ["#175778", "#84acba", "#e8eef0", "#f9fafa"], 13)
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            left.add_patch(Rectangle((j-.5, i-.5), 1, 1, facecolor=colors((value-1)/12),
                                     edgecolor="none"))
            left.text(j, i, str(value), ha="center", va="center", color="white" if value <= 3 else INK,
                      fontweight="bold" if value <= 3 else "normal", fontsize=8.0)
    left.set_xlim(-.5, 2.5)
    left.set_ylim(n-.5, -.5)
    for y in range(n-1):
        left.axhline(y+.5, color="white", lw=1.0)
    for x in [.5, 1.5]:
        left.axvline(x, color="white", lw=1.0)
    left.set_xticks(range(3), SHORT)
    left.xaxis.tick_top()
    left.tick_params(axis="x", length=0, pad=5, labelsize=8.6)
    left.set_yticks(range(n), ["MaskCO–OrderSplit" if m == "ORDER_SPLIT" else m for m in names])
    left.tick_params(axis="y", pad=6, labelsize=8.7)
    left.get_yticklabels()[0].set_fontweight("bold")
    left.spines[:].set_visible(False)
    plot_axes(right)
    right.set_xscale("log")
    right.set_xlim(32, 6300)
    right.xaxis.set_minor_locator(NullLocator())
    right.set_xticks([50, 200, 1000, 4000])
    right.xaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{int(x):,}"))
    right.set_ylim(n-.5, -.5)
    right.set_yticks([])
    right.set_xlabel("Net-benefit gain (U, log scale)", fontsize=8.6)
    right.text(1.345, 1.02, "Mean (U)", transform=right.transAxes, ha="center", va="bottom",
               color=MUTED, fontsize=8.2)
    right.text(.03, 0, "Reference", transform=right.get_yaxis_transform(), va="center",
               color=MUTED, fontsize=8.1)
    for i, name in enumerate(names[1:], 1):
        rec = cross[name]
        lo, hi = rec["interval_U"]
        right.plot([lo, hi], [i, i], color=BLUE, lw=1.45)
        right.scatter(rec["mean_U"], i, s=20, marker="D", color=BLUE, lw=.4,
                      edgecolors="white", zorder=4)
        right.text(1.48, i, f"{rec['mean_U']:+,.1f}", transform=right.get_yaxis_transform(),
                   ha="right", va="center", fontsize=7.8, color=INK)
    save(fig, "benchmark_ranks")


def retail(city_effects):
    cities = sorted(city_effects, key=lambda row: -float(row["delta_panel_best"]))
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(7.0, 3.67))
    fig.subplots_adjust(left=.233, right=.963, top=.843, bottom=.164, wspace=.325)
    for ax, field, title, color, xlim in zip(
        axes, ("delta_panel_best", "delta_matched"), ("a   ALNS", "b   Matched distance"),
        COLORS, ((-46, 110), (-8.5, 13)),
    ):
        plot_axes(ax)
        heading(ax, title)
        ax.axvline(0, color=MUTED, lw=.9)
        ax.set_xlim(xlim)
        vals = [float(row[field]) for row in cities]
        for i, value in enumerate(vals):
            ax.plot([0, value], [i, i], lw=1.25, color=color)
            ax.scatter(value, i, s=20, color=color, edgecolors="white", linewidth=.45, zorder=3)
            dx = 4 if value >= 0 else -4
            align = "left" if value >= 0 else "right"
            ax.annotate(signed(value), (value, i), xytext=(dx, 0), textcoords="offset points",
                        va="center", ha=align, fontsize=7.7, color=color)
        ax.set_xlabel("Paired net-benefit difference (U)", fontsize=8.5, labelpad=6)
    axes[0].set_xticks([-20, 0, 20, 40, 60, 80])
    axes[1].set_xticks([-5, 0, 5, 10])
    axes[0].set_yticks(range(len(cities)), [r["city"] for r in cities])
    axes[0].tick_params(axis="y", labelsize=8.4, pad=9)
    axes[0].set_ylim(len(cities)-.5, -.5)
    save(fig, "retail_heterogeneity")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Draw the four manuscript figures")
    parser.add_argument("--data", type=Path, default=HERE / "data" / "figure_values.json")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    values = load(args.data)
    OUT = args.out
    OUT.mkdir(parents=True, exist_ok=True)
    mechanism()
    paired_effects(values["panels"])
    benchmark_ranks(values["panels"], values["equal_source"])
    retail(values["cities"])
