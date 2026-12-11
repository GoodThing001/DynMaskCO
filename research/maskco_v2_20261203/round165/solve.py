"""Build or run the strict cold-chain solver from an original projected instance."""
import argparse
from contextlib import contextmanager, nullcontext
import ctypes
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
ROOT = V2.parents[1]
sys.path[:0] = list(map(str,(V2 / "round163",V2 / "round153",V2 / "round142",
                             ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
import trial
sys.path.insert(0,str(HERE/"road"))
import cap_run as road_method

NATIVE = HERE / "native"
SOURCES = [ROOT / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01/masked_repair.cpp",
           V2 / "round159/neighborhood.cpp",V2 / "round160/regret.cpp",V2 / "round163/descent.cpp",
           V2 / "round163/exchange.cpp",HERE / "kernel/reuse.cpp"]


def binary(n, road=False):
    name="road" if road else "strict"
    return NATIVE / f"{name}{n}{'.dll' if os.name == 'nt' else '.so'}"


def prepare(n, compiler, road=False):
    target = binary(n,road)
    inputs = [*SOURCES, HERE/"road/run.py", HERE/"road/cap_run.py"] if road else SOURCES
    if target.exists() and target.stat().st_mtime >= max(path.stat().st_mtime for path in inputs):
        return target
    compiler = compiler or shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        raise SystemExit("A C++17 compiler is required. Pass --compiler with the path to g++, clang++ or zig.")
    command = [compiler, "c++"] if Path(compiler).stem=="zig" else [compiler]
    NATIVE.mkdir(exist_ok=True)
    base = trial.replace(SOURCES[0].read_text(encoding="utf-8"), [
                      ("constexpr int customers = 100;",f"constexpr int customers = {n};"),
                      ("101","(customers + 1)")])
    with TemporaryDirectory(dir=NATIVE) as staging:
        src = Path(staging) / "strict.cpp"
        additions = [p.read_text(encoding="utf-8") for p in SOURCES[1:]]
        if road:
            base=road_method.baseline.road_economy(base)
            additions.extend([road_method.capped_source(SOURCES[2].read_text(encoding="utf-8")),
                              road_method.baseline.ROAD_SCORE])
        src.write_text("\n".join([base,*additions]), encoding="utf-8")
        compiled = Path(staging) / target.name
        flags = ["-O3","-std=c++17","-shared"]
        if os.name != "nt":
            flags.append("-fPIC")
        subprocess.run([*command,*flags,str(src),"-o",str(compiled)],check=True)
        compiled.replace(target)
    return target


def load_module(name, file):
    spec = spec_from_file_location(name,file)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def kernel(path, reuse, road=False):
    lib = ctypes.CDLL(str(path.resolve()))
    step = lib.granular_reuse if reuse else lib.granular_step
    step.argtypes = [trial.F64,trial.F64,trial.F64,trial.I32,ctypes.c_int,trial.I32,trial.I32,
                     ctypes.c_double,trial.I32,trial.I64]
    step.restype = None
    repair = lib.repair_exact_cached
    repair.argtypes = [trial.F64,trial.F64,trial.F64,trial.I32,trial.I32,ctypes.c_int,ctypes.c_bool,
                       ctypes.c_double,trial.I32,trial.I64]
    repair.restype = ctypes.c_int
    if road:
        limit=list(repair.argtypes)
        limit.insert(6,ctypes.c_int)
        lib.road_repair_limited.argtypes=limit
        lib.road_repair_limited.restype=ctypes.c_int
        lib.road_route.argtypes=[trial.F64,trial.F64,trial.F64,trial.I32,ctypes.c_int]
        lib.road_route.restype=ctypes.c_double
        return lib
    return SimpleNamespace(granular_step=step,repair_exact_cached=repair)


@contextmanager
def on_cpu(cpu):
    if hasattr(os, "sched_getaffinity"):
        previous = os.sched_getaffinity(0)
        assign = lambda cpus: os.sched_setaffinity(0,cpus)
        compatibility = nullcontext()
    else:
        import psutil
        process = psutil.Process()
        previous = process.cpu_affinity()
        assign = process.cpu_affinity
        compatibility = patch.object(os,"sched_getaffinity",lambda _:set(process.cpu_affinity()),create=True)
    selected = min(previous) if cpu is None else cpu
    if selected not in previous:
        raise ValueError(f"CPU {selected} is outside the current process affinity")
    assign([selected])
    try:
        with compatibility:
            yield
    finally:
        assign(previous)


def solve(row, recipe, seed, adaptive=False, compiler=None, cpu=None):
    op = kernel(prepare(row["N"],compiler), recipe not in ("economic","mixed18"))
    with on_cpu(cpu):
        return run(row,recipe,seed,adaptive,op)


def solve_road(row, minutes_path, seed, compiler, cpu):
    n=row["N"]
    if n not in (100,500,1000) or row.get("K",0)<1:
        raise ValueError("The road instance needs a registered customer count and a positive fleet limit K")
    with np.load(minutes_path) as matrices:
        minutes=np.ascontiguousarray(matrices[row["case"]],dtype=np.float64)
    if minutes.shape!=(n+1,n+1) or not np.isfinite(minutes).all() or (minutes<0).any():
        raise ValueError("Supply a nonnegative directed matrix in minutes including depot 0")
    library=kernel(prepare(n,compiler,road=True),True,road=True)
    trial.sized_evaluator(n)
    with on_cpu(cpu):
        result=road_method.solve(row,minutes,library,seed,60)
    final=result["history"][-1] if result["history"] else None
    result.update(recipe="road_fleet_limit",time_policy="fixed",complete_feasible=bool(final),
                  terminal_U=final["U"] if final else None)
    return result


def run(row, recipe, seed, adaptive, op):
    n = row["N"]
    if n not in (100,500,1000):
        raise ValueError("The registered sizes are 100, 500 and 1000")
    if adaptive and n == 100:
        raise ValueError("Adaptive stopping is registered for 500 and 1000 customers")
    if recipe=="end_split" and n!=100:
        raise ValueError("The last-second exact partition is evaluated for 100 customers")
    raw = {k:row[k] for k in trial.RAW_FIELDS}
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    rule = json.loads((V2 / "round163/adaptive.json").read_text()) if adaptive else None
    cap = rule["hard_cap_s"] if adaptive else 60
    if n != 100:
        combined = load_module("economic_combinations",HERE / "combined/recipe.py")
        groups = load_module("spatial_restarts",HERE / "route_online/run.py")
        with (patch.object(combined,"operators",return_value=(op.granular_step,op.repair_exact_cached)),
              patch.object(combined,"group_choices",return_value=groups.Choice)):
            result = combined.solve(raw,recipe,seed,cap=cap,adaptive=rule)
    elif recipe=="end_split":
        finish=load_module("final_economic_split",HERE/"end_split/finish.py")
        method=finish.solver(finish.load())
        result=method(raw,"dual_economic",seed,cap,op,None)
    elif recipe in ("triple","bearing"):
        portfolio = load_module("hundred_portfolio",HERE / "hundred/run.py")
        result = portfolio.solve(raw,recipe,seed,op)
    elif recipe in ("economic","reuse"):
        result = trial.solve(raw,"dual_economic" if n==100 else "economic",seed,cap,op,None,adaptive=rule)
    else:
        raise ValueError(f"Unsupported method for {n} customers: {recipe}")
    result.update(recipe=recipe,time_policy="adaptive" if adaptive else "fixed")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("instance",type=Path,nargs="?")
    p.add_argument("--case",help="Select a named instance from a panel JSON")
    p.add_argument("--output",type=Path,help="New .json.gz result file")
    p.add_argument("--seed",type=int,default=73981)
    p.add_argument("--cpu",type=int,help="Logical CPU in the current process affinity")
    p.add_argument("--adaptive",action="store_true")
    p.add_argument("--prepare",type=int,nargs="+",choices=(100,500,1000))
    p.add_argument("--prepare-road",type=int,nargs="+",choices=(100,500,1000))
    p.add_argument("--road-minutes",type=Path,help="Directed travel minutes in an NPZ keyed by case; read K from the instance")
    p.add_argument("--compiler",help="Path to an available C++17 compiler")
    p.add_argument("--recipe",choices=("economic","reuse","mixed18","reuse_mixed18","reuse_spatial18","triple","bearing","end_split"))
    args = p.parse_args()
    if args.prepare or args.prepare_road:
        for road, sizes in ((False,args.prepare or []),(True,args.prepare_road or [])):
            for n in sizes:
                print(prepare(n,args.compiler,road),flush=True)
        return
    if not args.instance or not args.output or args.output.exists():
        p.error("Provide an input JSON and a new --output path")
    data = json.loads(args.instance.read_text(encoding="utf-8"))
    rows = data if isinstance(data,list) else [data]
    if args.case:
        rows = [r for r in rows if r["case"]==args.case]
    if len(rows) != 1:
        p.error("Select one projected instance")
    row = rows[0]
    if args.road_minutes:
        if args.recipe or args.adaptive:
            p.error("Use --road-minutes with the fixed 60-second fleet-limited road method")
        result=solve_road(row,args.road_minutes,args.seed,args.compiler,args.cpu)
        method=result["recipe"]
    else:
        method = args.recipe or json.loads((HERE / "fresh/methods.json").read_text())[str(row["N"])]["primary"]
        result = solve(row,method,args.seed,args.adaptive,args.compiler,args.cpu)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    trial.write_result(args.output,result)
    value=result["terminal_U"]
    print(row["case"],method,round(value,4) if value is not None else "NO_FEASIBLE_FLEET",flush=True)


if __name__ == "__main__":
    main()
