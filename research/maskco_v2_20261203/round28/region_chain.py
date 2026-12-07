"""Run the fixed native-loop eligibility-rule pilot after functional qualification."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def run(command, log):
    with log.open("w", encoding="utf-8") as stream:
        return subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode


def worker(blocks, bundle, output):
    for block in blocks:
        case, cpu = block["case"], block["cpu"]
        command = [sys.executable, "-B", str(bundle / "region_worker.py"), "--case", case, "--seed", "72319",
                   "--cpu", str(cpu), "--output", str(output / case)]
        code = run(command, output / f"{case}.log")
        (output / f"{case}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Native economic pilot failed at {case}; no retry")
        print("Completed", case, "cpu", cpu, flush=True)


def admission(cpus):
    import psutil
    load = psutil.cpu_percent(interval=2, percpu=True)
    rows = []
    for cpu in cpus:
        directory = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        siblings = list(map(int, (directory / "thread_siblings_list").read_text().strip().split(",")))
        rows.append(dict(cpu=cpu, siblings=siblings, max_load=max(load[i] for i in siblings)))
    return dict(cores=rows, available_ram_GiB=psutil.virtual_memory().available / 2**30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root, bundle = args.root, args.bundle
    plan = read(root / "plan.json")
    write(root / "state.json", dict(state="FUNCTIONAL_4_ARMS", pid=os.getpid()))
    smoke = root / "smoke01"
    command = [sys.executable, "-B", str(bundle / "region_worker.py"), "--case", plan["blocks"][0]["case"],
               "--seed", "72319", "--cpu", str(plan["cpus"][0]), "--smoke", "--output", str(smoke)]
    code = run(command, root / "smoke01.log")
    if code == 0:
        command = [sys.executable, "-B", str(bundle / "audit_regions.py"), "--bundle", str(bundle),
                   "--input", str(smoke), "--smoke", "--output", str(root / "smoke_audit.json")]
        code = run(command, root / "smoke_audit.log")
    if code:
        write(root / "state.json", dict(state="FAILED_FUNCTIONAL", exit_code=code))
        raise SystemExit(code)
    waited = perf_counter()
    while True:
        sample = admission(plan["cpus"])
        sample["wait_s"] = perf_counter() - waited
        write(root / "resource_admission.json", sample)
        if sample["available_ram_GiB"] > 4 and all(r["max_load"] < 40 for r in sample["cores"]):
            break
        write(root / "state.json", dict(state="WAITING_RESOURCE", wait_s=sample["wait_s"]))
        if sample["wait_s"] > 21600:
            write(root / "state.json", dict(state="RESOURCE_WAIT_LIMIT", wait_s=sample["wait_s"]))
            raise SystemExit(2)
        sleep(60)
    output = root / "pilot16"
    output.mkdir(exist_ok=False)
    write(output / "plan.json", plan)
    write(root / "state.json", dict(state="RUNNING_16_ENDPOINTS", pid=os.getpid()))
    started = perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, [r for r in plan["blocks"] if r["cpu"] == cpu], bundle, output)
                       for cpu in plan["cpus"]]
            for future in futures:
                future.result()
    except Exception:
        write(root / "state.json", dict(state="FAILED_COMPUTE"))
        raise
    write(output / "complete.json", dict(status="COMPLETE", blocks=4, endpoints=16, elapsed_s=perf_counter() - started))
    write(root / "state.json", dict(state="AUDITING_16_ENDPOINTS", pid=os.getpid()))
    command = [sys.executable, "-B", str(bundle / "audit_regions.py"), "--bundle", str(bundle),
               "--input", str(output), "--output", str(root / "independent_audit.json")]
    code = run(command, root / "audit.log")
    write(root / "state.json", dict(state="COMPLETE" if code == 0 else "FAILED_AUDIT", exit_code=code))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
