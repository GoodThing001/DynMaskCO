"""One-shot offline merge screen using the archived B 60-second incumbents."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import cache
import hashlib
import csv
import gzip
import importlib.util
import itertools
import json
import math
from pathlib import Path
import statistics
import sys
import time
import traceback

OUT = Path(__file__).resolve().parent
EXT = Path("C-VRP_Cold-chainVehicleRoutingProblem")
ARCHIVE = Path("_es01/recovered")
ORIGIN = EXT / "results/static_delivery/economic_split_campaign_20261031/attempt01"
CONFIG = "configs/static_delivery/publication_model_v1.json"
FOLDS = "results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json"
EPS = 1e-7
ARMS = ("B0", "CAT", "INT")
AMOUNTS = ("net_benefit_U", "quality_loss_value_U", "distance_km", "refrigeration_cost_U", "used_vehicles")
METRICS = (*AMOUNTS, "distance_cost_U")
LIMITS = dict(sources=76, candidate_requests=42560, strict=70000, independent=25000, total=95000)
NO_NUMERICAL_OTHER = dict(forwards=0, weight_loads=0, training=0, online_search=0, server_connections=0)
DEPENDENCIES = (
    "scripts/static_profit/profit_core.py",
    "scripts/static_profit/experiment_scope.py",
    "comparisons/static_coldchain/adapters/publication_model_v1.py",
    "comparisons/static_coldchain/adapters/publication_model_v1_strict.py",
    "tools/preflight_publication_model_v1.py",
    CONFIG,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc():
    return datetime.now(timezone.utc)


def read(path):
    op = gzip.open if path.suffix == ".gz" else Path.open
    with op(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def save(name, value):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def emit(stream, value):
    stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")


def entries(path):
    op = gzip.open if path.suffix == ".gz" else Path.open
    with op(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def check_coverage(routes, customers=100):
    flat = [node for route in routes for node in route]
    require(routes and all(routes) and len(routes) <= customers and
            all(type(node) is int for node in flat) and sorted(flat) == list(range(1, customers + 1)),
            "invalid full-solution coverage")


def as_routes(value):
    return tuple(tuple(route) for route in value)


def finite_close(left, right):
    return math.isfinite(left) and math.isfinite(right) and abs(left - right) <= EPS


def check_amounts(left, right, context):
    for field in AMOUNTS:
        require(finite_close(left[field], right[field]), f"{context}: {field} mismatch")
    require(left["used_vehicles"] == right["used_vehicles"], f"{context}: vehicle mismatch")


def lock_sources():
    matrix = read(ORIGIN / "execution.json")["matrices"]["A"]
    rows = [r for r in matrix if r["arm"] == "B" and r["fold"] == 0 and
            r["role"] == "train" and r["search_seed"] in (7200, 7201)]
    train = read(EXT / FOLDS)["folds"][0]["train"]
    expected = {(case, seed) for case in train for seed in (7200, 7201)}
    require(len(rows) == 76 and len({r["id"] for r in rows}) == 76 and
            {(r["case"], r["search_seed"]) for r in rows} == expected, "matrix coverage")
    require(Counter(r["geometry"] for r in rows) == {"R": 46, "RC": 30}, "geometry coverage")
    for name in DEPENDENCIES:
        require((EXT / name).read_bytes() == (ARCHIVE / "source" / EXT / name).read_bytes(),
                f"frozen dependency mismatch: {name}")
    summaries = {row["id"]: row for row in read(ARCHIVE / "outputs/A_summaries.json")}
    config = read(EXT / CONFIG)
    source_root = EXT / config["dataset"]["root"]
    model_id = hashlib.sha256((EXT / CONFIG).read_bytes()).hexdigest()
    instance_ids = {case: hashlib.sha256((source_root / f"{case}.txt").read_bytes()).hexdigest() for case in train}
    locked = []
    with (OUT / "source_checks.jsonl").open("x", encoding="utf-8") as log:
        for row in rows:
            cell_id = row["id"]
            try:
                source = lock_endpoint(row, summaries[cell_id])
                require(source["task"]["source_sha256"] == instance_ids[row["case"]] and
                        source["task"]["model_sha256"] == model_id, f"{cell_id}: source/config bytes")
                locked.append(source)
            except Exception as error:
                emit(log, dict(id=cell_id, status="UNKNOWN", error=str(error)))
                raise
            emit(log, dict(id=cell_id, status="PASS", historical_state=locked[-1]["historical_audit_state"]))
            log.flush()
    return locked


def lock_endpoint(row, summary):
    cell_id = row["id"]
    folder = ARCHIVE / "outputs/cells" / cell_id
    path = folder / "terminal.json.gz"
    term = read(path)
    task = term["task"]
    condition = dict(profile="main_Product1", minimum_quality=0.8, value_multiplier=1.0)
    require(read(folder / "identity.json") == row and
            cell_id == f"A_{row['case']}_{row['search_seed']}_B_r0" and
            row["stage"] == "A" and row["historical_role"] == "fold_train" and
            row["checkpoint_id"] == "f0_r0" and row["online_seconds"] == 60 and
            row["geometry"] == ("RC" if row["case"].startswith("rc") else "R") and
            all(row[key] == value for key, value in condition.items()) and
            task["condition"] == condition and task["geometry_sha256"] == row["geometry_id"] and
            all(task[key] == row[key] for key in ("case", "fold", "role")) and
            term["role"] == "train" and term["formal_experiment"] is False and
            term["method"] == term["research_arm"] == "B" and
            term["removal_stream"]["seed"] == row["search_seed"], f"{cell_id}: source identity")
    require(term["status"] == "BUDGET_EXHAUSTED" and term["failure"] is None and
            term["timing"]["budget_s"] == 60 and term["selected_incumbent_in_budget"] is True and
            summary["status"] == "COMPLETE" and summary["audit_complete"] is True and
            summary["credited_seconds"] == 60 and summary["accepted_after_deadline"] == 0,
            f"{cell_id}: historical completion")
    endpoint = term["anytime"]["60"]
    inc = endpoint["incumbent"]
    require(endpoint["status"] == "VALID" and inc in term["history"] and
            0 <= inc["elapsed_s"] <= 60 and inc["score"]["independently_audited"] is True,
            f"{cell_id}: 60-second incumbent identity")
    routes = as_routes(inc["routes"])
    check_coverage(routes)
    # Historical audit numbers first appearances of unique history routes, in order.
    state_number = list(dict.fromkeys(as_routes(h["routes"]) for h in term["history"])).index(routes)
    audit_path = ARCHIVE / "outputs/audit" / f"{cell_id}.jsonl.gz"
    proof = [r for r in entries(audit_path) if r["tag"]["state"] == state_number]
    require([r["route"] for r in proof] == inc["routes"] and
            all(r["tag"] == dict(cell=cell_id, state=state_number, route=i) and
                0 <= r["max_absolute_error"] <= EPS for i, r in enumerate(proof)),
            f"{cell_id}: original independent route proof")
    check_amounts(inc["score"], audit_totals(proof), f"{cell_id}: original audited amounts")
    return dict(cell=row, terminal=str(path), historical_audit=str(audit_path),
                historical_audit_state=state_number, task=task, incumbent=inc)


def route_distance(route, distance):
    return math.fsum(distance[a][b] for a, b in zip((0,) + route, route + (0,)))


def shortest_interleave(a, b, distance):
    @cache
    def suffix(i, j, last):
        if i == len(a) and j == len(b):
            return distance[last][0]
        options = []
        if i < len(a):
            options.append(distance[last][a[i]] + suffix(i + 1, j, a[i]))
        if j < len(b):
            options.append(distance[last][b[j]] + suffix(i, j + 1, b[j]))
        return min(options)
    result = suffix(0, 0, 0)
    suffix.cache_clear()
    return result


def interleaves(a, b):
    for positions in itertools.combinations(range(len(a) + len(b)), len(a)):
        left, right = iter(a), iter(b)
        chosen = set(positions)
        yield tuple(next(left) if i in chosen else next(right) for i in range(len(a) + len(b)))


def select_pairs(routes, demands, capacity, distance, guard):
    canonical = sorted(routes)
    load = {r: math.fsum(demands[i] for i in r) for r in canonical}
    round_trip = {r: route_distance(r, distance) for r in canonical}
    pairs = []
    for a, b in itertools.combinations(canonical, 2):
        guard()
        total_load = load[a] + load[b]
        if len(a) + len(b) <= 8 and total_load <= capacity + EPS:
            old = round_trip[a] + round_trip[b]
            shortest = shortest_interleave(a, b, distance)
            pairs.append((old - shortest, a, b, total_load, old, shortest))
    pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
    return pairs[:8], len(pairs)


def audit_totals(records):
    return dict(net_benefit_U=math.fsum(r["net_benefit"] for r in records),
                quality_loss_value_U=math.fsum(r["quality_loss_value"] for r in records),
                distance_km=math.fsum(r["distance"] for r in records),
                refrigeration_cost_U=math.fsum(r["refrigeration_cost"] for r in records),
                used_vehicles=len(records))


class Ledger:
    def __init__(self, deadline):
        self.deadline = deadline
        self.count = Counter()
        self.timing_s = Counter()

    def delta(self, before):
        keys = ("strict", "independent", "candidate_requests", "cache_hit", "cache_miss",
                "independent_route_recomputations")
        return {key: self.count[key] - before[key] for key in keys}

    def check(self):
        if time.perf_counter() >= self.deadline:
            raise TimeoutError("offline wall limit")

    def charge(self, pool, candidate=False):
        self.check()
        c = self.count
        if c[pool] >= LIMITS[pool] or c["strict"] + c["independent"] >= LIMITS["total"]:
            raise RuntimeError(f"request limit: {pool}")
        if candidate and c["candidate_requests"] >= LIMITS["candidate_requests"]:
            raise RuntimeError("candidate request limit")
        c[pool] += 1
        if candidate:
            c["candidate_requests"] += 1

    @contextmanager
    def timing(self, name):
        started = time.perf_counter()
        try:
            yield
        finally:
            self.timing_s[name] += time.perf_counter() - started


class AuditMeter:
    def __init__(self, ledger):
        self.ledger = ledger
        self.count = ledger.count
        self.timing = ledger.timing

    def request(self, name):
        require(name == "route_requests", "independent audit request type")
        self.ledger.charge("independent")


def route_amounts(value, distance_rate):
    return dict(net_benefit_U=value.net_benefit, quality_loss_value_U=value.quality_loss_value,
                distance_km=value.distance, distance_cost_U=value.distance * distance_rate,
                refrigeration_cost_U=value.refrigeration_cost, used_vehicles=1)


def merged_routes(source, a, b, merged):
    first = min(source.index(a), source.index(b))
    return source[:first] + (merged,) + tuple(r for r in source[first:] if r not in (a, b))


def evaluate_source(task, source, ledger, logs, independent_route):
    cell_id = source["cell"]["id"]
    incumbent = source["incumbent"]
    routes = as_routes(incumbent["routes"])
    check_coverage(routes)
    require(task.identity() == source["task"], f"{cell_id}: frozen task identity")
    cached_route = task.route
    scores = {}
    distance_rate = task.c["money"]["distance_U_per_km"]

    def strict(route, candidate=False):
        ledger.charge("strict", candidate)
        before = cached_route.cache_info()
        try:
            with ledger.timing("strict_route"):
                result = cached_route(route)
            scores[route] = result
            return result
        finally:
            after = cached_route.cache_info()
            ledger.count["cache_hit"] += after.hits - before.hits
            ledger.count["cache_miss"] += after.misses - before.misses

    task.route = strict
    audit_meter = AuditMeter(ledger)

    def complete(arm, state_routes, expected=None):
        check_coverage(state_routes)
        score = task.evaluate(state_routes)
        proof, error = [], 0.0
        for i, route in enumerate(state_routes):
            actual, err = independent_route(task, route, scores[route], audit_meter, logs["audit"],
                                            dict(id=cell_id, arm=arm, route_index=i))
            proof.append(actual)
            error = max(error, err)
        independent = audit_totals(proof)
        check_amounts(score, independent, f"{cell_id}/{arm}: complete audit")
        if expected is not None:
            check_amounts(expected, independent, f"{cell_id}/{arm}: expected amounts")
        score["independently_audited"] = True
        score["distance_cost_U"] = score["distance_km"] * distance_rate
        emit(logs["states"], dict(id=cell_id, arm=arm, routes=state_routes, score=score,
                                  independent=independent, max_route_audit_error=error))
        return score, independent

    with ledger.timing("source_validation"):
        _, base_audit = complete("B0", routes, incumbent["score"])
    base = dict(incumbent["score"], distance_cost_U=incumbent["score"]["distance_km"] * distance_rate)
    with ledger.timing("pair_screen"):
        pairs, eligible = select_pairs(routes, [r[3] for r in task.ins["nodes"]],
                                       task.c["routing"]["capacity_kg"], task.ins["distance"], ledger.check)
    best = {arm: None for arm in ARMS[1:]}
    feasible = Counter()
    for rank, (saving, a, b, load, old_distance, shortest) in enumerate(pairs, 1):
        old = [route_amounts(scores[r], distance_rate) for r in (a, b)]
        emit(logs["pairs"], dict(id=cell_id, rank=rank, a=a, b=b, total_demand_kg=load,
                                 old_distance_km=old_distance, shortest_interleaved_km=shortest,
                                 distance_saving_km=saving, old_amounts=old,
                                 expected_interleavings=math.comb(len(a) + len(b), len(a))))
        for merged in interleaves(a, b):
            cat = merged in (a + b, b + a)
            result = strict(merged, candidate=True)
            require(result.feasible or result.reason in
                    ("capacity", "departure_bounds", "customer_window", "quality", "depot_return"),
                    f"{cell_id}: evaluation error {result.reason}")
            amounts = route_amounts(result, distance_rate) if result.feasible else None
            delta = ({key: math.fsum((amounts[key], -old[0][key], -old[1][key])) for key in METRICS}
                     if amounts is not None else None)
            candidate = dict(id=cell_id, rank=rank, merged=merged, CAT=cat, feasible=result.feasible,
                             reason=result.reason, amounts=amounts, delta=delta)
            emit(logs["candidates"], candidate)
            if delta is None:
                continue
            for arm in (("CAT", "INT") if cat else ("INT",)):
                feasible[arm] += 1
                if delta["net_benefit_U"] > EPS and (best[arm] is None or
                        delta["net_benefit_U"] > best[arm][2]["delta"]["net_benefit_U"]):
                    best[arm] = (a, b, candidate)

    outcome = {"B0": base}
    for arm in ARMS[1:]:
        selection = best[arm]
        updated = routes
        expected = base
        witness = None
        if selection is not None:
            a, b, candidate = selection
            updated = merged_routes(routes, a, b, candidate["merged"])
            expected = {key: base[key] + candidate["delta"][key] for key in METRICS}
            witness = dict(a=a, b=b, **candidate)
        with ledger.timing("complete_solution"):
            score, independent = complete(arm, updated, expected)
        local_delta = witness["delta"]["net_benefit_U"] if witness else 0.0
        require(finite_close(independent["net_benefit_U"] - base_audit["net_benefit_U"], local_delta),
                f"{cell_id}/{arm}: local versus complete independent delta mismatch")
        outcome[arm] = score if witness else base
        emit(logs["witnesses"], dict(id=cell_id, arm=arm, adopted=witness is not None,
                                     witness=witness, complete_routes=updated, complete_score=outcome[arm]))
    require(outcome["INT"]["net_benefit_U"] + EPS >= outcome["CAT"]["net_benefit_U"],
            f"{cell_id}: INT must include CAT")
    return dict(id=cell_id, case=source["cell"]["case"], geometry=source["cell"]["geometry"],
                search_seed=source["cell"]["search_seed"], endpoint_s=incumbent["elapsed_s"],
                eligible_pairs=eligible, selected_pairs=len(pairs),
                CAT_feasible=feasible["CAT"], INT_feasible=feasible["INT"],
                CAT_adopted=best["CAT"] is not None, INT_adopted=best["INT"] is not None, arms=outcome)


def source_rows():
    return [r for r in read(ORIGIN / "execution.json")["matrices"]["A"]
            if (r["arm"], r["fold"], r["role"], r["search_seed"]) in
            {("B", 0, "train", 7200), ("B", 0, "train", 7201)}]


def write_status(rows, results, failed=None):
    fields = ["id", "case", "geometry", "search_seed", "status", "endpoint_s",
              "eligible_pairs", "selected_pairs", "CAT_feasible", "INT_feasible",
              "CAT_adopted", "INT_adopted", "strict", "independent", "elapsed_s",
              "INT_minus_B0_U", "INT_minus_CAT_U"]
    fields.extend(f"{arm}_{key}" for arm in ARMS for key in METRICS)
    with (OUT / "matrix_status_76.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for cell in rows:
            cell_id = cell["id"]
            value = {key: cell[key] for key in ("id", "case", "geometry", "search_seed")}
            if cell_id in results:
                result = results[cell_id]
                value.update({key: result[key] for key in fields if key in result})
                value.update({key: result["counts"].get(key, 0) for key in ("strict", "independent")})
                for arm in ARMS:
                    value.update({f"{arm}_{key}": result["arms"][arm][key] for key in METRICS})
                for arm in ("B0", "CAT"):
                    value[f"INT_minus_{arm}_U"] = (result["arms"]["INT"]["net_benefit_U"] -
                                                   result["arms"][arm]["net_benefit_U"])
                value["status"] = "COMPLETE"
            else:
                value["status"] = "UNKNOWN" if cell_id == failed else "NOT_EVALUATED"
            writer.writerow(value)


def group_results(results):
    by_case = defaultdict(list)
    for result in results.values():
        by_case[result["case"]].append(result)
    instances = {}
    for case, rows in by_case.items():
        require({r["search_seed"] for r in rows} == {7200, 7201} and len(rows) == 2,
                f"{case}: missing seed")
        arms = {arm: {key: statistics.mean(r["arms"][arm][key] for r in rows) for key in METRICS}
                for arm in ARMS}
        diffs = {f"INT_minus_{arm}": {key: statistics.mean(
            r["arms"]["INT"][key] - r["arms"][arm][key] for r in rows) for key in METRICS}
                 for arm in ("B0", "CAT")}
        instances[case] = dict(geometry=rows[0]["geometry"], arms=arms, **diffs)
    grouped = {}
    for geometry, expected in (("R", 23), ("RC", 15)):
        cases = [r for r in instances.values() if r["geometry"] == geometry]
        sources = [r for r in results.values() if r["geometry"] == geometry]
        require(len(cases) == expected and len(sources) == 2 * expected, "geometry denominator")
        grouped[geometry] = dict(instances=expected, sources=len(sources),
            positive_INT_minus_B0_instances=sum(r["INT_minus_B0"]["net_benefit_U"] > EPS for r in cases),
            **{key: {m: statistics.mean(r[key][m] for r in cases) for m in METRICS}
               for key in ("INT_minus_B0", "INT_minus_CAT")},
            arms={arm: {m: statistics.mean(r["arms"][arm][m] for r in cases) for m in METRICS} for arm in ARMS},
            feasible_sources={arm: sum(r[f"{arm}_feasible"] > 0 for r in sources) for arm in ("CAT", "INT")},
            adopted_sources={arm: sum(r[f"{arm}_adopted"] for r in sources) for arm in ("CAT", "INT")})
    return instances, grouped


def check_accounting(rows, results, ledger):
    receipt_rows = list(entries(OUT / "source_receipts.jsonl"))
    candidate_counts = Counter((r["id"], r["rank"]) for r in entries(OUT / "candidates.jsonl"))
    expected = {(r["id"], r["rank"]): r["expected_interleavings"] for r in entries(OUT / "pairs.jsonl")}
    require(candidate_counts == expected, "candidate/pair receipt mismatch")
    state_counts = Counter()
    for row in entries(OUT / "full_states.jsonl"):
        state_counts[row["id"], row["arm"]] += len(row["routes"])
    audits = Counter()
    maximum = 0.0
    for row in entries(OUT / "independent_audit.jsonl"):
        tag = row["tag"]
        audits[tag["id"], tag["arm"]] += 1
        maximum = max(maximum, row["max_absolute_error"])
    require(state_counts == audits and len(audits) == 76 * 3, "complete state and audit route counts")
    require(len(receipt_rows) == len(results) == len(rows) == 76 and
            {r["id"] for r in receipt_rows} == set(results) == {r["id"] for r in rows},
            "incomplete/duplicate source receipts")
    reconstructed = Counter()
    for receipt in receipt_rows:
        cell_id = receipt["id"]
        candidates = sum(n for (cid, _), n in candidate_counts.items() if cid == cell_id)
        independent = sum(audits[cell_id, arm] for arm in ARMS)
        c = receipt["counts"]
        require(receipt["status"] == "COMPLETE" and c["candidate_requests"] == candidates and
                c["strict"] == candidates + independent and c["independent"] == independent and
                c["independent_route_recomputations"] == independent and
                c["cache_hit"] + c["cache_miss"] == c["strict"],
                f"{cell_id}: source counts do not close")
        reconstructed.update(c)
    require(reconstructed == ledger.count and sum(audits.values()) <= 22800,
            "global counts do not close")
    return dict(status="PASS", full_states=len(audits), independent_routes=sum(audits.values()),
                max_route_audit_error=maximum, reconstructed=dict(reconstructed))


def load_audit_function():
    relative = EXT / "scripts/static_profit/economic_shortlist_phaseA.py"
    spec = importlib.util.spec_from_file_location("original_independent_route", ARCHIVE / "source" / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.independent_route


def online_draft():
    return """# 双短路线交织合并在线验证草案

