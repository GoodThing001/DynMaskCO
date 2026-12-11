"""Recompute five-arm accepted trajectories from original 200-customer data."""

from itertools import islice
from statistics import median

from cut_trial import HERE,CUTS,ARMS,core,phase,arm_deltas,contrast,grouped_phases,tasks
from size_panel import projections


def main():
    returned = HERE/'return01'
    directory = returned/'formal01'
    summary = core.read(directory/'summary.json')
    plan = core.read(directory/'plan.json')
    if (summary['status']!='PASS' or summary['endpoints']!=120 or plan!=tasks(plan['cpus'],False)
            or (returned/'batch.exit').read_text().strip()!='0'):
        raise ValueError('The Linux paired matrix and independent audit must be complete')
    identities = {r['case']:(r,t) for r,t in islice(projections(),8)}
    counts,routes,endpoints,error = 0,0,0,0.
    selected,elapsed,records = [],[],[]
    latency = {c:[] for c in CUTS}
    for block in summary['records']:
        row,task = identities[block['case']]
        raw = core.read(directory/'blocks'/f"{block['key']}.json")
        initial = row['initial_routes']
        if (raw['provenance']!=row['original'] or core.fleet(raw['initial_routes'])!=initial
                or set(raw['arms'])!=set(ARMS)):
            raise ValueError('Original development provenance, common initial or arms differ')
        arms = raw['arms']
        for arm,result in arms.items():
            if (core.fleet(result['initial_routes'])!=initial or result['budget_s']!=60
                    or result['seed']!=block['seed'] or result['cpu_affinity']!=[block['cpu']]):
                raise ValueError('Paired controls differ on the original data')
            trail = list(result['history'])
            last = trail[-1]
            if last['elapsed_s']>60 or core.fleet(last['routes'])!=core.fleet(result['routes']):
                raise ValueError('Selected accepted terminal or budget differs')
            core.within(last['U'],result['U'],'Saved terminal differs from accepted trajectory')
            core.within(last['U'],block['arms'][arm]['U'],'Saved terminal differs from Linux audit')
            if 'midpoint' in result:
                mid = result['midpoint']
                trail.extend(mid['history'])
                trail.extend(mid['economic'])
                if mid['candidate'] is not None:
                    trail.append(mid['candidate'])
                    latency[int(arm[-2:])].append(mid['candidate']['roundtrip_s'])
            for e in trail:
                actual = task.evaluate(e['routes'],audit=True)['net_benefit_U']
                core.within(actual,e['U'],'Original-order strict trajectory differs')
                error = max(error,abs(actual-e['U']))
                counts += 1
                routes += len(e['routes'])
            selected.append(result['selected_s'])
            elapsed.append(result['elapsed_s'])
            endpoints += 1
        derived = {str(c):phase(arms[f'graph{c}'],arms[f'economic{c}']) for c in CUTS}
        deltas = arm_deltas(arms)
        for cut,stage in derived.items():
            for term,v in stage.items():
                core.within(v,block['phase'][cut][term],'Paired 73021/overall phase reconstruction differs')
        for term,v in deltas.items():
            core.within(v,block['deltas'][term],'Paired effect differs')
        records.append(dict(case=block['case'],seed=block['seed'],source=block['source'],
                            phase=derived,deltas=deltas))
    if endpoints!=120 or counts!=summary['strict_states'] or routes!=summary['strict_routes']:
        raise ValueError('Local accepted/candidate accounting differs')
    verified = contrast(records)
    for name,r in verified.items():
        core.within(r['delta_U'],summary['contrasts'][name]['delta_U'],'Local mean differs')
    core.write(HERE/'local01.json',dict(status='PASS',endpoints=endpoints,strict_states=counts,strict_routes=routes,
              max_error_U=error,max_selected_s=max(selected),max_returned_s=max(elapsed),
              contrasts=verified,phases=grouped_phases(records),
              graph_roundtrip_s={c:{'median':median(v),'max':max(v)} if v else None for c,v in latency.items()},
              seed73021=[r for r in records if r['seed']==73021]))
    print(f'{endpoints} endpoints, {counts} states and {routes} routes, maximum objective error {error:g} U',flush=True)


if __name__=='__main__':
    main()
