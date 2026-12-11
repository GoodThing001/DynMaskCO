"""Recompute and attribute the observed 200-customer time trajectories."""

from itertools import islice
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2/'round153'))
from size_panel import projections
from runner import EPS, fleet, read, within, write


def at(history, clock):
    return [e for e in history if e['elapsed_s'] <= clock][-1]['U']


def phases(raw):
    g, e, v1 = (raw['arms'][a] for a in ('economic_first', 'economic', 'v1'))
    x, y = g['midpoint'], e['midpoint']
    p, q = x['parent']['U'], y['parent']['U']
    xe, xf, yf = x['graph_parent']['U'], x['returned']['U'], y['returned']['U']
    early, resume = x['opened_s'], x['resumed_s']
    v1_early, v1_resume = at(v1['history'], early), at(v1['history'], resume)
    direct = xf-xe
    economics = (xe-p)-(yf-q)
    observed = dict(pre=p-q, economic= economics, graph=direct, module=(xf-p)-(yf-q),
                    after_module=xf-yf, resumed=(g['U']-xf)-(e['U']-yf), final=g['U']-e['U'])
    aligned = dict(pre=p-v1_early, module=(xf-p)-(v1_resume-v1_early),
                   resumed=(g['U']-xf)-(v1['U']-v1_resume), final=g['U']-v1['U'])
    within(economics+direct,observed['module'],'Module was decomposed incorrectly')
    for record in (observed, aligned):
        within(sum(record[k] for k in ('pre','module','resumed')),record['final'],
               'Observed segments do not sum to terminal')
    return dict(economic=observed, v1=aligned)


def group(rows):
    return {ref: {k: fmean(r['phases'][ref][k] for r in rows) for k in rows[0]['phases'][ref]}
            for ref in ('economic', 'v1')}


def main():
    identities = {r['case']:(r,t) for r,t in islice(projections(),8)}
    archive = V2/'round155/compact_return01/formal01'
    paired = [b for b in read(archive/'plan.json')['blocks'] if b['N']==200]
    records, counts, routes, max_error = [], 0, 0, 0.
    for b in paired:
        raw = read(archive/'blocks'/f"{b['key']}.json")
        original, task = identities[b['case']]
        if raw['provenance'] != original['original'] or fleet(raw['initial_routes']) != original['initial_routes']:
            raise ValueError('Original 200-customer case or initial solution differs')
        for result in raw['arms'].values():
            if result['cpu_affinity'] != [b['cpu']] or result['budget_s'] != 60:
                raise ValueError('Paired core or budget differs')
            history = result['history']
            if history[-1]['elapsed_s']>60 or fleet(history[-1]['routes'])!=fleet(result['routes']):
                raise ValueError('Terminal route or budget differs')
            within(history[-1]['U'], result['U'], 'Archived terminal objective differs')
            artifact = list(history)
            if (mid := result.get('midpoint')) is not None and mid['candidate'] is not None:
                artifact.append(mid['candidate'])
            for state in artifact:
                actual = task.evaluate(state['routes'], audit=True)['net_benefit_U']
                within(actual,state['U'],'Existing trajectory differs under strict original data')
                counts += 1
                routes += len(state['routes'])
                max_error = max(max_error, abs(actual-state['U']))
        records.append(dict(case=b['case'], source=b['source'], seed=b['seed'], phases=phases(raw)))
    by_case = {c:group([r for r in records if r['case']==c]) for c in sorted(identities)}
    by_source = {g:group([r for r in records if r['source']==g]) for g in ('GH','XTW')}
    balanced = {a:{k:fmean(v[a][k] for v in by_source.values()) for k in by_source['GH'][a]}
                for a in ('economic','v1')}
    flipped = [r for r in records if r['phases']['economic']['after_module']>EPS
               and r['phases']['economic']['final']<-EPS]
    write(HERE/'diagnosis200.json',dict(status='PASS', cases=len(by_case), paired_seeds=len(records),
          endpoints=len(records)*3, strict_state_records=counts, strict_routes=routes, max_error_U=max_error,
          balanced=balanced, by_source=by_source, by_case=by_case, leads_lost_after_module=flipped, records=records))
    print(balanced, flush=True)


if __name__ == '__main__':
    main()
