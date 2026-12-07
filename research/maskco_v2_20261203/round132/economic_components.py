"""Reprice the physical components behind the matched strict 60-second endpoints."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ('round102','round73')]
from full_match import core, panel_for
from freight_full import development_entries

EPS = 1e-6
ARMS = {'200':('pair','four','all_seams'),'500':('triple','four','all_seams')}
FIELDS = ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
DELTAS = ('gain_U','quality_saving_U','distance_saving_U','cold_saving_U','vehicle_delta','distance_km_saved')


def score(task, path):
    row = core.read(path)
    result = task.evaluate(tuple(map(tuple,row['routes'])), audit=True)
    if (row['identity'] != task.identity() or not result['independently_audited']
            or abs(result['net_benefit_U']-row['U']) > EPS or row['seconds'] != 60.):
        raise ValueError('The original task could not verify the archived full-clock endpoint')
    return {k:result[k] for k in FIELDS}


def decompose(control, new, distance_price):
    net = new['net_benefit_U']-control['net_benefit_U']
    quality = control['quality_loss_value_U']-new['quality_loss_value_U']
    distance = control['distance_km']-new['distance_km']
    cold = control['refrigeration_cost_U']-new['refrigeration_cost_U']
    monetary_distance = distance_price*distance
    if abs(net-quality-monetary_distance-cold)>EPS:
        raise ValueError('Component changes do not explain the strict cold-chain economic difference')
    return dict(gain_U=net,quality_saving_U=quality,distance_saving_U=monetary_distance,cold_saving_U=cold,
                vehicle_delta=new['used_vehicles']-control['used_vehicles'],distance_km_saved=distance)


def run(output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    t=perf_counter()
    rows=[]
    for size, round_number, count in ((200,121,30),(500,122,24)):
        folder = ROOT / f'round{round_number}' / 'actual01'
        receipt = core.read(folder/'complete.json')
        if (receipt['status'],receipt['endpoints']) != ('COMPLETE',count):
            raise ValueError('Complete full-clock evidence is required')
        for target in sorted(folder.glob('*/all_seams.json')):
            cell=core.read(target)
            case=cell['case']
            source='VRPPDL' if size==200 else cell['source']
            subcohort=development_entries()[case]['country'] if size==200 else source
            panel=panel_for(source)
            task,_,_=panel.task(case,size)
            names=ARMS[str(size)]
            assessments={m:score(task,target.parent/f'{m}.json') for m in names}
            price=task.c['money']['distance_U_per_km']
            difference={a:decompose(assessments[a],assessments[names[-1]],price) for a in names[:-1]}
            rows.append(dict(N=size,subcohort=subcohort,case=case,source=source,seed=cell['seed'],
                             directory=target.parent.relative_to(ROOT).as_posix(),components=assessments,difference=difference))
    estimates={}
    for cohort in ('BE','NL','GH','XTW'):
        group=[r for r in rows if r['subcohort']==cohort]
        estimates[cohort]={m:{k:fmean(r['difference'][m][k] for r in group) for k in DELTAS}
                            for m in group[0]['difference']}
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'components.json',dict(status='COMPLETE',endpoints=3*len(rows),cpu=cpu,
        estimates=estimates,rows=rows,wall_s=perf_counter()-t))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.output,a.cpu)
