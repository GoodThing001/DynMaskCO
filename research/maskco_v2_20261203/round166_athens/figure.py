"""Plot paired day-level net-benefit differences for the six-vehicle scenario."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent


def plot():
    table = pd.read_csv(HERE / "daily_effects.csv")
    data = table[(table.K == 6) & (table.traffic == "mostlikely")]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.6), sharex=True, sharey=True, layout="constrained")
    for ax, batch, label, color in zip(axes, ("paired01", "or01"), ("Cached ALNS", "Economic OR-Tools"),
                                        ("#12615a", "#9a4e25")):
        frame = data[data.batch == batch].sort_values("day")
        measured = frame.dropna(subset=["U"])
        ax.axvline(0, color="#494949", linewidth=0.95)
        ax.hlines(measured.day, 0, measured.U, color=color, lw=1.45, alpha=0.60)
        ax.scatter(measured.U, measured.day, s=20, color=color, zorder=3)
        for day in frame.loc[frame.U.isna(), "day"]:
            ax.text(0.5, day, "No paired feasible solutions", transform=ax.get_yaxis_transform(),
                    ha="center", va="center", fontsize=7, color="#555555")
        ax.set_title(f"V2 vs. {label}", loc="left", fontsize=10.5, fontweight="semibold")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#636363")
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", linewidth=0.45, color="#dbdbdb")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Operating day")
    axes[0].set_yticks(np.arange(1, 10))
    axes[0].set_ylim(9.6, 0.4)
    fig.supxlabel("Daily model net benefit, V2 minus reference (U)", fontsize=10)
    for ext in ("pdf", "png"):
        fig.savefig(HERE / f"paired_days.{ext}", dpi=210, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    plot()
