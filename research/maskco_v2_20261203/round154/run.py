"""Audit the repaired handoff, then compare the three complete scale methods."""

from argparse import ArgumentParser
from datetime import datetime, timezone
import os
from pathlib import Path
from random import Random
import sys
from time import perf_counter, process_time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round153'))
import scale
from scale import ARMS, SIZES, common, core, panel

SEEDS = (73001, 73002)
REPLAY_ARMS = ('economic', 'old_economic_first', 'economic_first')


def tasks(cpus, smoke):
    if smoke:
        blocks = [dict(parent, cpu=cpus[i % len(cpus)],
                       arm_order=Random(73003+i).sample(REPLAY_ARMS, len(REPLAY_ARMS)))
                  for i, parent in enumerate(core.read(HERE / 'parents.json'))]
    else:
        blocks = []
        for i, (row, seed) in enumerate((r, s) for s in SEEDS for r in panel().values()):
            case = row['case']
            blocks.append(dict(case=case, N=row['N'], source=row['source'], seed=seed, seconds=60,
                               key=f'{case}_{seed}', cpu=cpus[i % len(cpus)],
                               arm_order=Random(73003+i).sample(ARMS, len(ARMS))))
    return dict(blocks=blocks, cpus=cpus, smoke=smoke, arms=list(REPLAY_ARMS if smoke else ARMS),
                confirmation_days_used=0)


def replay(task, arm, split, graph):
    from handoff import current, intervene
    import midpoint as old
    import run_dev72_clock
    from timed_search import SearchClock

    clock = run_dev72_clock.clock_type(SearchClock)(task, start=perf_counter(),
                                                   utc=datetime.now(timezone.utc), seconds=10.)
    clock.initialize()
    if arm == 'old_economic_first':
        started = perf_counter()
        accepted_by = started + old.WINDOW
        parent = current(clock)
        exact = old.base.exact_for(split, task, old.base.core.JitOptions(task))
        final, history, candidate, _, calls, late = old.branch(
            task, parent, exact, 'economic_first', clock.start, accepted_by-old.ACCEPTANCE)
        placed = final['U'] > parent['U'] + core.EPS and old.offer(clock, final, 1, accepted_by, 'ORIGINAL')
        mid = dict(parent=parent, history=history, candidate=candidate, returned=current(clock),
                   committed=placed, opened_s=started-clock.start, deadline_s=accepted_by-clock.start,
                   resumed_s=clock.elapsed(), economic_calls=calls, economic_late=late)
    else:
        mid = intervene(clock, 1, arm, split, graph if arm == 'economic_first' else None)
    events = [dict(routes=r['routes'], U=r['score']['net_benefit_U'], elapsed_s=r['elapsed_s'],
                   source=r['source']) for r in clock.events]
    return dict(U=mid['returned']['U'], midpoint=mid, history=events)


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    import handoff
    from native_size import ProjectionTask, SizedProvider, prepare
    import v1_native
    import v2_arms

    plan = core.read(output / 'plan.json')
    rows = panel()
    for block in plan['blocks']:
        if block['cpu'] != cpu:
            continue
        row = rows[block['case']]
        task = ProjectionTask(row)
        if plan['smoke']:
            task.initial = lambda: core.fleet(block['parent_routes'])
            initial = task.initial()
            u0 = task.evaluate(initial, audit=True)['net_benefit_U']
            core.within(u0, block['parent_U'], 'Archived handoff parent differs')
        else:
            initial, u0 = common(row, task)
        saved = dict(block, initial_routes=initial, initial_U=u0, provenance=row['original'], arms={})
        start = perf_counter()
        split = v2_arms.prepare(task, initial)
        with handoff.GraphProcess(dict(row, initial_routes=initial, initial_U=u0)) as graph:
            if not plan['smoke']:
                folder = output.with_name(output.name + '_native') / f"n{block['N']}"
                native = prepare(task, folder, False)
            saved['preparation_s'] = perf_counter() - start
            with patch.object(v1_native, 'RepairProvider', SizedProvider):
                for arm in block['arm_order']:
                    task.route.cache_clear()
                    tick, cpu_tick = perf_counter(), process_time()
                    if plan['smoke']:
                        result = replay(task, arm, split, graph)
                    elif arm == 'v1':
                        result = v1_native.run(task, initial, block['seed'], block['seconds'], native)
                    else:
                        result = handoff.run(task, initial, block['seed'], block['seconds'], arm,
                                             split, native, graph if arm == 'economic_first' else None)
                    result.update(managed_wall_s=perf_counter()-tick, cpu_s=process_time()-cpu_tick,
                                  cpu_affinity=sorted(os.sched_getaffinity(0)), budget_s=.8 if plan['smoke'] else 60)
                    saved['arms'][arm] = result
        core.write(output / 'blocks' / f"{block['key']}.json", saved)
        print(block['key'], {a: round(r['U'], 4) for a, r in saved['arms'].items()}, flush=True)


