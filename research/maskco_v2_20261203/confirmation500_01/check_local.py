"""Independently replay all confirmed trajectories from the published originals."""

from collections import Counter
from statistics import median
import subprocess

from prepare_inputs import ARCHIVE, HERE, ProjectionTask, initial, make_row
from runner import EPS, fleet, read, within, write


def main():
    returned = HERE/'return01'
    formal = returned/'formal01'
    summary = read(formal/'summary.json')
    if (summary['status']!='PASS' or summary['endpoints']!=96
            or (returned/'batch.exit').read_text().strip()!='0'):
        raise ValueError('Complete Linux paired audit required before local verification')

    registered = read(HERE/'panel.json')
    tasks = {}
    for row in registered:
        member = row['original']['member']
        raw = subprocess.check_output(['tar','-xOf',str(ARCHIVE),member])
        rebuilt, _ = make_row(member,raw,row['source'])
        if any(row[k]!=value for k,value in rebuilt.items()):
            raise ValueError(f'Original author projection differs: {member}')
        task = ProjectionTask(rebuilt)
        if initial(task)!=fleet(row['initial_routes']):
            raise ValueError(f'Strict nearest-neighbor common start differs: {member}')
        within(task.evaluate(row['initial_routes'],audit=True)['net_benefit_U'], row['initial_U'],
               'Original author common-start objective differs')
        tasks[row['case']] = task, row

    endpoints, states, routes, error = 0, 0, 0, 0.
    selected_s, returned_s, roundtrip = [], [], []
    zeros = Counter()
    for b in summary['records']:
        task, row = tasks[b['case']]
        raw = read(formal/'blocks'/f"{b['key']}.json")
        if (raw['provenance']!=row['original'] or set(raw['arms'])!=set(b['arms'])
                or fleet(raw['initial_routes'])!=fleet(row['initial_routes'])):
            raise ValueError('Raw phase provenance or the common initial differs')
        for arm,r in raw['arms'].items():
            if (r['role']!='independent_confirmation' or r['budget_s']!=60
                    or r['cpu_affinity']!=[b['cpu']] or fleet(r['initial_routes'])!=fleet(row['initial_routes'])):
                raise ValueError('Independent scope, paired start, CPU or budget differs')
            trail = list(r['history'])
            within(trail[-1]['U'],r['U'],'Raw endpoint differs from final accepted state')
            within(trail[-1]['U'],b['arms'][arm]['U'],'Local endpoint differs from the Linux audit')
            if fleet(trail[-1]['routes'])!=fleet(r['routes']) or trail[-1]['elapsed_s']>60:
                raise ValueError('Saved terminal routes or selection clock differs')
            if 'midpoint' in r:
                mid = r['midpoint']
                trail.extend(mid['history'])
                trail.extend(mid['economic'])
                if mid['candidate'] is not None:
                    trail.append(mid['candidate'])
                    roundtrip.append(mid['candidate']['roundtrip_s'])
            for event in trail:
                value = task.evaluate(event['routes'],audit=True)['net_benefit_U']
                within(value,event['U'],'Local trajectory repricing differs')
                error = max(error, abs(value-event['U']))
                states += 1
                routes += len(event['routes'])
            endpoints += 1
            selected_s.append(r['selected_s'])
            returned_s.append(r['elapsed_s'])
            zeros[arm] += int(r['iterations']==0)
    if endpoints!=96:
        raise ValueError('Local matched trajectory check is incomplete')
    statistics = summary['scale']['500']['contrasts']
    gate = {name: (c['interval_U'][0]>0 and min(c['by_source'].values())>0
                   and min(c['by_seed'].values())>0 and c.get('wins',0)>=10)
            for name,c in statistics.items()}
    result = dict(status='PASS',endpoints=endpoints,strict_states=states,strict_routes=routes,max_error_U=error,
                  gate=gate,passes_both=all(gate.values()), max_selected_s=max(selected_s),
                  max_returned_s=max(returned_s), no_regular_reinsertion=dict(zeros),
                  graph_roundtrip_s=dict(median=median(roundtrip),max=max(roundtrip)) if roundtrip else None)
    write(HERE/'local01.json',result)
    print(result,flush=True)


if __name__ == '__main__':
    main()
