"""Generate the paper's tables and figures from frozen analysis files."""
import csv
from pathlib import Path
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE.parents[1]
SUMMARY = PROTOCOL / "summary"
AUDIT = PROTOCOL.parent / "audit_20261210"
FIGURES = HERE / "figures"
FIGURES.mkdir(exist_ok=True)
SUBSTITUTIONS = {
    "严格缓存 ALNS": "Strict cached ALNS",
    "经济 OR-Tools": "Economic OR-Tools",
    "PyVRP（原配置）": "PyVRP (legacy)",
    "XLTW 独立": "Independent XLTW",
    "Routific 几何": "Routific geometric",
    "Routific 道路限车": "Routific road",
    "雅典 · 原四车": "Athens, four vehicles",
    " 客": "",
    " · ": " ",
}
ARMS = {
    "A_FULL": "Full",
    "B_NO_SPOILAGE": "No depreciation",
    "C_NO_COOLING": "No cooling",
    "D_DISTANCE": "Distance only",
}
FACTORS = {
    "R": "Pricing reuse",
    "S": "Spatial restart",
    "RS": "Interaction",
    "full_vs_original": "Both changes",
}
DEADLINE_PANELS = (
    ("XLTW", "100", "XLTW 100"),
    ("XLTW独立500", "500", "Independent XLTW 500"),
    ("XLTW", "1000", "XLTW 1,000"),
    ("Routific几何", "1000", "Routific geometric 1,000"),
)
BLUE, TEAL, RUST, INK = "#286087", "#377d78", "#ac663b", "#192d3b"


def read(name):
    with (SUMMARY / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def english(text):
    for old, new in SUBSTITUTIONS.items():
        text = text.replace(old, new)
    return text.replace("1000", "1,000").replace("-", "−")


def signed(value):
    return f"{float(value):+,.2f}".replace("-", "−")


def number(value):
    return f"{float(value):,.2f}".replace("-", "−")


def table(headers, rows):
    return "\n".join(
        "| " + " | ".join(row) + " |"
        for row in (headers, tuple("---" for _ in headers), *rows)
    )


def main_table():
    lines = (AUDIT / "论文主结果表.md").read_text(encoding="utf-8").splitlines()
    rows = [line.strip("|").split("|") for line in lines if line.startswith("| ")][1:]
    formatted = []
    for row in rows:
        panel, v_ok, v_u, baseline, b_ok, b_u, diff, record, loss, first = map(str.strip, row)
        formatted.append((english(panel), v_ok, v_u, english(baseline).replace("OR−", "OR-"),
                          b_ok, b_u, english(diff), record, english(loss), first))
    if len(formatted) != 17:
        raise ValueError(f"Expected 17 panel summaries, got {len(formatted)}")
    return table(("Panel", "V2 ok", "V2 mean U", "Best external", "Ext. ok",
                  "Ext. mean U", "ΔU", "W/T/L", "Δloss %", "First s"), formatted)


def factor_table(items):
    rows = []
    for key, label in FACTORS.items():
        row = [label]
        for scale in ("500", "1000"):
            item = next(r for r in items if r["N"] == scale and r["effect"] == key)
            row.extend((signed(item["mean_delta_U"]),
                        f"[{number(item['CI95_low_U'])}, {number(item['CI95_high_U'])}]"))
        rows.append(tuple(row))
    return table(("Contrast", "500 mean", "500 95% interval", "1,000 mean", "1,000 95% interval"), rows)


def objective_table(items):
    fields = ("net_benefit_U", "equivalent_loss_cost_U", "quality_loss_value_U",
              "refrigeration_cost_U", "transport_cost_U")
    rows = [(f"{int(r['N']):,}", ARMS[r["arm"]], f'{r["feasible"]}/{r["trials"]}',
             *(number(r[f]) for f in fields)) for r in items]
    return table(("Size", "Search objective", "Feasible", "Net benefit", "Total loss",
                  "Depreciation", "Cooling", "Mileage"), rows)


def deadline_table(items):
    rows = []
    for source, scale, label in DEADLINE_PANELS:
        arms = [r for r in items if r["source"] == source and r["N"] == scale and r["arm"] == "MASKCO_V2"]
        arms.sort(key=lambda r: float(r["budget_s"]))
        rows.append((label, arms[0]["registered"], *(signed(r["mean_delta_U"]) for r in arms)))
    return table(("Panel", "Mothers", "30 s", "60 s"), rows)


def save(fig, name):
    for suffix in ("png", "pdf"):
        fig.savefig(FIGURES / f"{name}.{suffix}", dpi=300, bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)


def block(ax, x, y, width, height, title, detail, color=BLUE):
    ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle="round,pad=0.045",
                               facecolor="#f0f4f6", linewidth=0.85, edgecolor=color))
    ax.text(x + width / 2, y + height * 0.66, title, ha="center", va="center",
            color=INK, weight="bold", fontsize=10)
    ax.text(x + width / 2, y + height * 0.29, detail, ha="center", va="center",
            color=INK, fontsize=8.5, linespacing=1.25)