def audit_phase(task, result, *, formal):
    mid = result['midpoint']
    start, deadline = mid['opened_s'], mid['deadline_s']
    core.within(deadline-start, .8, 'Intervention duration changed')
    parent = [e for e in result['history'] if e['elapsed_s'] <= start][-1]
    if core.fleet(parent['routes']) != core.fleet(mid['parent']['routes']):
        raise ValueError('Intervention starts from a different incumbent')
    core.within(parent['U'], mid['parent']['U'], 'Intervention parent changed')
    commits = [e for e in result['history'] if start < e['elapsed_s'] <= mid['resumed_s']]
    if any(e['elapsed_s'] > deadline for e in commits):
        raise ValueError('A handoff accepted a late state')
    expected = []
    economic_parent = mid['parent']
    strict = [*mid['history']]
    if mid['candidate'] is not None:
        strict.append(mid['candidate'])
    for e in mid.get('economic', ()):
        if (not start <= e['global_elapsed_s'] <= mid['economic_deadline_s']
                or not e['global_elapsed_s'] <= e['accepted_s'] <= deadline
                or e['U'] <= economic_parent['U'] + core.EPS):
            raise ValueError('Economic improvement was not committed on time in improving order')
        strict.append(e)
        economic_parent = e
        expected.append((e, 'MIDPOINT_ECONOMIC'))
    if 'graph_status' in mid:
        fallback = mid['graph_parent']
        if core.fleet(fallback['routes']) != core.fleet(economic_parent['routes']):
            raise ValueError('Graph fallback differs from the committed economic incumbent')
        core.within(fallback['U'], economic_parent['U'], 'Graph fallback value differs')
        candidate = mid['candidate']
        if mid['graph_accepted']:
            if (candidate is None or candidate['U'] <= fallback['U'] + core.EPS
                    or candidate['global_elapsed_s'] > mid['pricing_deadline_s']):
                raise ValueError('Graph replacement must be timely and strictly improving')
            expected.append((candidate, 'MIDPOINT_GRAPH'))
        elif core.fleet(mid['returned']['routes']) != core.fleet(fallback['routes']):
            raise ValueError('An unaccepted graph erased the economic fallback')
        if len(commits) != len(expected):
            raise ValueError('The original MASKCO clock did not record the handoff')
        for c, (e, source) in zip(commits, expected):
            if (c['source'] != source or c['elapsed_s'] < e['global_elapsed_s']
                    or core.fleet(c['routes']) != core.fleet(e['routes'])):
                raise ValueError('Native clock and module accept states differ')
            core.within(c['U'], e['U'], 'Native committed value differs from strict pricing')
    elif len(commits) != int(mid['committed']):
        raise ValueError('Original economic-first control recorded the wrong handoff')
    final = (commits or [parent])[-1]
    if core.fleet(final['routes']) != core.fleet(mid['returned']['routes']):
        raise ValueError('The continued incumbent does not match the last timely acceptance')
    for e in strict:
        value = task.evaluate(e['routes'], audit=True)['net_benefit_U']
        core.within(value, e['U'], 'Independent strict module scoring differs')
    if formal and (not 45 <= start < mid['resumed_s'] < 60 or mid['forwards_after'] < 1
                   or mid['forwards_before']+mid['forwards_after'] != result['forwards']):
        raise ValueError('The native search did not continue after the intervention')
    graph_candidate = mid.get('candidate')
    fallback = mid.get('graph_parent', mid['parent'])
    return dict(parent_U=parent['U'], opened_s=start, resumed_s=mid['resumed_s'],
                committed=mid['committed'], module_gain_U=final['U']-parent['U'],
                continued_gain_U=result['U']-final['U'], forwards_after=mid.get('forwards_after'),
                economic_committed=len(mid.get('economic', ())), graph_status=mid.get('graph_status'),
                timely=mid.get('graph_status') == 'priced', graph_accepted=mid.get('graph_accepted', False),
                candidate_gain_U=graph_candidate['U']-fallback['U'] if graph_candidate else None,
                strict_states=len(strict), strict_routes=sum(len(e['routes']) for e in strict))


