"""Plot audited economic trade-offs and completed paired comparisons."""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "figures"


def save(fig, name):
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / (name + ".png"), dpi=220, bbox_inches="tight")
    fig.savefig(OUT / (name + ".svg"), bbox_inches="tight")
    plt.close(fig)


def economic_actions():
    cases = [
        ("LT58_xtw_n115_p100_14200", "n115: exchange 3 + 4 customers"),
        ("LT58_xtw_n129_p100_14201", "n129: exchange 2 + 2 customers"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8), sharex=True)
    for ax, (cell, title) in zip(axes, cases):
        path = ROOT / "long_tail_screen/probe/recovered/outputs/cells" / cell / "terminal.json.gz"
        result = json.loads(gzip.decompress(path.read_bytes()))
        before, after = [row["score"] for row in result["history"][:2]]
        contributions = np.array([
            before["quality_loss_value_U"] - after["quality_loss_value_U"],
            before["distance_km"] - after["distance_km"],
            before["refrigeration_cost_U"] - after["refrigeration_cost_U"],
        ])
        gain = after["net_benefit_U"] - before["net_benefit_U"]
        if abs(contributions.sum() - gain) > 1e-7:
            raise ValueError("The fixed 1 U/km profile does not reconcile with these scores")
        ax.barh([2, 1, 0], contributions,
                color=["#21766B" if x >= 0 else "#B75C4A" for x in contributions])
        ax.set_yticks([2, 1, 0], ["Quality loss", "Distance cost", "Cooling cost"])
        ax.axvline(0, color="#666666", linewidth=.8)
        for y, value in zip([2, 1, 0], contributions):
            ax.text(value + (2 if value >= 0 else -2), y, f"{value:+.2f}",
                    va="center", ha="left" if value >= 0 else "right", fontsize=9)
        ax.set_title(title + f"\nNet gain: {gain:+.2f} U", fontsize=11)
        ax.set_xlabel("Contribution to net benefit gain (U)")
        ax.set_xlim(-35, 120)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Strict economic evaluation permits different cost trade-offs", fontsize=13)
    fig.text(.5, -.01, "Positive = cost reduction. Audited development replays, not independent confirmation.",
             ha="center", fontsize=9, color="#555555")
    fig.tight_layout()
    save(fig, "economic_tradeoffs")


def paired_results():
    panels = []
    for phase, label in [("dev", "Development"), ("confirm", "Reserved validation")]:
        path = ROOT / "long_tail_online" / phase / "summary.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf8"))
            if data["status"] == "COMPLETE":
                panels.append((label, data["comparisons"]["ALNS"], data["seed_count"]))
    if not panels:
        return
    fig, axes = plt.subplots(len(panels), 1, figsize=(10, 3.3 * len(panels)), squeeze=False)
    for ax, (label, metrics, seeds) in zip(axes[:, 0], panels):
        geometry = list(metrics["by_geometry"])
        values = [metrics["by_geometry"][g]["U"] for g in geometry]
        ax.bar([g.replace("XTW-", "") for g in geometry], values,
               color=["#21766B" if value > 1e-7 else "#B75C4A" for value in values])
        ax.axhline(0, color="#555555", linewidth=.8)
        lo, hi = metrics["interval"]
        ax.set_title(f"{label}: {len(geometry)} geometries, {seeds} seed(s) per arm\n"
                     f"Equal-geometry mean {metrics['mean']['U']:+.2f} U; "
                     f"descriptive 95% interval [{lo:+.2f}, {hi:+.2f}]", fontsize=11)
        ax.set_ylabel("Candidate - ALNS60 (U)")
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    save(fig, "paired_comparison")


if __name__ == "__main__":
    economic_actions()
    paired_results()
    print(OUT)
