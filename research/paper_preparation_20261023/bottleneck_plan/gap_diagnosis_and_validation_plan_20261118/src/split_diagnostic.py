"""Paired full and bounded split scans on archived call sources."""
from contextlib import ExitStack
import time


def run_sources(root,out,plan,quota,ticket,deadline,ledger,runtime):
    from canonical_split_runtime import read,write,protection
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    from route_split import scan
    from diagnostic_worker import make_terminal
    cells={c['id']:c for c in plan['cells']}
    for source in read(root/'sources.json'):
        cell=cells[source['id']]
        if time.perf_counter()+5>deadline-plan['post_s']:
            raise TimeoutError('Source and post reserve unavailable')
        began=time.perf_counter()
        with protection(5,began+5),ticket(quota,cell) as (folder,bridge,meter),ExitStack() as stack:
            task=ProfitTask(cell['case'],fold=0,role='validation')
            cached=instrument(task,bridge,meter,stack)
            runtime.begin(cell['id'],'split_source',0,deadline=began+5)
            results={}
            for bounded in source['order']:
                cached.cache_clear()
                result=scan(task,source['routes'],source['score']['net_benefit_U'],
                    start=began,deadline=began+4.8,bounded=bounded)
                if not bounded and not result['complete_scan']:
                    raise TimeoutError('Reference split enumeration incomplete')
                result['selected']=result['history'][-1] if result['history'] else dict(
                    routes=source['routes'],score=source['score'],elapsed_s=time.perf_counter()-began)
                results['bounded' if bounded else 'exhaustive']=result
            events=[results[k]['selected'] for k in ('exhaustive','bounded')]
            exact=events[0]['score']['net_benefit_U'];limited=events[1]['score']['net_benefit_U']
            if limited>exact+1e-7:
                raise ValueError('Bounded split exceeds complete domain optimum')
            terminal=make_terminal(task,cell,events,began,split_diagnostic=results,
                source_U=source['score']['net_benefit_U'],counts=dict(meter.count),
                phase_seconds=dict(meter.seconds))
            write(folder/'terminal.json.gz',terminal,new=True)
            runtime.finish('COMPLETE')
        ledger['complete']+=1
        ledger['split_sources']=ledger.get('split_sources',0)+1
