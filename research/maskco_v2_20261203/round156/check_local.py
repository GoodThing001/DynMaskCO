"""Independently check the 200-customer suffix and full-run endpoints."""

from argparse import ArgumentParser
from itertools import islice
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round153'))
from size_panel import projections
from runner import fleet,read,within,write


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('replay','formal'))
    a = p.parse_args()
    replay = a.mode=='replay'
    returned = HERE/('replay_return01' if replay else 'return01')
    formal = returned/('smoke01' if replay else 'formal01')
    model = read(formal/'summary.json')
    expected = 96 if replay else 72
    exit_file = returned/('smoke.exit' if replay else 'batch.exit')
    if model['status']!='PASS' or model['endpoints']!=expected or exit_file.read_text().strip()!='0':
        raise ValueError('The registered paired matrix has not completed')
    original = {row['case']:(row,task) for row,task in islice(projections(),8)}
    maximum,checks = 0.,0
    selected,tails,graphs = [],[],[]
    for b in model['records']:
        raw = read(formal/'blocks'/f"{b['key']}.json")
        row,task = original[b['case']]
        if not replay and (raw['provenance']!=row['original']
                           or fleet(raw['initial_routes'])!=row['initial_routes']):
            raise ValueError('Original development projection or common starting fleet differs')
        if replay:
            within(task.evaluate(raw['routes'],audit=True)['net_benefit_U'],raw['U'],
                   'Original-data archived parent differs')
        for arm,result in raw['arms'].items():
            actual = task.evaluate(result['routes'],audit=True)['net_benefit_U']
            within(actual,result['U'],'Original-data terminal differs from the worker')
            within(actual,b['arms'][arm]['U'],'Original-data terminal differs from the audited result')
            maximum = max(maximum,abs(actual-result['U']))
            if not replay:
                selected.append(result['selected_s'])
                tails.append(result['elapsed_s'])
                mid = result.get('midpoint')
                if mid is not None and mid['candidate'] is not None:
                    graphs.append(mid['candidate']['roundtrip_s'])
            checks += 1
    if checks!=expected:
        raise ValueError('Independent endpoint count differs')
    summary = dict(status='PASS',mode=a.mode,endpoints=checks,max_error_U=maximum)
    if not replay:
        from statistics import median
        comparisons = model['scale']['200']['contrasts']
        gate = {ref:(d['interval_U'][0]>0 and min(d['by_source'].values())>0
                     and min(d['by_seed'].values())>0 and d.get('wins',0)>=5)
                for ref,d in comparisons.items()}
        summary.update(gate=gate,passes_both=all(gate.values()),max_selected_s=max(selected),
                       max_returned_s=max(tails),graph_latency_s=median(graphs) if graphs else None)
    write(HERE/f'{a.mode}_local01.json',summary)
    print(summary,flush=True)


if __name__=='__main__':
    main()