待另行审批。以同一批配对 60 秒运行比较 B、B+INT 和冻结 ALNS。
固定同实例、同搜索种子、同算力、同原始初解合同和同一计时端点。
B+INT 使用本次锁定的两路线、至多 8 客户、容量筛选、距离排序及 8 对上限。
启动前锁定具体实例、种子、触发时点、触发次数和独立预算。
计时包括候选生成、严格评价、完整解覆盖核对、接受前独立审计和输出。
预算外候选不更新端点。三个比较臂均提供完整状态和费用分账。
本轮给出的差值来自固定历史源解的一次离线动作。
"""


def report_text(decision, grouped, checks, accounting):
    lines = ["# 双短路线交织合并离线筛查", "", f"**{decision}**", "",
             "76 份源解均来自经济 Split A 批 fold0/train 原 B 的已审计 60 秒端点。",
             "CAT 和 INT 使用同一批入选路线对，并共享拼接候选的严格评价。",
             "每例先平均两个种子，再在 R、RC 内按实例等权。", "",
             "|组别|实例|INT−B0 U|INT−CAT U|INT−B0 品质损失 U|INT−B0 距离费 U|INT−B0 制冷费 U|INT−B0 车辆|",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for geometry, g in grouped.items():
        a, b = g["INT_minus_B0"], g["INT_minus_CAT"]
        lines.append(f"|{geometry}|{g['instances']}|{a['net_benefit_U']:+.6f}|{b['net_benefit_U']:+.6f}|"
                     f"{a['quality_loss_value_U']:+.6f}|{a['distance_cost_U']:+.6f}|"
                     f"{a['refrigeration_cost_U']:+.6f}|{a['used_vehicles']:+.6f}|")
    lines.extend(["", "|组别|CAT 有可行候选|INT 有可行候选|CAT 采用合并|INT 采用合并|INT−B0 正收益实例|",
                  "|---|---:|---:|---:|---:|---:|"])
    for geometry, g in grouped.items():
        f, a, n = g["feasible_sources"], g["adopted_sources"], g["sources"]
        lines.append(f"|{geometry}|{f['CAT']}/{n}|{f['INT']}/{n}|{a['CAT']}/{n}|{a['INT']}/{n}|"
                     f"{g['positive_INT_minus_B0_instances']}/{g['instances']}|")
    lines.extend(["", "预定门槛核对", ""])
    lines.extend(f"- {name} {'通过' if passed else '未通过'}" for name, passed in checks.items())
    lines.extend(["", f"独立审计完成 {accounting['full_states']} 个完整状态和 "
                  f"{accounting['independent_routes']} 次路线复算。最大路线字段绝对误差 "
                  f"{accounting['max_route_audit_error']:.3g}。", "",
                  "逐实例和两组费用分解见 [summary.json](summary.json)，逐源见 "
                  "[matrix_status_76.csv](matrix_status_76.csv)。"
                  "路线对、候选、见证、独立审计及累计费用见本目录对应记录。"])
    return "\n".join(lines) + "\n"


def run_once():
    prepared = read(OUT / "preparation.json")
    sources = read(OUT / "locked_sources.json")
    scope_data = read(OUT / "scope.json")
    require(prepared["status"] == "PASS" and len(sources) == 76, "preflight not passed")
    start_utc = datetime.fromisoformat(prepared["activity_start_upper_utc"])
    started = utc()
    prep_s = (started - start_utc).total_seconds()
    require(0 <= prep_s < 3600, "preparation time protection")
    offline_start = time.perf_counter()
    ledger = Ledger(offline_start + min(1800, 7200 - prep_s))
    results, failure, failed_id = {}, None, None
    rows = [s["cell"] for s in sources]
    save("launch_once.json", dict(start_utc=started.isoformat(), preparation_upper_s=prep_s,
                                  scope_id=scope_data["scope_id"], limits=LIMITS))
    try:
        require(not sys.flags.optimize, "frozen independent audit requires assertions")
        from contextlib import ExitStack
        sys.path.insert(0, str((EXT / "scripts/static_profit").resolve()))
        from experiment_scope import Scope, restricted_scope
        from profit_core import ProfitTask
        independent_route = load_audit_function()
        with restricted_scope(Scope.from_dict(scope_data)), ExitStack() as stack:
            logs = {name: stack.enter_context((OUT / file).open("x", encoding="utf-8"))
                    for name, file in dict(pairs="pairs.jsonl", candidates="candidates.jsonl",
                    audit="independent_audit.jsonl", states="full_states.jsonl",
                    witnesses="merge_witnesses.jsonl", receipts="source_receipts.jsonl",
                    results="source_results.jsonl").items()}
            for source in sources:
                ledger.check()
                row = source["cell"]
                failed_id = row["id"]
                begin, before = time.perf_counter(), ledger.count.copy()
                status = "UNKNOWN"
                try:
                    task = ProfitTask(row["case"], fold=0, role="train")
                    result = evaluate_source(task, source, ledger, logs, independent_route)
                    ledger.check()
                    result.update(elapsed_s=time.perf_counter() - begin, counts=ledger.delta(before))
                    emit(logs["results"], result)
                    results[failed_id] = result
                    status = "COMPLETE"
                finally:
                    emit(logs["receipts"], dict(id=failed_id, status=status, counts=ledger.delta(before),
                                               elapsed_s=time.perf_counter() - begin))
                    for stream in logs.values():
                        stream.flush()
                failed_id = None
        ledger.check()
    except Exception:
        failure = traceback.format_exc()
    offline_s = time.perf_counter() - offline_start
    summary_start = time.perf_counter()
    decision = "NOT_COMPLETE"
    details, grouped, checks, reconstructed = {}, {}, {}, None
    try:
        write_status(rows, results, failed_id)
        if failure is None:
            reconstructed = check_accounting(rows, results, ledger)
            details, grouped = group_results(results)
            rc = grouped["RC"]
            checks = {"76 项完整且审计、分账通过": True,
                      "RC INT−B0 ≥ 50 U": rc["INT_minus_B0"]["net_benefit_U"] >= 50,
                      "RC INT−CAT ≥ 10 U": rc["INT_minus_CAT"]["net_benefit_U"] >= 10,
                      "RC 至少 8/15 例改善": rc["positive_INT_minus_B0_instances"] >= 8,
                      "RC 平均距离费下降": rc["INT_minus_B0"]["distance_cost_U"] < 0}
            require(time.perf_counter() - summary_start < 1800 and
                    (utc() - start_utc).total_seconds() < 7200, "summary time protection")
            decision = "CONTINUE_TO_ONLINE_DESIGN" if all(checks.values()) else "STOP_TWO_ROUTE_INTERLEAVE_SCREEN"
            report = report_text(decision, grouped, checks, reconstructed)
            report += (f"\n严格请求 {ledger.count['strict']:,}，其中候选 {ledger.count['candidate_requests']:,}。"+
                       f"独立复算 {ledger.count['independent']:,}，真实离线阶段 {offline_s:.3f} 秒。\n"
                       "准备、汇总与总活动时间见 [accounting.json](accounting.json)。\n")
            if decision == "CONTINUE_TO_ONLINE_DESIGN":
                with (OUT / "ONLINE_DESIGN_DRAFT.md").open("x", encoding="utf-8") as stream:
                    stream.write(online_draft())
    except Exception:
        failure = traceback.format_exc() if failure is None else failure + "\n" + traceback.format_exc()
        decision = "NOT_COMPLETE"
    if failure is not None:
        save("failure.json", dict(status=decision, id=failed_id, raw_error=failure))
        report = (f"# 双短路线交织合并离线筛查\n\n**NOT_COMPLETE**\n\n"
                  f"完整源解 {len(results)}/76。失败位置与原始错误见 [failure.json](failure.json)。\n")
    save("summary.json", dict(decision=decision, completed_sources=len(results),
                              checks=checks, geometry=grouped, instances=details, audit=reconstructed))
    with (OUT / "RESULTS.md").open("x", encoding="utf-8") as stream:
        stream.write(report)
    save("accounting.json", dict(status="PASS" if failure is None else "NOT_COMPLETE",
        activity_start_upper_utc=start_utc.isoformat(), offline_start_utc=started.isoformat(),
        preparation_upper_s=prep_s, offline_s=offline_s, summary_s=time.perf_counter() - summary_start,
        total_active_upper_s=(utc() - start_utc).total_seconds(), limits=LIMITS, counts=dict(ledger.count),
        total_route_requests=ledger.count["strict"] + ledger.count["independent"],
        timing_s=dict(ledger.timing_s), reconstruction=reconstructed, **NO_NUMERICAL_OTHER))
    print(json.dumps(dict(decision=decision, completed=len(results)), ensure_ascii=True))
    return int(failure is not None)


def prepare(start):
    try:
        sources = lock_sources()
        elapsed = (utc() - start).total_seconds()
        require(0 <= elapsed < 3600, "preparation time protection")
        scope_data = dict(schema="static-profit-scope-v1", status="ACTIVE_ACCESS_POLICY",
                          scope_id="two_route_interleaved_merge_screen_20261104",
                          allowed=[dict(case=c, fold=0, role="train")
                                   for c in sorted({s["cell"]["case"] for s in sources})],
                          operations=[], artifacts=[])
        save("scope.json", scope_data)
        save("locked_sources.json", sources)
        save("preparation.json", dict(status="PASS", sources=len(sources),
             activity_start_upper_utc=start.isoformat(), source_lock_finished_utc=utc().isoformat(),
             elapsed_upper_s=elapsed))
    except Exception:
        failure = traceback.format_exc()
        save("failure.json", dict(status="NOT_COMPLETE", stage="preparation", raw_error=failure))
        write_status(source_rows(), {})
        save("accounting.json", dict(status="NOT_COMPLETE", offline_s=0,
                                    preparation_upper_s=(utc() - start).total_seconds(),
                                    limits=LIMITS, counts=dict(strict=0, independent=0), **NO_NUMERICAL_OTHER))
        with (OUT / "RESULTS.md").open("x", encoding="utf-8") as stream:
            stream.write("# 双短路线交织合并离线筛查\n\n**NOT_COMPLETE**\n\n"
                         "源解锁定失败。见 [failure.json](failure.json)。\n")
        print(failure, file=sys.stderr)
        return 1
    print("PASS_LOCKED_76_ENDPOINTS")
    return 0


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare", metavar="START_UTC")
    group.add_argument("--run-once", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str((Path.cwd() / EXT / "scripts").resolve()))
    from project_paths import WORKSPACE_ROOT
    require(Path.cwd() == WORKSPACE_ROOT, "run from the MASKCO workspace root")
    if args.prepare:
        return prepare(datetime.fromisoformat(args.prepare))
    return run_once()


if __name__ == "__main__":
    sys.exit(main())


