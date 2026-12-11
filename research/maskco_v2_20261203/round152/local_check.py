"""Recompute returned ends from the local original orders and export phase deltas."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import fmean,median

from experiment import HERE,METHODS,GRAPH_METHODS,core,initial_fleet,phase_diff


def summarize(rows):
    return {
        arm:dict(accepted=sum(r['arms'][arm]['midpoint']['committed'] for r in rows),
                 timely=sum(r['arms'][arm]['midpoint']['timely'] for r in rows),
                 triggered_s=median(r['arms'][arm]['midpoint']['opened_s'] for r in rows),
                 min_forwards_after=min(r['arms'][arm]['midpoint']['forwards_after'] for r in rows),
                 phase_delta_U={key:fmean(phase_diff(r,arm,'economic')[key] for r in rows)
                                for key in ('parent_U','module_U','continued_U','terminal_U')})
        for arm in GRAPH_METHODS
    }


def check(mode):
    returned=HERE/f'{mode}_return01'
    directory=returned/'formal01'
    model=core.read(directory/'summary.json')
    last=core.read(HERE/f'{mode}_final01.json')['after']['formal']
    if (model['status']!='PASS' or model['endpoints']!=120 or
            {k:v for k,v in model.items() if k!='records'}!=last or
            (returned/'batch.exit').read_text().strip()!='0'):
        raise ValueError('The returned artifacts differ from a complete audited result')
    typ,_=core.task_module()
    terminal_count=0
    maximum=0.
    for block in model['records']:
        task=typ(block['case'])
        raw=core.read(directory/'blocks'/f"{block['key']}.json")
        initial=initial_fleet(task,block)
        if raw['identity']!=task.identity() or core.fleet(raw['initial_routes'])!=initial:
            raise ValueError('The original orders or paired initial solution differ')
        for arm in raw['arms'].values():
            if core.fleet(arm['initial_routes'])!=initial or arm['cpu_affinity']!=[block['cpu']]:
                raise ValueError('The paired initial solution or CPU differs')
            actual=task.evaluate(arm['routes'],audit=True)['net_benefit_U']
            core.within(actual,arm['U'],'The original orders yield a different terminal score')
            maximum=max(maximum,abs(actual-arm['U']))
            terminal_count+=1
    if terminal_count!=model['endpoints']:
        raise ValueError('The local endpoint check is incomplete')
    groups={'all':model['records']}
    if mode=='replay':
        ids=[r for r in model['records'] if r['lost_day']]
        groups.update({case:[r for r in ids if r['case']==case] for case in sorted({r['case'] for r in ids})})
        groups['BE_WE_72982']=[r for r in ids if r['case']=='vrppdl_be_we_2_f_p100' and r['seed']==72982]
    out=dict(status='PASS',endpoints=terminal_count,max_error_U=maximum,
             phase_summary={label:summarize(rows) for label,rows in groups.items()},
             arm_mean_U={arm:fmean(r['arms'][arm]['U'] for r in model['records'])
                         for arm in (METHODS if mode=='replay' else ('v1',*METHODS))})
    core.write(HERE/f'{mode}_local01.json',out)
    print(out)


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('replay','online'))
    check(parser.parse_args().mode)
