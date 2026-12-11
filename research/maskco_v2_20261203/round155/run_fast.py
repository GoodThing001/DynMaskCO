"""Evaluate the sparse graph with the original economic handoff."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from random import Random
from statistics import fmean, median
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round154'))
spec = spec_from_file_location('handoff_trial', HERE.parent / 'round154/run.py')
trial = module_from_spec(spec)
spec.loader.exec_module(trial)
core = trial.core
SEEDS = (73005, 73006)
REPLAY_ARMS = ('economic', 'economic_first')
worker_override = None


def tasks(cpus, smoke):
    if not smoke:
        return trial.tasks(cpus, False)
    blocks = []
    for i, registered in enumerate(core.read(HERE/'parents.json')):
        blocks.append(dict(registered, cpu=cpus[i % len(cpus)],
                           arm_order=Random(73007+i).sample(REPLAY_ARMS, len(REPLAY_ARMS))))
    return dict(blocks=blocks, cpus=cpus, smoke=True, arms=list(REPLAY_ARMS), confirmation_days_used=0)


def work(output, cpu):
    import fast_graph
    import handoff

    propose = handoff.GraphProcess.propose

    def bounded(graph, parent, started, deadline):
        requested = perf_counter()
        result, status = propose(graph, parent, started, min(deadline, requested+.15))
        returned = perf_counter()
        if result is not None:
            result['roundtrip_s'] = returned - requested
        return result, status

    with (patch.object(handoff, 'graph_worker', worker_override or fast_graph.graph_worker),
          patch.object(handoff.GraphProcess, 'propose', bounded)):
        trial.work(output, cpu)


def audit_replay(output, receipt):
    from native_size import ProjectionTask

    plan = core.read(output/'plan.json')
    if plan != tasks(plan['cpus'], True):
        raise ValueError('Registered paired replay differs')
    if {p.stem for p in (output/'blocks').glob('*.json')} != {b['key'] for b in plan['blocks']}:
        raise ValueError('Paired replay is incomplete')
    records = []
    cases = trial.panel()
    for block in plan['blocks']:
        raw = core.read(output/'blocks'/f"{block['key']}.json")
        row = cases[block['case']]
        task = ProjectionTask(row)
        parent = core.fleet(block['parent_routes'])
        core.within(task.evaluate(parent, audit=True)['net_benefit_U'], block['parent_U'],
                    'Archived opening score differs')
        if (raw['provenance'] != row['original'] or core.fleet(raw['initial_routes']) != parent
                or any(raw[k] != v for k, v in block.items()) or set(raw['arms']) != set(REPLAY_ARMS)):
            raise ValueError('Matched opening fleet or provenance differs')
        arms = {}
        for name, result in raw['arms'].items():
            states = result['history']
            if (result['budget_s'] != .8 or result['cpu_affinity'] != [block['cpu']]
                    or core.fleet(states[0]['routes']) != parent):
                raise ValueError('Paired budget, CPU or actual opening differs')
            for event in states:
                core.within(task.evaluate(event['routes'], audit=True)['net_benefit_U'], event['U'],
                            'Independent accepted state repricing differs')
            core.within(result['U'], states[-1]['U'], 'The last accepted fleet is not the endpoint')
            reviewed = trial.audit_phase(task, result, formal=False)
            candidate = result['midpoint']['candidate']
            reviewed.update(U=result['U'], graph_latency_s=candidate.get('roundtrip_s') if candidate else None,
                            accepted_states=len(states), accepted_routes=sum(len(e['routes']) for e in states))
            arms[name] = reviewed
        a, b = (arms[n] for n in ('economic_first', 'economic'))
        records.append(dict(key=block['key'], case=block['case'], seed=block['seed'],
                            source=block['source'], arms=arms, delta_U=a['U']-b['U']))
    candidate = [r['arms']['economic_first'] for r in records]
    mothers = {r['case']: r['source'] for r in records}
    by_case = {case: fmean(r['delta_U'] for r in records if r['case'] == case) for case in sorted(mothers)}
    by_source = {s: fmean(v for case, v in by_case.items() if mothers[case] == s) for s in ('GH','XTW')}
    timely = [r for r in candidate if r['timely'] and r['graph_latency_s'] <= .15]
    enhanced = sum(r['graph_accepted'] for r in candidate)
    wins = sum(v > core.EPS for v in by_case.values())
    gate = len(timely) >= 14 and enhanced >= 8 and min(by_source.values()) > 0 and wins >= 5
    items = [a for r in records for a in r['arms'].values()]
    core.write(receipt, dict(status='PASS', smoke=True, blocks=len(records), endpoints=len(items),
                            strict_states=sum(a['strict_states']+a['accepted_states'] for a in items),
                            strict_routes=sum(a['strict_routes']+a['accepted_routes'] for a in items),
                            gate=gate, timely=len(timely), graph_accepted=enhanced,
                            graph_latency_median_s=median(r['graph_latency_s'] for r in timely) if timely else None,
                            wins=wins, delta_U=fmean(by_source.values()), by_source=by_source,
                            by_case=by_case, records=records))


def main():
    from native_size import stage

    p = ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--cpus', type=int, nargs='+')
    p.add_argument('--worker', type=int)
    p.add_argument('--audit', type=Path)
    p.add_argument('--smoke', action='store_true')
    a = p.parse_args()
    trial.SEEDS = SEEDS
    old_tasks = trial.tasks
    if a.worker is not None:
        work(a.output, a.worker)
    elif a.audit is not None:
        if core.read(a.output/'plan.json')['smoke']:
            audit_replay(a.output, a.audit)
        else:
            # Use the original formal allocation with this round's registered seeds.
            with patch.object(trial, 'tasks', old_tasks):
                trial.audit(a.output, a.audit)
    else:
        core.__file__, core.tasks = sys.argv[0], tasks
        if not a.smoke:
            stage(a.output.with_name(a.output.name+'_native'), trial.SIZES)
        core.batch(a.output, a.cpus, a.smoke)


if __name__ == '__main__':
    main()
