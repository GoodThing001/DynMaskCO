"""Draw the graphical abstract from the packaged prospective endpoints and effects."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle


HERE = Path(__file__).resolve().parent
BLUE, ORANGE = "#156284", "#a04a18"
INK, MUTED, RULE = "#182d3a", "#4c6270", "#dbe2e4"
FILL_BLUE, FILL_ORANGE = "#e5f3f8", "#f8eade"
SOURCES = ("VRPPDL-p100", "XTW-p100", "RWVRP-p100")


def read_results():
    data_dir = HERE / "data"
    panels = json.loads((data_dir / "figure_values.json").read_text(encoding="utf-8"))["panels"]
    paired = defaultdict(dict)
    with (data_dir / "audited_endpoints.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["method"] in ("ORDER_SPLIT", "ORDER_SPLIT_D") and row["source"] in SOURCES:
                key = row["source"], row["seed"], row["unit"], row["case"]
                paired[key][row["method"]] = float(row["net_benefit_U"])
    seed_units = defaultdict(list)
    for (source, seed, unit, _), pair in paired.items():
        seed_units[source, seed, unit].append(pair["ORDER_SPLIT"] - pair["ORDER_SPLIT_D"])
    seed_means = defaultdict(list)
    for (source, seed, _), deltas in seed_units.items():
        seed_means[source, seed].append(mean(deltas))
    passed = []
    summary = []
    for source in SOURCES:
        panel = panels[source]
        matched = panel["contrasts"]["ORDER_SPLIT_D"]
        units = matched["by_geometry"].values()
        positive_seeds = sum(mean(values) > 1e-6 for (key, _), values in seed_means.items() if key == source)
        if matched["mean"] > 1e-6 and sum(x > 1e-6 for x in units) > len(units) / 2 and positive_seeds >= 2:
            passed.append(source.split("-")[0])
        external = panel["strongest_external"]
        summary.append((source.split("-")[0], external, panel["contrasts"][external]["mean"], len(units)))
    return summary, passed


def draw(out):
    summary, passed = read_results()
    plt.rcParams.update({"font.family":"DejaVu Sans", "pdf.fonttype":42, "svg.fonttype":"none",
                         "text.color":INK, "savefig.facecolor":"white", "figure.facecolor":"white"})
    fig = plt.figure(figsize=(9, 3.6))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 9), ylim=(0, 3.6), aspect="equal")
    ax.axis("off")

    def label(x, y, wording, size=11, color=INK, weight="normal", ha="left"):
        ax.text(x, y, wording, va="center", ha=ha, fontsize=size, color=color,
                fontweight=weight, linespacing=1.05)

    def segment(xs, y, letters):
        ax.plot([xs[0], xs[-1]], [y, y], color=MUTED, lw=1.2, zorder=1)
        for x, letter in zip(xs, letters):
            if letter == "0":
                ax.add_patch(Rectangle((x-.075,y-.075), .15, .15,
                                       facecolor=INK, edgecolor=INK, zorder=2))
                label(x, y, letter, 8, "white", "bold", "center")
            else:
                if letter in "ABC":
                    ax.add_patch(Circle((x,y), .113, facecolor=FILL_BLUE, edgecolor=BLUE, lw=1.2, zorder=2))
                else:
                    ax.add_patch(Rectangle((x-.103,y-.103), .206, .206,
                                           facecolor=FILL_ORANGE, edgecolor=ORANGE, lw=1.05, zorder=2))
                label(x, y, letter, 9.2, INK, "bold", "center")

    label(.25, 3.29, "MaskCO route reconstruction for cold-chain delivery", 19.0, INK, "bold")
    n_units = sum(row[3] for row in summary)
    label(.27, 2.97, f"{n_units} prospective cases   ·   100 customers each   ·   12 external solvers   ·   60 s on one core", 10.5, MUTED)
    ax.plot([.27,8.72],[2.75,2.75], color=RULE, lw=1)
    ax.plot([4.86,4.86],[.33,2.53], color=RULE, lw=1)

    label(.27,2.48,"From a masked order to a feasible fleet", 12.6, BLUE, "bold")
    label(.28,2.00,"Visit order", 11.5, INK, "bold")
    segment([1.60,2.15,2.70,3.25,3.80,4.35],2.00,"ABEDCF")
    ax.plot([2.974,2.974],[1.80,2.19], color=ORANGE, lw=1.3, ls=(0,(2,1.5)))
    ax.add_patch(FancyArrowPatch((1.43,1.71),(1.43,1.36),arrowstyle="-|>",mutation_scale=10,
                                 color=ORANGE,linewidth=1.25))
    label(1.61,1.54,"Choose breaks by net return", 10.8, ORANGE)
    label(.28,1.13,"Two routes", 11.5, INK, "bold")
    segment([1.50,1.80,2.10,2.40,2.70],1.13,"0ABE0")
    segment([3.07,3.37,3.67,3.97,4.27],1.13,"0DCF0")
    label(1.50,.83,"0 = depot", 8.7, MUTED)
    label(.28,.53,"Fleet return", 11.5, INK, "bold")
    label(1.52,.53,"Delivered value − travel − refrigeration", 10.7)

    label(5.08,2.48,"Net return over the best external solver", 11.9, BLUE, "bold")
    label(5.08,2.13,"Source", 9.5, MUTED)
    label(6.40,2.13,"Best external", 9.5, MUTED)
    label(8.72,2.13,"Gain (U)", 9.5, MUTED, ha="right")
    for i,(name, external, delta, _) in enumerate(summary):
        y = 1.88 - .35*i
        label(5.08,y,name,11.2)
        label(6.40,y,external,11.2)
        label(8.72,y,f"{delta:+.2f}",13.2,BLUE,"bold","right")
    ax.plot([5.08,8.72],[.94,.94],color=RULE,lw=.85)
    label(5.08,.70,"Heatmap vs. matched distance scores", 10.9, INK, "bold")
    label(5.08,.45,f"Stability gate met on {len(passed)}/{len(summary)} sources ({', '.join(passed)}).", 10.9, ORANGE)

    out.parent.mkdir(exist_ok=True,parents=True)
    fig.savefig(out, metadata={"Title":"MaskCO route reconstruction for cold-chain delivery"})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE.parent/"overleaf"/"submission"/"graphical_abstract.pdf")
    draw(parser.parse_args().output)
