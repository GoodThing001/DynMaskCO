"""Execute the bounded ALNS implementation and acceptance-schedule development."""
import datetime as dt
import json
import shlex
import sys
from statistics import mean

from p8_remote import TARGET, ENV, HERE
from p7_remote import PYTHON
from probe_remote import PROBE, connect, remote_exec, remote_python

NAME = "p7_native_dev03"
FOLDER = TARGET+"/"+NAME
SESSION = "maskco_p7_native_dev03_20261128"
ARMS = ("python", "native_098", "native_0995", "native_09995")
SEEDS = (68311, 68312)


def start(client, sftp):
    resources = json.loads(remote_python(client, PROBE))
    cores = [c for c in resources["eligible_cores"] if c >= 19][:6]
    if len(cores) != 6 or resources["ram_gib"] < 10 or resources["disk_gib"] < 1:
        raise RuntimeError("Six available physical cores, 10 GiB RAM and 1 GiB disk required")
    local = HERE/NAME
    local.mkdir()
    sftp.mkdir(FOLDER)
    plan = dict(status="REGISTERED", batch=NAME, created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                cores=cores, expected_endpoints=48, seconds=30, seeds=SEEDS, arms=ARMS,
                resources=resources, remote=FOLDER, tmux=SESSION)
    (local/"plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    for name in ("p7_native.py", "PROTOCOL.md"):
        sftp.put(str(HERE/name), FOLDER+"/"+name)
    sftp.put(str(HERE/"p7_dev01/tuned.json"), FOLDER+"/tuned.json")
    sftp.put(str(local/"plan.json"), FOLDER+"/plan.json")
    job = ["#!/bin/bash", f"cd {shlex.quote(FOLDER)} || exit 1",
           f"taskset -c {cores[0]} env {ENV} {PYTHON} -B p7_native.py stage > stage.log 2>&1",
           "code=$?", "echo $code > stage.exit", "test $code -eq 0 || exit $code", "pids=()"]
    for index, core in enumerate(cores):
        job += [f"(timeout 900s taskset -c {core} env {ENV} {PYTHON} -B p7_native.py {index} > {index}.log 2>&1; echo $? > {index}.exit) &",
                "pids+=($!)"]
    job += ['for pid in "${pids[@]}"; do wait "$pid"; done', "code=0",
            "for i in 0 1 2 3 4 5; do test \"$(cat \"$i.exit\")\" -eq 0 || code=1; done",
            "echo $code > batch.exit", "exit $code"]
    (local/"job.sh").write_bytes(("\n".join(job)+"\n").encode("utf8"))
    sftp.put(str(local/"job.sh"), FOLDER+"/job.sh")
    remote_exec(client, f"bash -n {shlex.quote(FOLDER+'/job.sh')}")
    remote_exec(client, f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/job.sh')}")
    plan["status"] = "STARTED"
    (local/"plan.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    sftp.put(str(local/"plan.json"), FOLDER+"/plan.json")
    print(json.dumps({k: plan[k] for k in ("status", "batch", "cores", "expected_endpoints", "remote", "tmux")}, indent=2))


def recover(sftp):
    local = HERE/NAME
    names = sftp.listdir(FOLDER)
    for name in names:
        if name.endswith((".json", ".log", ".exit")):
            sftp.get(FOLDER+"/"+name, str(local/name))
    result = dict(batch=NAME, expected=48,
                  endpoints=sum(n[0].isdigit() and n.endswith(".json") for n in names),
                  admissions=sum(n.startswith("admission_") for n in names),
                  exits={p.name: int(p.read_text()) for p in local.glob("*.exit")},
                  checked_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (local/"status.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


def decide():
    local = HERE/NAME
    if int((local/"batch.exit").read_text()) != 0:
        raise ValueError("Development batch incomplete")
    cases = json.loads((local/"tuned.json").read_text())["cases"]
    paired = {arm: [] for arm in ARMS[1:]}
    for index, case in enumerate(cases):
        admission = json.loads((local/f"admission_{index}.json").read_text())
        if not admission["passed"] or int((local/f"{index}.exit").read_text()) != 0:
            raise ValueError("Failed native insertion admission")
        for seed in SEEDS:
            data = {arm: json.loads((local/f"{index}_{seed}_{arm}.json").read_text()) for arm in ARMS}
            first = data["python"]
            for arm, row in data.items():
                if (row["case"], row["seed"], row["arm"]) != (case, seed, arm):
                    raise ValueError("Unexpected development endpoint")
                if not row["endpoint"]["independently_audited"] or row["initial_routes"] != first["initial_routes"]:
                    raise ValueError("Audit or common initializer mismatch")
                if arm != "python":
                    paired[arm].append(dict(case=case, seed=seed, group="RC" if case.startswith("rc") else "R",
                                            delta_U=row["U"]-first["U"], iterations=row["iterations"],
                                            reference_iterations=first["iterations"]))
    contrasts = {}
    for arm, data in paired.items():
        means = {g: mean(r["delta_U"] for r in data if r["group"] == g) for g in ("R", "RC")}
        contrasts[arm] = dict(**means, macro_U=mean(means.values()), wins=sum(r["delta_U"] > 1e-7 for r in data),
                              mean_iterations=mean(r["iterations"] for r in data),
                              mean_python_iterations=mean(r["reference_iterations"] for r in data))
    best = max(ARMS[1:], key=lambda arm: contrasts[arm]["macro_U"])
    accepted = contrasts[best]["macro_U"] > 0 and min(contrasts[best][g] for g in ("R", "RC")) >= 0
    decision = dict(status="LOCK_FOR_EXTERNAL_COMPARISON" if accepted else "STOP_NATIVE_RECIPE",
                    selected=best if accepted else None, best_development_arm=best, contrasts=contrasts,
                    remove_count=10, cases=cases, seeds=SEEDS, endpoints=48,
                    scope="fold0 train, two R/RC geometries", pairs=paired)
    (local/"decision.json").write_text(json.dumps(decision, indent=2), encoding="utf8")
    lines = ["# P7 完整经济目标 ALNS 原生插位开发", "", "六训练案例、两个搜索种子、四臂，共 48 个 30 秒端点完成。",
             "120 组完整插位候选及 24 组贪心／regret 修复对照通过严格评价，最终端点均独立复算。", "",
             "| 原生 ALNS 冷却系数 | R ΔU | RC ΔU | 两几何等权 ΔU | 优于 Python 配对 | 原生平均迭代 | Python 平均迭代 |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for arm in ARMS[1:]:
        r = contrasts[arm]
        lines.append(f"| {arm} | {r['R']:+.3f} | {r['RC']:+.3f} | {r['macro_U']:+.3f} | {r['wins']}/12 | {r['mean_iterations']:.1f} | {r['mean_python_iterations']:.1f} |")
    lines += ["", f"登记门槛判定：{decision['status']}；开发最优配方为 {best}。", "",
              "原生实现对全部容量许可插位和单客路线计算完整冷链边际净效益，保留原 ALNS 随机／相关／最差移除、"
              "贪心／regret-2、轮盘权重及退火接受。三种冷却率在相同训练预算下预先登记，外部比较前锁定配方。", "",
              "本批属于两套已见 R/RC 训练几何开发，六案例不作六个独立空间；不能替代外部配对比较。"]
    (local/"RESULTS.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    print(json.dumps({k: decision[k] for k in ("status", "selected", "contrasts")}, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "decide":
        decide()
    else:
        with connect() as client, client.open_sftp() as sftp:
            start(client, sftp) if sys.argv[1] == "start" else recover(sftp)