def arrow(ax, start, end, connection="arc3"):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=11,
                                 connectionstyle=connection, linewidth=1, color=INK))


def workflow():
    fig, ax = plt.subplots(figsize=(8.5, 3.75))
    ax.set(xlim=(0, 12.25), ylim=(0, 5.1))
    ax.axis("off")
    block(ax, 0.1, 3.4, 3.05, 1.15, "Orders and limits", "Travel, time and quality\nCapacity and fleet limits")
    block(ax, 4.05, 3.4, 3.30, 1.15, "Independent start", "Economic insertion\n100 customers: dual start")
    block(ax, 8.25, 3.4, 3.65, 1.15, "Granular improvement", "Price changed sequences\nReuse exact prices")
    block(ax, 8.25, 1.48, 3.65, 1.15, "Spatial group restart", "Remove a group of neighbors\nReinsert by economic regret", TEAL)
    block(ax, 4.05, 1.48, 3.30, 1.15, "State and incumbent", "Verify coverage and limits\nKeep the best complete fleet", TEAL)
    block(ax, 0.1, 1.48, 3.05, 1.15, "Return at cutoff", "Verified route fleet\nand economic components", TEAL)
    arrow(ax, (3.22, 3.98), (3.98, 3.98))
    arrow(ax, (7.42, 3.98), (8.18, 3.98))
    arrow(ax, (10.08, 3.30), (10.08, 2.72))
    ax.text(9.92, 3.02, "No improvement", ha="right", va="center", fontsize=8)
    arrow(ax, (8.18, 2.05), (7.42, 2.05))
    arrow(ax, (3.98, 2.05), (3.22, 2.05))
    ax.text(3.60, 2.23, "Cutoff", ha="center", va="bottom", fontsize=8)
    arrow(ax, (8.44, 3.32), (7.17, 2.72))
    ax.text(7.34, 2.99, "Move found", ha="right", va="bottom", fontsize=8)
    ax.plot([5.70, 5.70, 12.15, 12.15, 10.08], [1.40, 0.72, 0.72, 4.81, 4.81],
            lw=0.9, c=INK, clip_on=False)
    arrow(ax, (10.08, 4.81), (10.08, 4.61))
    ax.text(8.75, 0.46, "Continue while budget remains", ha="center", va="center", fontsize=8)
    save(fig, "01_search_workflow")


def objective_figure(items):
    fig, axes = plt.subplots(1, 2, figsize=(8.1, 3.35), layout="constrained", sharey=True)
    for ax, scale in zip(axes, ("500", "1000")):
        rows = [r for r in items if r["N"] == scale]
        bottom = np.zeros(len(rows))
        for field, label, color in (("transport_cost_U", "Mileage", BLUE),
                                    ("refrigeration_cost_U", "Refrigeration", TEAL),
                                    ("quality_loss_value_U", "Quality depreciation", RUST)):
            heights = np.array([float(r[field]) for r in rows])
            ax.bar(range(4), heights, bottom=bottom, width=0.67, color=color, label=label)
            bottom += heights
        ax.set_title(f"{int(scale):,} customers")
        ax.set_xticks(range(4), ["Full", "No\nspoilage", "No\ncooling", "Distance\nonly"])
        ax.set_ylim(0, 186000)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x / 1000:g}"))
        ax.grid(axis="y", color="#dde3e7", linewidth=0.7)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Loss under full evaluation (thousand U)")
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=3, loc="outside upper center", frameon=False)
    save(fig, "02_objective_ablation")


