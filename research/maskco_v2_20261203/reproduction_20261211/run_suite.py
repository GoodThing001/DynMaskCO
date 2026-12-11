"""Run an isolated functional qualification, with one process per configuration."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from run_case import DEFAULT_CASE, ENGINES, METHODS, RECENT


def wrapper_path(configuration, spec):
    if configuration in ENGINES:
        return spec["engine_python"], spec["engine_overlay"]
    if configuration in RECENT:
        return spec["recent_python"], spec["primary_overlay"]
    return spec["primary_python"], spec["primary_overlay"]


def environment(interpreter, overlay, home):
    return {
        "PATH": f"{Path(interpreter).parent}:/usr/bin:/bin",
        "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": str(home),
        "PYTHONPATH": str(overlay), "PYTHONNOUSERSITE": "1", "CUDA_VISIBLE_DEVICES": "",
        "JAX_PLATFORMS": "cpu", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1", "NUMBA_NUM_THREADS": "1",
    }


def isolated_venv(base, target):
    target = Path(target).resolve()
    subprocess.run([base, "-B", "-m", "venv", "--without-pip", str(target)], check=True)
    py = target / "bin/python"
    probe = "import sysconfig; print(sysconfig.get_path('purelib'))"
    source = Path(subprocess.check_output([base, "-s", "-c", probe], text=True).strip())
    dest = Path(subprocess.check_output([py, "-s", "-c", probe], text=True).strip())
    for item in source.iterdir():
        if item.suffix in (".pth", ".egg-link") or item.name in ("sitecustomize.py", "usercustomize.py"):
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, copy_function=os.link, symlinks=True)
        else:
            os.link(item, dest / item.name, follow_symlinks=False)
    return str(py)


def invoke(root, spec, cpus, output, cases):
    pending = {cpu: cases[i::len(cpus)] for i, cpu in enumerate(cpus)}
    runner = Path(__file__).with_name("run_case.py")
    home = output / "home"
    home.mkdir(exist_ok=True)

    def lane(cpu):
        for i, (method, fixture, cap, branch) in pending[cpu]:
            name = f'{i:02d}_{method.replace(" ", "_")}'
            log, receipt = output / (name + ".log"), output / (name + ".json.gz")
            trace = output / (name + ".inputs.json")
            interpreter, overlay = wrapper_path(method, spec)
            cmd = ["timeout", "-k", "3", "145", "taskset", "-c", str(cpu),
                   interpreter, "-s", "-B", str(runner), str(root), method, fixture, str(cap), str(receipt),
                   "--branch", branch, "--inputs-trace", str(trace)]
            env = environment(interpreter, overlay, home)
            if "forbid_original" in spec:
                env.update(MASKCO_ORIGINAL_PROJECT=spec["forbid_original"],
                           MASKCO_ALLOWED_PROJECTS=json.dumps([spec["allow_bundle"], spec["allow_work"], str(output)]))
            start = time.monotonic()
            with log.open("x", encoding="utf-8") as stream:
                done = subprocess.run(cmd, env=env, cwd=output,
                                      stdout=stream, stderr=subprocess.STDOUT)
            status_file = receipt.with_suffix(".summary.json")
            status = json.loads(status_file.read_text(encoding="utf-8")) if status_file.is_file() else {
                "status": "TIMEOUT" if done.returncode == 124 else "FAILED", "arm": method, "case": fixture,
                "branch": branch,
            }
            status.update(exit_code=done.returncode, process_seconds=round(time.monotonic() - start, 3),
                          core=cpu, log=log.name, receipt=receipt.name if receipt.is_file() else None)
            (output / (name + ".result.json")).write_text(json.dumps(status, indent=2), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        tuple(pool.map(lane, cpus))
    results = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(output.glob("*.result.json"))]
    counts = Counter(r["status"] for r in results)
    accepted = sum(r["exit_code"] == 0 and r["status"] in ("FEASIBLE", "CERTIFIED_INFEASIBLE") for r in results)
    state = dict(expected=len(cases), accepted=accepted, statuses=dict(counts))
    (output / "suite.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps(state), flush=True)
    return accepted == len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cpus", required=True)
    parser.add_argument("--case", default=DEFAULT_CASE)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS)
    parser.add_argument("--branch", choices=("auto", "road", "extended", "legacy", "primary", "engine"), default="auto")
    parser.add_argument("--isolated", action="store_true", help="Clone registered package files into separate venvs")
    args = parser.parse_args()
    spec = json.loads(args.config.read_text(encoding="utf-8"))
    root, output = args.root.resolve(), args.output.resolve()
    for k in spec:
        spec[k] = str((args.config.resolve().parent / spec[k]).resolve()) if not Path(spec[k]).is_absolute() else spec[k]
    output.mkdir()
    if args.isolated:
        primary = isolated_venv(spec["primary_python"], output / "env310")
        recent = isolated_venv(spec["recent_python"], output / "env311")
        spec.update(primary_python=primary, recent_python=recent, engine_python=recent)
        for field in ("primary_overlay", "engine_overlay"):
            target = output / field
            shutil.copytree(spec[field], target, symlinks=True, copy_function=os.link)
            spec[field] = str(target)
    cpus = list(map(int, args.cpus.split(",")))
    if not set(cpus).issubset(os.sched_getaffinity(0)):
        raise ValueError("Requested CPU is unavailable")
    test_cases = [(m, args.case, args.seconds, args.branch) for m in args.methods]
    (output / "configuration.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    if not invoke(root, spec, cpus, output, list(enumerate(test_cases, 1))):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
