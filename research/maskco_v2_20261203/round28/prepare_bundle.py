"""Copy the frozen native runtime and the exact spatial support with a private RNG."""

import argparse
import ast
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    source = (ROOT / "round25/collect_masks.py").read_text(encoding="utf-8")
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "make_pools")
    support = ast.get_source_segment(source, node)
    support = support.replace("def make_pools(task, routes, case_index, seed_index):", "def spatial_pools(task, routes, rng):")
    support = support.replace("    rng = np.random.default_rng([SEED, case_index, seed_index])\n", "")
    tail = '    while len(pools) < 32:\n        add("uniform", rng.choice(ids, size=40, replace=False))\n'
    if support.count(tail) != 1:
        raise ValueError("Original spatial and uniform support boundary changed")
    support = support.replace(tail, "")
    (HERE / "spatial_support.py").write_text('"""Twenty-four spatial pools and their parent-only Round25 features."""\n\nimport numpy as np\n\n' + support + "\n", encoding="utf-8")
    previous = ROOT / "round15/bundle02"
    for name in ("development_inputs.json", "exported_task.py", "v1_v2_matched.py"):
        shutil.copyfile(previous / name, args.output / name)
    shutil.copytree(previous / "frozen_solver", args.output / "frozen_solver")
    shutil.copytree(previous / "v2", args.output / "v2")
    for name in ("region_search.py", "spatial_support.py", "region_worker.py", "audit_regions.py", "region_chain.py"):
        shutil.copyfile(HERE / name, args.output / name)
    manifest = dict(status="RULES_ONLY", policies=["native", "spatial_random", "compactness", "quality_exposure"],
                    neural_status="round26 offline gate not passed; no neural region policy selected",
                    frozen_base="ORDER_SPLIT f0_r0 seed2000 steps1440", eligibility_rng=["seed", "epoch", 72352],
                    source_support="round25.make_pools spatial24; identical features and geometry; private RNG supplied")
    (args.output / "region_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
