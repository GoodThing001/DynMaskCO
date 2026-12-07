"""Compare the reused spatial support and the sole native-loop insertion."""

import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "data"))
from admission_dev import FreightDevTask
from region_search import RegionSelector, configured_solve, np
from spatial_support import spatial_pools


def main():
    source = (ROOT / "round25/collect_masks.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "make_pools")
    namespace = dict(np=np, SEED=72350)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / "round25/collect_masks.py"), "exec"), namespace)
    checks = []
    for case_index, case in ((0, "vrppdl_be_fr_2_f_p100"), (6, "vrppdl_nl_mo_2_f_p100")):
        task = FreightDevTask(case)
        routes = task.initial()
        expected = namespace["make_pools"](task, routes, case_index, 0)[:24]
        actual = spatial_pools(task, routes, np.random.default_rng([72350, case_index, 0]))
        if expected != actual:
            raise ValueError("Shared twenty-four pools, original IDs or twelve features changed")
        for policy in ("spatial_random", "compactness", "quality_exposure"):
            left, right = RegionSelector(policy), RegionSelector(policy)
            a, b = left(task, routes, 72319, 1), right(task, routes, 72319, 1)
            if not np.array_equal(a, b) or left.records[0]["X12"] != right.records[0]["X12"]:
                raise ValueError("Independent eligibility RNG is not repeatable")
        checks.append(dict(case=case, exactly_equal_spatial_pools=24, exactly_equal_feature_values=24 * 12,
                           policies_repeatable=3))
    native = ROOT / "round15/bundle02/frozen_solver/pool_search.py"
    original_tree = ast.parse(native.read_text(encoding="utf-8"))
    solve = next(n for n in original_tree.body if isinstance(n, ast.FunctionDef) and n.name == "solve")
    namespace = dict(np=np)
    exec(compile(ast.Module(body=[solve], type_ignores=[]), str(native), "exec"), namespace)
    _, invariant = configured_solve(SimpleNamespace(solve=namespace["solve"]), lambda *args: None)
    result = dict(status="PASS", support=checks, original_native_loop=invariant,
                  learned_region_policy_selected=False)
    output = HERE / "support_check01.json"
    if output.exists():
        raise ValueError("Choose a new check output")
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
