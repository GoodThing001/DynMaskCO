"""Build manuscript tables and figures from archived supplementary results."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
DATA = HERE / "data/supplementary"
TEX = HERE.parent / "overleaf"
TABLES = TEX / "tables"
TABLES.mkdir(exist_ok=True)


def read(batch, name="summary.csv"):
    with (DATA / batch / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def signed(value):
    return f"{float(value):+.2f}"


def interval(row, lo="lo", hi="hi"):
    return f"$[{signed(row[lo])},{signed(row[hi])}]$"


def table(name, caption, label, spec, header, rows):
    placement = "htbp" if name in ("factorial_sources", "checkpoints", "scenarios") else "tbp"
    lines = [r"\begin{table}[" + placement + "]", r"\centering\small", r"\caption{" + caption + "}",
             r"\label{" + label + "}", r"\begin{tabular}{@{}" + spec + "@{}}", r"\toprule",
             " & ".join(header) + r"\\", r"\midrule"]
    lines += [" & ".join(row) + r"\\" for row in rows]
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    (TABLES / (name + ".tex")).write_text("\n".join(lines) + "\n", encoding="utf8")


factorial = read("factorial_confirm01")
labels = ["C: Split with learning", "D: Split with distance", "A: Learning, no Split",
          "B: Learning, with Split", "Interaction: B$-$A"]
table("factorial", "Contemporaneous four-arm contrasts on 26 cases. Each contrast averages three paired seeds within a case and then gives equal weight to the three sources. C and D are the primary contrasts; the remaining contrasts are secondary.",
      "tab:factorial", "lrrr", ["Contrast", r"$\Delta U$", r"95\% descriptive interval", "Case wins"],
      [[label, "$" + signed(r["U"]) + "$", interval(r), r["wins"] + "/26"] for label, r in zip(labels, factorial)])
p7 = read("p7_external04")
labels = ["Full vs. enhanced ALNS", "Distance vs. enhanced ALNS", "Enhanced vs. original ALNS", "Full vs. distance"]
table("enhanced_alns", "Separate four-method comparison on the same 26-case panel with new paired seeds. Full denotes MaskCO--OrderSplit and distance denotes its matched distance variant. The enhanced ALNS settings were selected on training geometries.",
      "tab:enhanced", "lrrr", ["Contrast", r"$\Delta U$", r"95\% descriptive interval", "Case wins"],
      [[label, "$" + signed(r["U"]) + "$", interval(r), r["wins"] + "/26"] for label, r in zip(labels, p7)])
p6 = [r for r in read("p6_extended02") if r["contrast"] == "ORDER_SPLIT-ALNS_NATIVE"]
scenario_labels = {"base": "Reference", "slow_decay": "Slower decay", "fast_decay": "Faster decay",
                   "quality_085": "Minimum quality 0.85", "value_half": "Cargo value $0.5$ times",
                   "value_double": "Cargo value $2$ times", "refrigeration_double": "Cooling price $2$ times",
                   "distance_double": "Distance price $2$ times", "ambient_303": "Ambient temperature 303 K"}
table("scenarios", "Reoptimized cold-chain scenarios on nine cases. Values compare the complete solver with enhanced ALNS after both methods reoptimize under the changed parameters. Each case averages three seeds; source weights are equal.",
      "tab:scenarios", "lrr", ["Scenario", r"$\Delta U$", r"95\% descriptive interval"],
      [[scenario_labels[r["scenario"]], "$" + signed(r["U"]) + "$", interval(r)] for r in p6])
small = read("sized_native01r1", "small_summary.csv")
arm_names = {"ORDER_SPLIT": "Full", "ORDER_SPLIT_D": "Distance", "ALNS_NATIVE": "Enhanced ALNS"}
table("exact", r"Native solutions on six ten-customer subproblems, with three search seeds per method. Gap is measured relative to exact optimal economic loss; optimal hits use a tolerance of $10^{-6}$ U.",
      "tab:exact", "lrrr", ["Method", r"Mean gap (\%)", r"Maximum gap (\%)", "Optimal hits"],
      [[arm_names[r["arm"]], f"{float(r['gap_pct']):.4f}", f"{float(r['gap_max_pct']):.4f}", r["optimal_hits"] + "/18"] for r in small])
scale = read("sized_native01r1", "scale_contrasts.csv")
timing = {r["N"]: r for r in read("sized_native01r1", "execution_summary.csv") if r["arm"] == "ORDER_SPLIT"}
table("scale", "Real-size scaling on three nested XTW parents, averaged first over three seeds and then over parents. All methods retain the same 60-second budget. Forward time is for the complete solver.",
      "tab:scale", "rrrrr", ["Customers", r"Full$-$ALNS", r"Distance$-$ALNS", r"Full$-$distance", "Forward (s)"],
      [[r["N"], signed(r["order_minus_classical_U"]), signed(r["distance_minus_classical_U"]),
        signed(r["order_minus_distance_U"]), f"{float(timing[r['N']]['forward_s']):.2f}"] for r in scale])
checkpoints = [r for r in read("fullwall02r1") if r["arm"].startswith("f0_")]
table("checkpoints", "Complete-controller checkpoint replication on nine cases and three paired search seeds. Weights are fixed within each arm; the primary method retains the original checkpoint r0.",
      "tab:checkpoints", "lrrr", ["Checkpoint", r"Gain vs. distance (U)", r"95\% descriptive interval", "Case wins"],
      [[r["arm"].replace("_", r"\_"), signed(r["vs_distance_U"]), interval(r, "vs_distance_U_lo", "vs_distance_U_hi"),
        r["vs_distance_U_wins"] + "/9"] for r in checkpoints])
sources = read("factorial_confirm01", "source_contrasts.csv")
short = {r["contrast"]: label for label, r in zip(["C", "D", "A", "B", "Interaction"], factorial)}
table("factorial_sources", "Source-specific contrasts from the contemporaneous four-arm experiment. Units are delivery days, benchmark geometries and retail cities, respectively.",
      "tab:factorialsources", "llrrr", ["Contrast", "Source", r"$\Delta U$", r"95\% descriptive interval", "Wins"],
      [[short[r["contrast"]], r["source"], signed(r["U"]), interval(r), r["wins"] + "/" + r["cases"]] for r in sources])

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none"})
fig, ax = plt.subplots(figsize=(6.8, 3.8))
for i, r in enumerate(p6):
    value, lo, hi = (float(r[k]) for k in ("U", "lo", "hi"))
    ax.errorbar(value, i, xerr=[[value - lo], [hi - value]], fmt="o", ms=4, capsize=2,
                color="#156284", linewidth=1.1)
ax.axvline(0, color=".5", ls="--", lw=.8)
ax.set_yticks(range(len(p6)), [scenario_labels[r["scenario"]].replace("$", "") for r in p6])
ax.invert_yaxis()
ax.set_xlabel("Full solver minus enhanced ALNS (U)")
ax.spines[["top", "left", "right"]].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.grid(axis="x", color=".92")
fig.tight_layout()
fig.savefig(TEX / "figures/scenario_effects.pdf")
plt.close(fig)

fig, ax = plt.subplots(figsize=(7.2, 2.9))
ax.set_xlim(0, 10); ax.set_ylim(0, 4); ax.axis("off")
ax.text(.05, 3.65, "Masked reconstruction with economic route splitting", fontsize=14, weight="bold")
steps = [(0.1, "Known deliveries", "Mass, windows, quality"), (3.5, "Cross-route orders", "Masked prediction and repairs"),
         (6.9, "Economic Split", "Feasible routes by net benefit")]
for x, title, detail in steps:
    ax.add_patch(plt.Rectangle((x, 1.9), 2.9, 1.1, fill=False, ec="#156284", lw=1.1))
    ax.text(x + 1.45, 2.65, title, ha="center", fontsize=11)
    ax.text(x + 1.45, 2.2, detail, ha="center", fontsize=8.2)
for x in (3.05, 6.45):
    ax.annotate("", xy=(x + .4, 2.45), xytext=(x, 2.45), arrowprops=dict(arrowstyle="->", color=".35"))
ax.text(.1, 1.15, "26 cases | 3 sources | 60 s per method on one CPU core", fontsize=10)
ax.text(.1, .6, f"Split gain: {float(factorial[0]['U']):+.2f} U with learning; {float(factorial[1]['U']):+.2f} U with distance", fontsize=10, color="#156284")
ax.text(.1, .05, f"Full method vs. enhanced ALNS: {float(p7[0]['U']):+.2f} U in a separate matched comparison", fontsize=10)
fig.tight_layout(pad=.5)
fig.savefig(TEX / "submission/graphical_abstract.pdf")
fig.savefig(HERE.parent / "Graphical_abstract_preview.png", dpi=220)
plt.close(fig)
print("Seven tables, scenario figure and graphical abstract written from archived data")
