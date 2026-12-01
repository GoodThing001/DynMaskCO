"""Controlled ranking ablation with native repair, adaptive removal and Split."""
import datetime as dt
import json
import time

import numpy as np

EPOCHS = 20
TRIAL_ITERATIONS = 128
CHUNK_ITERATIONS = 128
WORK_CHUNKS = 32
SPLIT_ORDERS = 512
WORK_PROTECTION_S = 300


def solve(lib, core, locked, policy, case, seed, ranking, budget):
    import pool_search as native
    import timed_search
    from run_dev72_clock import clock_type
    from block_split import bundle, library, proposals, split
    from calibration import residual_edges

    fixed = budget == "work"
    seconds = WORK_PROTECTION_S if fixed else 60
    start = time.perf_counter()
    cpu = time.process_time()
    task = core.ProfitTask(case, fold=0, role="external_test")
    clock = clock_type(timed_search.SearchClock)(
        task, start=start, utc=dt.datetime.now(dt.timezone.utc), seconds=seconds)
    clock.candidate_source = "P8_RANK_" + ranking
    first = clock.initialize()
    if not clock.events:
        raise RuntimeError("Common initializer exceeded the budget")
    state = native.pack(first)
    best = state.copy()
    nodes, dist, params = native.inputs(task)
    edge = -dist
    if ranking == "economy":
        edge = -dist*(task.c["money"]["distance_U_per_km"] +
                      (task.model.cold + task.model.rate*task.model.price*nodes[:, 3]) /
                      task.c["routing"]["speed_km_per_min"])
    edge = np.ascontiguousarray(edge)
    alpha = float(json.loads((native.HERE/"calibrated.json").read_text())["alpha"])
    provider = locked.RepairProvider("ORDER_SPLIT", policy, policy is None)
    split_fn = library()
    rng = np.random.default_rng(seed)
    stats = np.zeros(3, dtype=np.int64)
    total = np.zeros(3, dtype=np.int64)
    uses = np.zeros(2, dtype=int)
    rewards = np.zeros(2)
    epochs = split_orders = split_calls = split_blocks = split_offers = regret_epochs = 0
    history = []

    while (epochs < EPOCHS if fixed else clock.deadline-time.perf_counter() > .004):
        epoch_start = time.perf_counter()
        if fixed and clock.elapsed() >= seconds:
            raise RuntimeError("Fixed-work protection reached before completing all epochs")
        before_value = clock.events[-1]["score"]["net_benefit_U"]
        before_iterations = int(total[0])
        if epochs % 4 == 0:
            state = best.copy()
        group = rng.choice(np.arange(1, 101), size=40, replace=False).astype(np.int32)
        selected = ()
        if epochs % 3 == 0:
            parent = native.unpack(state)
            selected = bundle(parent, dist, int(rng.integers(len(parent))))
            if selected:
                parts = tuple(parent[k] for k in selected)
                hidden = np.asarray([i for r in parts for i in r], dtype=np.int32)
                leftover = np.setdiff1d(np.arange(1, 101, dtype=np.int32), hidden)
                group = rng.permutation(np.concatenate((hidden, rng.choice(leftover, 40-len(hidden), replace=False))))
        batch_rng = np.random.default_rng([seed, epochs, 19])
        heat = edge if policy is None else np.ascontiguousarray(
            provider.heatmap(task, native.unpack(state), group, "maskco_base", epochs), dtype=np.float64)
        if ranking == "calibrated":
            spatial, residual = residual_edges(dist, heat)
            heat = np.ascontiguousarray(spatial + alpha*residual)
        if selected:
            split_blocks += 1
            stop = clock.deadline if fixed else min(clock.deadline-.003, epoch_start+1.6, time.perf_counter()+.30)
            initial_value = sum(task.route(r).net_benefit for r in parts)
            max_value, winner = initial_value, parts
            for seq in proposals(parts, heat, seed*100+epochs, SPLIT_ORDERS):
                if time.perf_counter() >= stop:
                    if fixed:
                        raise RuntimeError("Fixed-work protection reached during Split")
                    break
                value, routes, calls = split(split_fn, (nodes, dist, params), seq)
                split_orders += 1
                split_calls += calls
                if value > max_value+1e-7:
                    winner, max_value = routes, value
            if max_value > initial_value+1e-7 and time.perf_counter() < clock.deadline:
                proposed = tuple(r for k, r in enumerate(parent) if k not in selected)+winner
                state = native.pack(proposed)
                if clock.offer(proposed, max(1, int(total[0]))):
                    best = state.copy()
                    split_offers += 1
        mode = int(np.argmin(uses)) if epochs < 2 or epochs % 4 == 0 else int(np.argmax(rewards+.1/np.sqrt(1+uses)))
        uses[mode] += 1
        focused = native.conflict_pool(native.unpack(state), group, heat) if mode else group
        end = clock.deadline if fixed else min(clock.deadline, epoch_start+1.6)
        seed_trial = int(batch_rng.integers(2**32))
        outcomes = []
        regret_active = False
        for g in range(2):
            allowance = min(30. if fixed else .10, end-time.perf_counter()-.003)
            if allowance <= 0:
                break
            trial, trial_best = state.copy(), state.copy()
            lib.repair_batch(nodes, dist, params, heat, focused, len(focused), trial, trial_best,
                             seed_trial, allowance, 1.5, mode, g, TRIAL_ITERATIONS, stats)
            total += stats
            if stats[0] != TRIAL_ITERATIONS:
                if fixed:
                    raise RuntimeError("A fixed-work trial did not complete its iteration quota")
                continue
            score = task.evaluate(native.unpack(trial_best))["net_benefit_U"]
            outcomes.append((score, -((g-epochs) % 2), g, trial, trial_best))
        if outcomes:
            score, _, regret_active, state, trial_best = max(outcomes, key=lambda item: item[:2])
            regret_epochs += int(regret_active)
            if score > clock.events[-1]["score"]["net_benefit_U"]+1e-7 and clock.offer(native.unpack(trial_best), int(total[0])):
                best = trial_best.copy()
        chunks = 0
        while (chunks < WORK_CHUNKS if fixed else time.perf_counter() < end):
            allowance = min(30. if fixed else .10, end-time.perf_counter()-.002)
            if allowance <= 0:
                if fixed:
                    raise RuntimeError("Fixed-work protection reached during repair")
                break
            previous = best.copy()
            fraction = epochs/EPOCHS if fixed else clock.elapsed()/seconds
            temperature = 2.5*max(.10, 1-fraction)
            lib.repair_batch(nodes, dist, params, heat, focused, len(focused), state, best,
                             int(batch_rng.integers(2**32)), allowance, temperature, mode,
                             int(regret_active), CHUNK_ITERATIONS, stats)
            total += stats
            if fixed and stats[0] != CHUNK_ITERATIONS:
                raise RuntimeError("A fixed-work repair did not complete its iteration quota")
            chunks += 1
            if not np.array_equal(previous, best):
                clock.offer(native.unpack(best), int(total[0]))
        gain = max(0., clock.events[-1]["score"]["net_benefit_U"]-before_value)
        rewards[mode] = .65*rewards[mode]+.35*min(3., np.log1p(gain))
        history.append(dict(epoch=epochs, elapsed_s=clock.elapsed(), U=clock.events[-1]["score"]["net_benefit_U"],
                            iterations=int(total[0])-before_iterations, chunks=chunks, mode=mode,
                            regret=bool(regret_active), split_selected=bool(selected)))
        epochs += 1

    expected = EPOCHS*(2*TRIAL_ITERATIONS+WORK_CHUNKS*CHUNK_ITERATIONS)
    if fixed and (epochs != EPOCHS or int(total[0]) != expected):
        raise RuntimeError("Unequal registered reconstruction work")
    result = clock.finish("P8_RANK_"+ranking, int(total[0]))
    final = clock.events[-1]
    audit = core.ProfitTask(case, fold=0, role="external_test").evaluate(final["routes"], audit=True)
    if not result["selected_incumbent_in_budget"] or abs(audit["net_benefit_U"]-result["final"]["net_benefit_U"]) > 1e-6:
        raise RuntimeError("Independent endpoint audit failed")
    return dict(case=case, seed=seed, ranking=ranking, budget=budget, status="AUDITED",
                U=audit["net_benefit_U"], endpoint=audit, routes=final["routes"],
                initial_U=clock.events[0]["score"]["net_benefit_U"], initial_routes=first,
                selected_s=final["elapsed_s"], budget_s=seconds, epochs=epochs,
                iterations=int(total[0]), native_route_requests=int(total[2])+split_calls,
                improvements=int(total[1]), split_orders=split_orders, split_route_requests=split_calls,
                split_blocks=split_blocks, split_offers=split_offers, regret_epochs=regret_epochs,
                mask_mode_counts=uses.tolist(), forwards=provider.forward_calls,
                forward_s=provider.forward_seconds, cpu_s=time.process_time()-cpu,
                timing=result["timing"], epoch_history=history)
