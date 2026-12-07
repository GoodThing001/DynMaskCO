"""Read saved train reconstructions; audit and inventory, never solve or train."""
import argparse
from collections import Counter
import csv
import itertools
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import EXTENSION_ROOT as E, configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope, restricted_scope, require_case
from profit_preference import canonical, partial, context_key, symmetric_signature, EPS

CASES = ('r101', 'r201', 'rc101', 'rc201')
CONDITION = dict(profile='main_Product1', minimum_quality=.8, value_multiplier=1)
O = E / 'results/static_delivery/profit_preference_preparation_20261022'


def save(p, value):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def inventory(catalog, out):
    from profit_core import ProfitTask
    from gvns_replay_engineering import independent_components
    start = time.monotonic()
    tasks = {}; audits = {}; contexts = {}; counts = Counter(); sources = Counter()
    exclusions = Counter(); source_rows = []; invalid = []; completion_rows = []
    scope = Scope('preference-preparation-only', frozenset((0, 'train', c) for c in CASES))

    def checked(case, routes, recorded=None):
        key = (case, canonical(routes))
        if key not in audits:
            if case not in tasks:
                tasks[case] = ProfitTask(case, fold=0, role='train', **CONDITION)
            task = tasks[case]
            score = task.evaluate(key[1], audit=True)
            independent = independent_components(task, key[1])
            audits[key] = score
            if abs(independent['net_benefit_U'] - score['net_benefit_U']) > EPS:
                raise ValueError('component total mismatch')
        score = audits[key]
        if recorded is not None and abs(recorded - score['net_benefit_U']) > EPS:
            raise ValueError('saved amount differs from route recomputation')
        return score

    def add(case, before, removed, routes, recorded, source, kind, anchor=False):
        counts['anchor_occurrences' if anchor else 'reconstruction_occurrences'] += 1
        if len(removed) != len(set(removed)) or not set(removed) <= set(range(1, 101)):
            raise ValueError('invalid saved removed set')
        key = context_key(case, CONDITION, before, removed)
        if partial(routes, removed) != key[2]:
            exclusions['not_an_insertion_completion_of_same_partial'] += 1
            return
        score = checked(case, routes, recorded)
        if key not in contexts:
            contexts[key] = dict(case=case, condition=CONDITION, before_routes=canonical(before),
                                 removed=sorted(removed), partial_routes=key[2], pool={})
        ctx = contexts[key]; full = canonical(routes)
        if full not in ctx['pool']:
            ctx['pool'][full] = dict(routes=full, score=score, occurrences=0, reconstructed=False,
                                     kinds=set(), provenance=[])
        row = ctx['pool'][full]; row['occurrences'] += 1
        row['reconstructed'] |= not anchor
        row['kinds'].add(kind)
        row['provenance'].append(dict(source=source, anchor=anchor))
        sources[kind] += 1

    with restricted_scope(scope):
        for entry in catalog:
            case = entry['case']; require_case(case, 0, 'train')
            p = E / entry['path']; data = json.loads(p.read_text(encoding='utf-8'))
            task = data.get('task')
            if task is not None:
                assert task['case'].lower() == case and task['fold'] == 0 and task['role'] == 'train'
                assert task['condition'] == CONDITION
            else:
                assert data['case'] == case and data['fold'] == 0 and data['role'] == 'train'
            before_count = counts['reconstruction_occurrences']
            if entry['family'] == 'probes':
                parent = json.loads((E / entry['parent']).read_text(encoding='utf-8'))
                assert parent['task']['condition'] == CONDITION
                for i, probe in enumerate(data['probes']):
                    before = parent['trace'][i]['before_routes']; removed = probe['removed']
                    assert partial(before, removed) == canonical(probe['partial_routes'])
                    add(case, before, removed, before, parent['trace'][i]['before_U'], entry['path']+f'#probe{i}', 'source_anchor', True)
                    for result in probe['pair']:
                        add(case, before, removed, result['routes'], result['score']['net_benefit_U'],
                            entry['path']+f'#probe{i}', 'probe_shuffled' if result['shuffled'] else 'probe_trained')
            else:
                family = entry['family']
                for i, trace in enumerate(data.get('trace', [])):
                    routes = trace.get('candidate_routes')
                    if not routes:
                        exclusions[family+'_trace_missing_complete_candidate'] += 1
                        continue
                    score = trace.get('score', trace.get('candidate_score'))
                    if not score or not trace.get('completed', True):
                        exclusions[family+'_incomplete_candidate'] += 1
                        continue
                    before = trace['before_routes']; removed = trace['removed']
                    kind = family+'_'+str(data.get('ranking', entry.get('arm', 'base')))
                    try:
                        add(case, before, removed, before, trace['before_U'], entry['path']+f'#trace{i}', 'source_anchor', True)
                        add(case, before, removed, routes, score['net_benefit_U'], entry['path']+f'#trace{i}', kind)
                    except ValueError as exc:
                        invalid.append(dict(source=entry['path'], trace=i, error=str(exc)))
                        raise
            source_rows.append(dict(path=entry['path'], case=case, family=entry['family'],
                                    reconstruction_occurrences=counts['reconstruction_occurrences']-before_count))
            print(json.dumps(dict(files=len(source_rows), contexts=len(contexts), audited_routes=len(audits))), flush=True)

    stats = Counter(); gaps = []; rows = []; collision_examples = []; contexts_out = []
    for ci, ctx in enumerate(contexts.values()):
        pool = list(ctx.pop('pool').values()); best = max(x['score']['net_benefit_U'] for x in pool)
        for pi, row in enumerate(pool):
            row['kinds'] = sorted(row['kinds'])
            completion_rows.append(dict(context=ci, candidate=pi, case=ctx['case'],
                U=row['score']['net_benefit_U'], vehicles=len(row['routes']),
                distance_km=row['score']['distance_km'], occurrences=row['occurrences'],
                reconstructed=row['reconstructed'], kinds='|'.join(row['kinds']), gap_to_observed_pool_best_U=best-row['score']['net_benefit_U']))
        signatures = [symmetric_signature(x['routes']) for x in pool] if len(pool)>1 else []
        for ai, bi in itertools.combinations(range(len(pool)), 2):
            a,b = pool[ai],pool[bi]; delta=a['score']['net_benefit_U']-b['score']['net_benefit_U']
            pure=a['reconstructed'] and b['reconstructed']; same_k=len(a['routes'])==len(b['routes'])
            stats['all_distinct_completion_pairs']+=1
            stats['reconstructed_pairs' if pure else 'anchor_only_pairs']+=1
            if abs(delta)<=EPS:stats['amount_ties']+=1;continue
            stats['nonzero_pairs']+=1;gaps.append(abs(delta))
            if pure:stats['nonzero_reconstructed_pairs']+=1
            if pure and same_k:stats['eligible_route_matched_reconstructed_pairs']+=1
            mixed_shuffled=any('shuffled' in k for k in a['kinds']+b['kinds'])
            if pure and not mixed_shuffled:stats['nonzero_pairs_without_shuffled_provenance']+=1
            near=best-a['score']['net_benefit_U']<=1 and best-b['score']['net_benefit_U']<=1
            if pure and near:stats['near_observed_pool_best_pairs_within_1U']+=1
            if not same_k:stats['unequal_route_count_nonzero_pairs']+=1
            collision=signatures[ai]==signatures[bi]
            if collision:
                stats['symmetric_energy_nonzero_collisions']+=1
                if len(collision_examples)<16:collision_examples.append(dict(context=ci,a=ai,b=bi,delta_U=delta))
            distance_delta=a['score']['distance_km']-b['score']['distance_km']
            if delta*distance_delta>EPS:stats['benefit_disagrees_with_shorter_distance_pairs']+=1
            rows.append(dict(context=ci,case=ctx['case'],mask=len(ctx['removed']),a=ai,b=bi,delta_U=delta,
                same_vehicle_count=same_k,reconstructed_pair=pure,has_shuffled_provenance=mixed_shuffled,
                within_1U_of_pool_best=near,representation_collision=collision,distance_delta_km=distance_delta))
        contexts_out.append(dict(context=ci,**ctx,candidates=pool))
    out.mkdir(parents=True,exist_ok=True)
    def csvout(name, content):
        if not content:return
        with (out/name).open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(content[0]));w.writeheader();w.writerows(content)
    csvout('pairs.csv',rows);csvout('completions.csv',completion_rows);csvout('sources.csv',source_rows)
    save(out/'contexts.json',contexts_out)
    summary=dict(source_files=len(source_rows),contexts=len(contexts),unique_saved_routes_audited=len(audits),
        unique_context_completions=len(completion_rows),mask_sizes=dict(Counter(len(x['removed']) for x in contexts_out)),
        occurrences=dict(counts),source_occurrences=dict(sources),excluded=dict(exclusions),pair_statistics=dict(stats),
        gap_U=dict(min=min(gaps),median=statistics.median(gaps),mean=statistics.mean(gaps),max=max(gaps),
                   bins={name:sum(lo<x<=hi for x in gaps) for name,lo,hi in [('0_to_1',0,1),('1_to_10',1,10),('10_to_100',10,100),('above_100',100,float('inf'))]}),
        collision_examples=collision_examples,invalid=invalid,elapsed_s=time.monotonic()-start,
        training_updates=0,neural_forwards=0,search_calls=0,new_validation=0)
    save(out/'inventory.json',summary);print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--catalog',required=True);p.add_argument('--out',required=True)
    args=p.parse_args();inventory(json.loads(Path(args.catalog).read_text(encoding='utf-8')),Path(args.out))
