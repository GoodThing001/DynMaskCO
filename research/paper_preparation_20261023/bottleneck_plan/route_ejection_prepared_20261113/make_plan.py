"""Prepare a bounded research proposal from archived metadata; no solver calls."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SOURCE = BASE / "fragment_reloc_20261112" / "autonomous_execution" / "dev03"
TOKEN = "APPROVE_ROUTE_EJECTION_20261113"
ARMS = ("OFS_C", "TAIL_LABELLED", "E0", "EJECTION", "ALNS")
KEYS = ("prep_strict", "core_strict", "post_closing_strict", "independent", "forward_attempts")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def sum_pools(rows):
    out = {k: sum(r.get(k, 0) for r in rows) for k in KEYS}
    out["total_route_request_pools"] = sum(out[k] for k in KEYS[:-1])
    return out


def online_pools(blocks, old):
    mapped = dict(zip(ARMS, ("OFS_C", "TAIL_LABELLED", "TAIL_ABLATION", "TAIL_CANDIDATE", "ALNS")))
    cells = {a: dict(old["cell_limits"][b]) for a, b in mapped.items()}
    posts = {a: dict(old["post_limits"][b]) for a, b in mapped.items()}
    for arm in ("E0", "EJECTION"):
        cells[arm]["core_strict"] = 15_600_000
    load = dict(prep_strict=20_000, independent=2_000, forward_attempts=2)
    pools = sum_pools([load] + [r for _ in range(blocks) for a in ARMS for r in (cells[a], posts[a])])
    pools["native_prefixes"] = blocks * 3 * 500_000
    return dict(cell_limits=cells, post_limits=posts, load_limits=load, pools=pools)


def main():
    old = read(SOURCE / "plan.json")
    sources = [c for c in old["cells"] if c["arm"] == "TAIL_LABELLED"]
    assert len(sources) == 71
    assert Counter(c["geometry"] for c in sources)["R"] == 23
    assert Counter(c["geometry"] for c in sources)["RC"] == 15
    probe = []
    for i, cell in enumerate(sources):
        path = SOURCE / "recovered" / "outputs" / "cells" / cell["id"] / "terminal.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            terminal = json.load(stream)
        remaining = max(0.0, min(5.0, 60.0 - terminal["timing"]["search_finished_s"]))
        variants = ("E0", "E1", "E2")
        for variant in variants[i % 3:] + variants[:i % 3]:
            probe.append(dict(id=f"RE_A_{cell['id']}_{variant}", case=cell["case"],
                              geometry=cell["geometry"], block_seed=cell["block_seed"],
                              variant=variant, source_cell=cell["id"], source_terminal=str(path),
                              replay_seconds=remaining, outer_seconds=10))
    write_csv("matrix_probe.csv", probe)
    cases = {}
    for cell in sources:
        cases.setdefault(cell["case"], dict(case=cell["case"], geometry=cell["geometry"],
                                           role=cell["role"]))
    confirm_cases = [dict(case=f"xtw_n{n}_p100", geometry=f"XTW-n{n}", role="confirmation")
                     for n in (153, 157, 162, 167, 172, 176, 181, 186, 190, 195)]
    matrices = {}
    for phase, items, seeds in (("dev", list(cases.values()), (12000, 12001, 12002)),
                                ("confirm", confirm_cases, tuple(range(12100, 12105)))):
        rows = []
        for i, case in enumerate(items):
            roots = seeds[:1] if case["geometry"] in ("R", "RC") else seeds
            for j, seed in enumerate(roots):
                offset = (i + j) % len(ARMS)
                for arm in ARMS[offset:] + ARMS[:offset]:
                    rows.append(dict(id=f"RE_{phase}_{case['case']}_{seed}_{arm}", **case,
                                     block_seed=seed, search_seed=seed * 10, arm=arm,
                                     seconds=60, outer_seconds=68))
        matrices[phase] = rows
        write_csv(f"matrix_{phase}.csv", rows)
    assert len(probe) == 213 and len(matrices["dev"]) == 355 and len(matrices["confirm"]) == 250
    probe_cell = dict(core_strict=200_000, post_closing_strict=100, independent=300, forward_attempts=0)
    probe_post = dict(post_closing_strict=300, independent=300, forward_attempts=0)
    probe_load = dict(prep_strict=20_000, independent=2_000, forward_attempts=0)
    probe_pools = sum_pools([probe_load] + [r for _ in probe for r in (probe_cell, probe_post)])
    probe_pools["native_prefixes"] = 0
    dev = online_pools(71, old)
    confirm = online_pools(50, old)
    stages = {
        "preparation": dict(wall_s=7200, numerical_launches=0),
        "probe": dict(wall_s=3600, cells=213, worker_s=2730, shell_s=2790,
                      allocation=dict(qualification=300, admission=300, cells=2130, post=300,
                                      shell_margin=60, recovery=300, observation_and_report=210),
                      cell_limits=probe_cell, post_limits=probe_post, load_limits=probe_load,
                      pools=probe_pools, frozen_weight_loads=0),
        "dev": dict(wall_s=29400, cells=355, worker_s=26540, shell_s=26600,
                    allocation=dict(qualification=600, admission=600, cells=24140, post=1800,
                                    shell_margin=60, recovery=1800, observation_and_report=400),
                    frozen_weight_loads=1, **dev),
        "confirm": dict(wall_s=21600, cells=250, worker_s=18800, shell_s=18860,
                        allocation=dict(qualification=600, admission=600, cells=17000, post=1200,
                                        shell_margin=60, recovery=1800, observation_and_report=340),
                        frozen_weight_loads=1, **confirm),
        "final_close": dict(wall_s=200, numerical_launches=0),
    }
    for s in stages.values():
        if "allocation" in s:
            assert sum(s["allocation"].values()) == s["wall_s"]
    total = sum_pools([stages[s]["pools"] for s in ("probe", "dev", "confirm")])
    total["native_prefixes"] = dev["pools"]["native_prefixes"] + confirm["pools"]["native_prefixes"]
    assert sum(s["wall_s"] for s in stages.values()) == 62000
    assert total["total_route_request_pools"] == 9_341_595_900
    request = dict(status="PENDING_APPROVAL", campaign="ROUTE_EJECTION_20261113", approval_token=TOKEN,
                   runtime_status="NOT_IMPLEMENTED", accounting_start="after explicit approval; excludes this read-only proposal",
                   proposal_preparation_actual_s="UNKNOWN", wall_s=62000, stages=stages,
                   maximum_worker_submissions=3, maximum_frozen_weight_loads=2, training_runs=0,
                   diagnostic_variants=["E0", "E1", "E2"], scientific_candidates=["E1", "E2"],
                   maximum_selected_online_versions=1, maximum_replay_starts=213,
                   maximum_online_search_starts=605, maximum_combined_starts=818,
                   numerical_retries=0, request_pools=total,
                   artificial_native_qualification=dict(calls=8, prefix_attempts=40000),
                   resource=dict(server="5090 Linux", gpu_preference=1, cpu_preference=0, cpu_threads=1,
                                 minimum_vram_mib=5120, minimum_ram_gib=6, minimum_disk_gib=4,
                                 shared_gpu=True, separate_cache_per_arm=True),
                   frozen_checkpoint="f0_r0 / seed2000 / final1440",
                   activation_requires=["explicit user approval", "complete runtime and meaningful artificial acceptance",
                                        "all stage parent and child budgets bound", "server qualification"])
    (HERE / "budget_request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(status="PLAN_ARITHMETIC_PASS", wall_s=request["wall_s"],
                         replay_starts=len(probe), online_starts=sum(map(len, matrices.values())),
                         request_pools=total, runtime=request["runtime_status"],
                         approval=request["status"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
