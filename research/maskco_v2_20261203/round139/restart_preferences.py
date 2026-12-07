"""Train phase-aware oracle-paid ALNS restart preferences with geometry holdouts."""

import argparse
from itertools import product
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'round128'))
import learn_timing as model
from learn_timing import EPS,core,np

MODES=('alns_restart','one_level','cyclic_second')
STAGE_OPTIONS=tuple(product(range(len(MODES)),repeat=2))


def load(archive):
    done=core.read(archive/'summary.json')
    if (done['status'],done['parents'],done['endpoints'],done['learning_gate'])!=('COMPLETE',36,108,True):
        raise ValueError('The early ALNS development bank has not met its source-level headroom gate')
    rows=[]
    for path in sorted(archive.glob('*.json')):
        if path.name in ('plan.json','summary.json'):
            continue
        row=core.read(path)
        x=row['features']
        n=row['N']
        phase=int(row['stage']>10.)
        state=np.asarray([1.,phase,x['age_s'],x['recent_acceptances'],np.log1p(x['recent_gain_U']/n),
            np.log1p(x['gain_since_start_U']/n),x['routes']/n,x['mean_length'],x['sd_length'],
            x['max_length'],x['singleton_share'],n/500.])
        rows.append(dict(case=row['case'],source=row['source'],seed=row['seed'],phase=row['stage'],N=n,
                         features=np.kron(np.eye(len(MODES)),state[None,:]),
                         options=[p[phase] for p in STAGE_OPTIONS],
                         value=np.asarray([row['arms'][m]['gain_U'] for m in MODES])))
    return rows


def run(archive,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    t=perf_counter()
    rows=load(archive)
    output.mkdir(parents=True,exist_ok=False)
    weights=output/'weights'
    weights.mkdir()
    summaries,folds={},[]
    with patch.object(model,'MODES',MODES):
        for axis in model.AXES:
            outcomes,parts=model.outer(rows,axis,weights)
            folds.extend(parts)
            summaries[axis]={s:model.estimate([r for r in outcomes if r['source']==s]) for s in ('GH','XTW','VRPPDL')}
            core.write(output/f'{axis}_predictions.json',outcomes)
    gate=all(summaries[a][s]['delta_U']>EPS and summaries[a][s]['wins']>=2
             for a in model.AXES for s in ('GH','XTW'))
    core.write(output/'folds.json',folds)
    core.write(output/'summary.json',dict(status='COMPLETE',parents=len(rows),outer_folds=len(folds),
        weight_files=len(folds)*2,gate=gate,summaries=summaries,cpu=cpu,wall_s=perf_counter()-t))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,default=ROOT/'round138/paid01')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.archive,a.output,a.cpu)
