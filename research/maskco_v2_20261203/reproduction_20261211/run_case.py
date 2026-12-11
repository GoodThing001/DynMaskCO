"""Run one frozen MASKCO comparison configuration from an order instance."""
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import sys


STRONG = ("MASKCO_V2", "ALNS_cached", "ALNS_plus", "NDS_Econ", "PyVRP_HGS", "OR_Tools_economic")
LEGACY = (
    "ALNS_legacy", "VNS", "CaR", "DeepACO", "POMO", "AttentionModel",
    "RouteFinder", "CaDA", "MVMoE", "RRNCO", "PyVRP_legacy",
)
RECENT = ("RouteFinder", "CaDA", "MVMoE", "RRNCO")
ENGINES = ("VROOM", "jsprit", "VRP pragmatic", "PyVRP-ILS", "Timefold")
METHODS = STRONG + LEGACY + ENGINES
DEFAULT_CASE = "fresh_xltw-test-n1654_p100"


def run(root, method, case_id, budget, destination, branch):
    main = root / "final_external_20261210_attempt03"
    all_panels = root / "all_panels_20261210"
    extension = root / "single_table_20261210"
    rows = json.loads((all_panels / "panel.json").read_text(encoding="utf-8"))
    row = next(r for r in rows if r["case"] == case_id)
    receipt_catalog = extension / "input_entry_catalog.json"
    selected_entry = None
    if receipt_catalog.is_file():
        names = json.loads(receipt_catalog.read_text(encoding="utf-8"))
        selected_entry = names.get(case_id, {}).get(method)
    if branch == "auto":
        branch = (
            "engine" if method in ENGINES else
            "road" if case_id.startswith("road_") and method in ("MASKCO_V2", "ALNS_cached", "OR_Tools_economic") else
            "extended" if selected_entry or case_id.startswith("road_") or row["N"] != 100 and method in LEGACY else
            "primary" if method in STRONG else "legacy"
        )
    if branch == "primary":
        sys.path[:0] = [str(main), str(root / "round165_reference/main01")]
        import run as primary
        import trial  # Registers the frozen bundle's constructor and evaluator paths.
        import references
        import v2_arms
        v2_arms.load_pinned_alns()
        torch = references.external.torch
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        policy = references.external.scaled_policy() if method == "NDS_Econ" else None
        raw = next(r for r in json.loads((main / "panel.json").read_text(encoding="utf-8")) if r["case"] == case_id)
        primary.ARMS = (method,)
        primary.run_block(raw, min(os.sched_getaffinity(0)), destination.parent, budget, policy)
        written = destination.parent / f"{case_id}_{method}.json.gz"
        if written != destination:
            written.rename(destination)
    elif branch == "legacy":
        sys.path.insert(0, str(main))
        entry = runpy.run_path(str(main / "legacy_final.py"))
        raw = next(r for r in json.loads((main / "panel.json").read_text(encoding="utf-8")) if r["case"] == case_id)
        entry["run_one"](method, raw, budget, destination)
    else:
        if branch == "road":
            entry = all_panels / "existing_road.py"
        elif branch == "engine":
            entry = all_panels / "external.py"
        else:
            entry = extension / (selected_entry or "batch60_entry.py")
        sys.path.insert(0, str(entry.parent))
        sys.argv = [str(entry), method, case_id, str(budget), str(destination)]
        runpy.run_path(str(entry), run_name="__main__")
    with gzip.open(destination, "rt", encoding="utf-8") as stream:
        result = json.load(stream)
    if (result["case"], result["arm"], result["seed"]) != (case_id, method, 74701):
        raise ValueError("Run receipt does not identify the requested configuration")
    if not result.get("history"):
        return dict(status=result["status"], case=case_id, arm=method, branch=branch)
    end = result["history"][-1]
    if end["elapsed_s"] > result["budget_s"]:
        raise ValueError("Endpoint exceeds the charged deadline")
    sys.path.insert(0, str(all_panels))
    from external import Case
    checked = Case(row, 0).score(end["routes"], audit=True)
    if checked is None or abs(checked["net_benefit_U"] - end["U"]) > 1e-5:
        raise ValueError("Strict endpoint replay disagrees")
    return dict(status="FEASIBLE", arm=method, branch=branch, case=case_id, N=row["N"],
                search_seconds=result["budget_s"], first_seconds=result["history"][0]["elapsed_s"],
                last_seconds=end["elapsed_s"], checked_net_benefit_U=checked["net_benefit_U"],
                used_vehicles=checked["used_vehicles"], improvements=len(result["history"]) - 1,
                origin=result.get("final_origin") or end.get("origin"),
                candidate_counts=result.get("solver_candidates"), version=result.get("version"),
                entry=selected_entry if branch == "extended" else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("case", default=DEFAULT_CASE)
    parser.add_argument("seconds", type=float)
    parser.add_argument("output", type=Path)
    parser.add_argument("--branch", choices=("auto", "primary", "legacy", "engine", "extended", "road"), default="auto")
    parser.add_argument("--inputs-trace", type=Path)
    args = parser.parse_args()
    root, dest = args.root.resolve(), args.output.resolve()
    if dest.exists():
        parser.error("Choose a new result filename")
    dest.parent.mkdir(parents=True, exist_ok=True)
    reads = set()
    project = str(root.parent) + os.sep
    former = os.environ.get("MASKCO_ORIGINAL_PROJECT")
    forbidden_prefix = former.rstrip(os.sep) + os.sep if former and os.path.isdir(former) else ""
    allowed_prefixes = tuple(p.rstrip(os.sep) + os.sep for p in
                             json.loads(os.environ.get("MASKCO_ALLOWED_PROJECTS", "[]")))

    def trace(event, values):
        if event not in ("open", "ctypes.dlopen") or not isinstance(values[0], (str, bytes)):
            return
        filename = os.path.abspath(os.fsdecode(values[0]))
        if forbidden_prefix and filename.startswith(forbidden_prefix) and not filename.startswith(allowed_prefixes):
            raise RuntimeError(f"Dependency resolves outside the detached reproduction tree: {filename}")
        if filename.startswith(project) and not filename.endswith(".pyc"):
            reads.add(filename)

    if args.inputs_trace or forbidden_prefix:
        sys.addaudithook(trace)
    try:
        summary = run(root, args.method, args.case, args.seconds, dest, args.branch)
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        dest.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    finally:
        if args.inputs_trace:
            for module in tuple(sys.modules.values()):
                filename = getattr(module, "__file__", None)
                if filename and os.path.abspath(filename).startswith(project):
                    reads.add(os.path.abspath(filename))
            args.inputs_trace.write_text(json.dumps(sorted(reads), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
