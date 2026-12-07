"""Price matched suffix actions from the fresh full60 single-level parent bank."""

import argparse
from functools import partial
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter,process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT / r) for r in ('round130','round127','round107')]
from full_hierarchy import SEED,history_parent
from paid_hierarchy import construct,endpoint
from paid_switch import EPS,audit,core,np,panel_for,triple_arm

MODES=('triple','one_level','cyclic_second')
GRAPH=partial(endpoint,construct=construct)


def donors():
    folder=ROOT/'round130/actual01'
    receipt=core.read(folder/'complete.json')
    if (receipt['status'],receipt['endpoints'])!=('COMPLETE',16):
        raise ValueError('Fresh complete full60 hierarchy matrix is required')
    for path in sorted(folder.glob('*/one_level.json')):
        row=core.read(path)
        if (row['mode'],row['seed'],row['N'],row['seconds'])!=('one_level',SEED,500,60.):
            raise ValueError('Wrong registered parent identity')
        trace=row['graph_telemetry']
        parent=history_parent(row,trace['triple_return_s'])
        if abs(parent['U']-trace['graph_parent_U'])>EPS or trace['graph_candidate'] is None:
            raise ValueError('Archived candidate state does not match the saved graph opening')
        state=dict(U=parent['U'],routes=tuple(map(tuple,parent['routes'])),global_elapsed_s=0.)
        yield dict(source=row['source'],case=row['case'],identity=row['identity'],source_file=path.relative_to(ROOT).as_posix(),
                   original_selected_s=parent['global_elapsed_s'],original_graph_open_s=trace['triple_return_s'],state=state)


def group(rows):
    names=MODES[:-1]
    mean={m:fmean(r['arms'][m]['gain_U'] for r in rows) for m in MODES}
    contrasts={m:[r['arms']['cyclic_second']['gain_U']-r['arms'][m]['gain_U'] for r in rows] for m in names}
    scale={m:dict(delta_U=fmean(values),wins=sum(v>EPS for v in values),losses=sum(v<-EPS for v in values))
           for m,values in contrasts.items()}
    both=sum(min(values)>EPS for values in zip(*contrasts.values()))
    late={m:sum(not r['arms'][m]['graph_candidate']['timely'] for r in rows) for m in MODES[1:]}
    return dict(mothers=len(rows),mean_U=mean,contrasts=scale,both_wins=both,late_graph=late,
                graph_ms={m:1e3*fmean(r['arms'][m]['graph_s'] for r in rows) for m in MODES[1:]})


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t,t_cpu=perf_counter(),process_time()
    bank=list(donors())
    if len(bank)!=8:
        raise ValueError('The fresh bank must have the eight pure single-level donors')
    if smoke:
        bank=[next(d for d in bank if d['source']==s) for s in ('GH','XTW')]
    output.mkdir(parents=True,exist_ok=False)
    t_warm=perf_counter()
    d=bank[0]
    task,*_=panel_for(d['source']).task(d['case'],500)
    triple_arm(task,d['state'])
    for arm in MODES[1:]:
        GRAPH(task,d['state'],arm)
    warm_s=perf_counter()-t_warm
    core.write(output/'plan.json',dict(cpu=cpu,smoke=smoke,arms=MODES,parent_files=[d['source_file'] for d in bank]))
    rows=[]
    for i,d in enumerate(bank):
        panel=panel_for(d['source'])
        task,*_=panel.task(d['case'],500)
        verifier,*_=panel.task(d['case'],500)
        if task.identity()!=d['identity'] or verifier.identity()!=d['identity']:
            raise ValueError('Original strict route case identity changed')
        order=np.random.default_rng([72671,i]).permutation(MODES).tolist()
        arms={}
        for m in order:
            out=triple_arm(task,d['state']) if m=='triple' else GRAPH(task,d['state'],m)
            with core.operation_scope(verifier):
                out['audits']=audit(verifier,d['state'],out)
            arms[m]=out
        row=dict(d,arm_order=order,arms=arms)
        core.write(output/f"{d['source']}_{d['case']}_{SEED}.json",row)
        rows.append(row)
        print(d['source'],d['case'],{m:round(out['gain_U'],5) for m,out in arms.items()},flush=True)
    stats={s:group([r for r in rows if r['source']==s]) for s in ('GH','XTW')}
    gate=all(x['both_wins']>=2 and not any(x['late_graph'].values())
             and all(a['delta_U']>EPS for a in x['contrasts'].values()) for x in stats.values())
    core.write(output/'summary.json',dict(status='COMPLETE',endpoints=3*len(rows),gate=gate,stats=stats,
        audits=sum(a['audits'] for r in rows for a in r['arms'].values()),cpu=cpu,
        wall_s=perf_counter()-t,cpu_s=process_time()-t_cpu,warm_s=warm_s))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
