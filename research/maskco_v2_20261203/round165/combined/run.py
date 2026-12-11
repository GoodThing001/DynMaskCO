"""Execute the registered raw-instance combinations sequentially per physical core."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
import subprocess
import sys

from recipe import ARMS, solve

HERE = Path(__file__).resolve().parent
SEEDS = (74031, 74032)


def blocks():
    import trial

    panel = trial.panel()
    return [(r, seed) for size in (500, 1000) for seed in SEEDS for r in panel if r["N"] == size]


def lane(index):
    import trial

    row, seed = blocks()[index]
    for arm in Random(74030 + index).sample(ARMS, len(ARMS)):
        result = solve(row, arm, seed)
        trial.write_result(HERE / "main01" / f"{row['case']}_{seed}_{arm}.json.gz", result)
        print(row["case"], seed, arm, result["terminal_U"], flush=True)


def main():
    if sys.argv[1] == "lane":
        lane(int(sys.argv[2]))
        return
    cpus = list(map(int, sys.argv[1:]))
    out = HERE / "main01"
    out.mkdir()
    total = len(blocks())

    def worker(slot):
        for idx in range(slot, total, len(cpus)):
            with (out / f"block{idx:02d}.log").open("x") as log:
                cmd = ["taskset", "-c", str(cpus[slot]), sys.executable, "-B", str(HERE / "run.py"), "lane", str(idx)]
                subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)

    with ThreadPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker, range(len(cpus))))
    if len(list(out.glob("*.json.gz"))) != total * len(ARMS):
        raise ValueError("Incomplete combined development matrix")


if __name__ == "__main__":
    main()
