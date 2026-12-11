"""Select the registered archived parents and decompose their original trajectories."""

from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round142'))
from runner import fleet,read,task_module,within,write

FIELDS = ('parent_delta_U','direct_graph_gain_U','module_delta_U','resumed_delta_U','terminal_delta_U')


def aggregate(rows):
    return dict(blocks=len(rows),**{key:fmean(r[key] for r in rows) for key in FIELDS})


def main():
    out=HERE.parent/'round151/returned03/formal01'
    proof,plan=read(out/'summary.json'),read(out/'plan.json')
    if (proof['status'],proof['endpoints'],plan['confirmation_days_used'])!=('PASS',90,0):
        raise ValueError('Expected the complete original round151 development matrix')
    loss_days={case for case,delta in proof['contrasts']['economic']['by_day'].items() if delta<0}
    task_type,_=task_module()
    parents,rows=[],[]
    for block in plan['blocks']:
        raw=read(out/'blocks'/f"{block['key']}.json")
        task=task_type(block['case'])
        if task.identity()!=raw['identity']:
            raise ValueError('Original input differs')
        g,e=(raw['arms'][arm] for arm in ('graph','economic'))
        gm,em=g['midpoint'],e['midpoint']
        h=g['U']-e['U']
        early=gm['parent']['U']-em['parent']['U']
        middle=(gm['returned']['U']-gm['parent']['U'])-(em['returned']['U']-em['parent']['U'])
        late=(g['U']-gm['returned']['U'])-(e['U']-em['returned']['U'])
        within(early+middle+late,h,'The phase decomposition does not equal the terminal contrast')
        rows.append(dict(block,parent_delta_U=early,direct_graph_gain_U=gm['candidate']['U']-gm['parent']['U'],
                         module_delta_U=middle,resumed_delta_U=late,terminal_delta_U=h))
        if block['case'] not in loss_days and block['seed']!=72982:
            continue
        consumed=max(gm['opened_s'],em['opened_s'])
        for arm,m in (('economic',em),('graph',gm)):
            source=m['parent']
            within(task.evaluate(fleet(source['routes']),audit=True)['net_benefit_U'],source['U'],'Different registered parent')
            parents.append(dict(case=block['case'],country=block['country'],seed=block['seed'],
                                lost_day=block['case'] in loss_days,identity=raw['identity'],
                                key=block['key']+'_'+arm,parent_arm=arm,parent=source,epoch=m['epoch'],
                                charged_prefix_s=consumed,seconds=60-consumed))
    if len(parents)!=40 or len(loss_days)!=5:
        raise ValueError('Expected 20 blocks with 40 parents and five observed losing days')
    days=defaultdict(list)
    for row in rows:
        days[row['case']].append(row)
    cohorts={
        'losing_days':[r for r in rows if r['case'] in loss_days],
        'Belgium':[r for r in rows if r['country']=='BE'],
        'seed72982':[r for r in rows if r['seed']==72982],
        'Belgium_seed72982':[r for r in rows if r['country']=='BE' and r['seed']==72982],
    }
    write(HERE/'parents.json',parents)
    out=dict(loss_days=sorted(loss_days),by_day={d:aggregate(days[d]) for d in sorted(loss_days)},
             cohorts={name:aggregate(group) for name,group in cohorts.items()},records=rows)
    write(HERE/'trajectory_analysis.json',out)
    print(out['by_day'],out['cohorts'])


if __name__=='__main__':
    main()