def factor_figure(items):
    fig, axes = plt.subplots(1, 2, figsize=(8.1, 2.85), layout="constrained", sharey=True)
    for ax, scale in zip(axes, ("500", "1000")):
        panel = [next(r for r in items if r["N"] == scale and r["effect"] == key) for key in FACTORS]
        for y, (key, row) in enumerate(zip(FACTORS, panel)):
            est, low, high = (float(row[k]) for k in ("mean_delta_U", "CI95_low_U", "CI95_high_U"))
            ax.errorbar(est, y, xerr=[[est - low], [high - est]], fmt="o", capsize=3,
                        color=RUST if key == "RS" else BLUE, markersize=5)
        ax.axvline(0, linewidth=0.8, color=INK)
        ax.set(yticks=range(4), yticklabels=list(FACTORS.values()),
               title=f"{int(scale):,} customers", xlabel="Net benefit effect (U)")
        ax.grid(axis="x", color="#dde3e7", linewidth=0.7)
    axes[0].invert_yaxis()
    save(fig, "03_search_factors")


def first_delivery(items):
    fig, axes = plt.subplots(2, 2, figsize=(8.1, 4.15), layout="constrained", sharex=True, sharey=True)
    for ax, (source, scale, label) in zip(axes.flat, DEADLINE_PANELS):
        for arm, name, color, line in (
            ("MASKCO_V2", "DynMaskCO-CC", BLUE, "-"), ("ALNS_cached", "Strict cached ALNS", RUST, "--")
        ):
            panel = [r for r in items if r["N"] == scale and r["source"] == source
                     and r["arm"] == arm and float(r["budget_s"]) == 60]
            observed = sorted(float(r["first_received_s"]) for r in panel if r["first_received_s"])
            fractions = np.arange(1, len(observed) + 1) / len(panel)
            ax.step([0, *observed, 60], [0, *fractions, fractions[-1]], where="post",
                    color=color, linestyle=line, linewidth=1.7, label=name)
        ax.set(title=f"{label} (n = {len(panel)})", xlim=(0, 60), ylim=(0, 1.04))
        ax.tick_params(axis="both", labelsize=9.5)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(color="#dde3e7", linewidth=0.7)
    fig.supxlabel("Wall-clock time from process launch (s)")
    fig.supylabel("Runs with first verified fleet")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=2, loc="outside upper center", frameon=False)
    save(fig, "04_first_delivery")


def graphical_abstract():
    fig, ax = plt.subplots(figsize=(8.25, 2.3))
    ax.set(xlim=(0, 12), ylim=(0, 3))
    ax.axis("off")
    block(ax, 0.1, 0.7, 3.25, 1.65, "Strict route pricing", "Latest departure\nEarliest service\nDistance, cooling and age")
    block(ax, 4.05, 0.7, 3.6, 1.65, "Time-limited search", "Reuse unchanged prices\nRebuild groups of orders")
    block(ax, 8.40, 0.7, 3.5, 1.65, "Lower economic loss", "3.99% at 500 customers\n4.34% at 1,000 customers", TEAL)
    arrow(ax, (3.42, 1.52), (3.98, 1.52))
    arrow(ax, (7.72, 1.52), (8.33, 1.52))
    ax.text(10.15, 0.33, "Five seeds vs strict cached ALNS", fontsize=8, ha="center", color=INK)
    save(fig, "graphical_abstract")


def main():
    plt.rcParams.update({"font.family": "DejaVu Serif", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42})
    objectives = read("P0-1_objectives.csv")
    factors = read("P0-3_factorial.csv")
    tables = {
        "main": main_table(), "objective": objective_table(objectives),
        "factor": factor_table(factors), "deadline": deadline_table(read("P1-3_deadline.csv")),
    }
    source = HERE / "DynMaskCO-CC_English_Manuscript.md"
    content = source.read_text(encoding="utf-8")
    for key, value in tables.items():
        pattern = rf"<!-- {key}-results -->(?:\n\|[^\n]*)*"
        content, count = re.subn(pattern, f"<!-- {key}-results -->\n{value}", content)
        if count != 1:
            raise ValueError(f"Expected one table location for {key}")
    source.write_text(content, encoding="utf-8")
    workflow()
    objective_figure(objectives)
    factor_figure(factors)
    first_delivery(read("P1-3_逐次交付.csv"))
    graphical_abstract()


if __name__ == "__main__":
    main()
