"""Qualify three arms, execute the fixed matrix once, then independently audit it."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def resources(cpus):
    import psutil
    values = psutil.cpu_percent(interval=2, percpu=True)
    chosen = []
    for cpu in cpus:
        path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list")
        siblings = []
        for part in path.read_text().strip().split(","):
            if "-" in part:
                low, high = map(int, part.split("-"))
                siblings.extend(range(low, high + 1))
            else:
                siblings.append(int(part))
        chosen.append(dict(cpu=cpu, siblings=siblings, maximum_load=max(values[i] for i in siblings)))
    return dict(cpus=chosen, available_ram_GiB=psutil.virtual_memory().available / 2**30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    import os
    write(args.root / "chain_state.json", dict(state="functional_qualification", pid=os.getpid()))
    smoke = [sys.executable, "-B", str(args.bundle / "v1_v2_matched.py"), "--case", plan["blocks"][0]["case"],
             "--seed", "72319", "--cpu", str(plan["cpus"][0]), "--smoke", "--output", str(args.root / "smoke03")]
    with (args.root / "smoke03.log").open("w") as log:
        code = subprocess.run(smoke, stdout=log, stderr=subprocess.STDOUT).returncode
    if code:
        write(args.root / "chain_state.json", dict(state="FAILED_QUALIFICATION", exit_code=code))
        raise SystemExit(code)
    complete = json.loads((args.root / "smoke03/complete.json").read_text())
    split = json.loads((args.root / "smoke03/native_split_qualification.json").read_text())
    if complete["endpoints"] != 3 or split["status"] != "PASS":
        raise ValueError("Three-arm and native Split functional qualification required")
    began = perf_counter()
    while True:
        sample = resources(plan["cpus"])
        sample["wait_s"] = perf_counter() - began
        write(args.root / "batch_resource_admission.json", sample)
        if sample["available_ram_GiB"] >= 4 and all(row["maximum_load"] < 40 for row in sample["cpus"]):
            break
        write(args.root / "chain_state.json", dict(state="WAITING_RESOURCE", wait_s=sample["wait_s"]))
        if sample["wait_s"] > 21600:
            write(args.root / "chain_state.json", dict(state="WAITING_RESOURCE_LIMIT", wait_s=sample["wait_s"]))
            raise SystemExit(2)
        sleep(60)
    write(args.root / "chain_state.json", dict(state="RUNNING_90_ENDPOINTS", pid=os.getpid()))
    command = [sys.executable, "-B", str(args.bundle / "linux_batch.py"), "--bundle", str(args.bundle),
               "--plan", str(args.plan), "--output", str(args.root / "matched90")]
    with (args.root / "batch.log").open("w") as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    if code:
        write(args.root / "chain_state.json", dict(state="FAILED_COMPUTE", exit_code=code))
        raise SystemExit(code)
    write(args.root / "chain_state.json", dict(state="AUDITING_90_ENDPOINTS", pid=os.getpid()))
    command = [sys.executable, "-B", str(args.bundle / "audit_linux.py"), "--bundle", str(args.bundle),
               "--input", str(args.root / "matched90"), "--output", str(args.root / "independent_audit.json")]
    with (args.root / "audit.log").open("w") as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    write(args.root / "chain_state.json", dict(state="COMPLETE" if code == 0 else "FAILED_AUDIT", exit_code=code))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