def audit(output, receipt):
    from native_size import ProjectionTask

    plan = core.read(output / 'plan.json')
    smoke = plan['smoke']
    if plan != tasks(plan['cpus'], smoke):
        raise ValueError('Trial allocation differs')
    if {p.stem for p in (output / 'blocks').glob('*.json')} != {b['key'] for b in plan['blocks']}:
        raise ValueError('Paired matrix is incomplete')
    records = []
    for b in plan['blocks']:
        row = panel()[b['case']]
        task = ProjectionTask(row)
        saved = core.read(output / 'blocks' / f"{b['key']}.json")
        initial, u0 = (core.fleet(b['parent_routes']), b['parent_U']) if smoke else common(row, task)
        if (any(saved[k] != v for k, v in b.items()) or saved['provenance'] != row['original']
                or core.fleet(saved['initial_routes']) != initial or set(saved['arms']) != set(plan['arms'])):
            raise ValueError('Paired initial solution, arm or provenance differs')
        core.within(task.evaluate(initial, audit=True)['net_benefit_U'], u0, 'Common initial score differs')
        core.within(saved['initial_U'], u0, 'Saved initial score differs')
        record = dict(b, arms={})
        for a, result in saved['arms'].items():
            if smoke:
                if result['budget_s'] != .8 or result['cpu_affinity'] != [b['cpu']]:
                    raise ValueError('The replay budget or CPU changed')
                if core.fleet(result['history'][0]['routes']) != initial:
                    raise ValueError('The acceptance clock lost the archived parent')
                for event in result['history']:
                    core.within(task.evaluate(event['routes'], audit=True)['net_benefit_U'], event['U'],
                                'Replay acceptance differs')
                core.within(result['U'], result['history'][-1]['U'], 'Replay terminal differs')
                item = dict(U=result['U'], strict_states=len(result['history']),
                            strict_routes=sum(len(e['routes']) for e in result['history']), max_error_U=0.)
            else:
                item = core.audit_arm(task, b, 'v1', result, initial, u0)
                if (result['setup']['native_customers'] != b['N']
                        or result['iterations'] + result['split_orders'] < 1):
                    raise ValueError('The requested native dimensions did not run')
                item['forwards'] = result['forwards']
                item['repair_iterations'] = result['iterations']
                item['split_orders'] = result['split_orders']
            if a != 'v1':
                mid = audit_phase(task, result, formal=not smoke)
                item['midpoint'] = mid
                item['strict_states'] += mid['strict_states']
                item['strict_routes'] += mid['strict_routes']
            record['arms'][a] = item
        records.append(record)
        print(f'{len(records)}/{len(plan["blocks"])} paired blocks audited', flush=True)
    repaired = [r['arms']['economic_first']['midpoint'] for r in records]
    counts = dict(economic_committed=sum(m['economic_committed'] > 0 for m in repaired),
                  graph_timely=sum(m['timely'] for m in repaired),
                  graph_accepted=sum(m['graph_accepted'] for m in repaired))
    if smoke and (len(records) != 16 or counts['economic_committed'] != len(records)
                  or counts['graph_timely'] == len(records)
                  or max(m['resumed_s']-m['opened_s'] for m in repaired) > .875):
        raise ValueError('Same-parent timeout and timely economic retention qualification failed')
    items = [a for r in records for a in r['arms'].values()]
    scale.SEEDS = SEEDS
    core.write(receipt, dict(status='PASS', smoke=smoke, blocks=len(records), endpoints=len(items),
                            strict_states=sum(a['strict_states'] for a in items),
                            strict_routes=sum(a['strict_routes'] for a in items),
                            max_error_U=max(a['max_error_U'] for a in items), handoff=counts,
                            scale={} if smoke else scale.summarize(records), records=records))


def main():
    from native_size import stage

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    if args.worker is not None:
        work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        core.__file__, core.tasks = sys.argv[0], tasks
        if not args.smoke:
            stage(args.output.with_name(args.output.name+'_native'), SIZES)
        core.batch(args.output, args.cpus, args.smoke)


if __name__ == '__main__':
    main()
