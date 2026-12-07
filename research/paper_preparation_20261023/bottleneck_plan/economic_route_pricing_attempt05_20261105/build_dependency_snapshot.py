"""Copy the local static-profit import closure into this attempt package."""

from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[3] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"
SEEDS = {
    "experiment_scope", "profit_core", "timed_search", "profit_neural",
    "economic_destroy_worker", "action_calibration_search",
    "action_calibration_mechanism_v2",
}
AVAILABLE = {path.stem: path for path in SOURCE.glob("*.py")}


def main() -> None:
    pending = list(SEEDS)
    included = set()
    while pending:
        name = pending.pop()
        if name in included:
            continue
        path = AVAILABLE[name]
        included.add(name)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                imports = (alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports = (node.module.split(".")[0],)
            else:
                continue
            pending.extend(module for module in imports if module in set(AVAILABLE) - included)
    names = sorted(f"{name}.py" for name in included)
    for name in names:
        target = HERE / name
        if target.exists() and target.read_bytes() != (SOURCE / name).read_bytes():
            raise ValueError(f"existing snapshot differs: {name}")
        if not target.exists():
            shutil.copyfile(SOURCE / name, target)
    (HERE / "frozen_dependency_files.json").write_text(
        json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(names, ensure_ascii=False))


if __name__ == "__main__":
    main()
