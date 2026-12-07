"""The single registered mask20 data collection; never trains or runs a solver."""
import argparse
from dataclasses import asdict
import importlib.metadata as md
import json
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E,configure_imports
configure_imports(('static_profit',))
from experiment_scope import current_scope,artifact_json,require_case
from profit_core import ProfitTask,partial_batch,digest
from profit_preference import partial,canonical
from preference_collection import (CASES,ARMS,Meter,CollectionLimit,metered_task,audited,reconstruct,context_analysis,admission)


def dump(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)


def forbidden(*a,**k):raise AssertionError('collection only: no initialization, training or trajectory search')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    meter=Meter();a.out.mkdir(parents=True,exist_ok=False)
    plan=json.loads(a.plan.read_text(encoding='utf-8'));assert digest(a.plan)==a.plan.with_suffix('.sha256').read_text().split()[0]
    assert plan['status']=='ACTIVE_COLLECTION_ONLY' and len(plan['contexts'])==26
    scope=current_scope();assert scope.allowed==frozenset((0,'train',c) for c in CASES)
    assert scope.operations==frozenset(('infer','search'))
    for spec in plan['contexts']:
        require_case(spec['case'],0,'train');assert len(set(spec['removed']))==len(spec['removed'])==20
    import jax
    from profit_neural import load_checkpoint,CompiledPredictor,predict,Trainer
    import profit_search
    assert jax.default_backend()=='gpu';jax.config.update('jax_default_matmul_precision','highest')
    contexts=[];attempts=0;forwards=0;status='FAILED';failure=None;load_s=None;current=None
    with patch.object(Trainer,'step',forbidden),patch.object(ProfitTask,'initial',forbidden),\
         patch.object(profit_search,'neural_search',forbidden),patch.object(profit_search,'alns_search',forbidden),patch.object(profit_search,'vns_search',forbidden):
        try:
            start=time.perf_counter();trainer,meta=load_checkpoint(plan['checkpoint']['path'])
            assert trainer.steps==1440 and meta['model']['variant']=='maskco_base'
            model=CompiledPredictor(trainer.model);jax.block_until_ready(model.state);load_s=time.perf_counter()-start
            teachers=artifact_json(E/plan['teachers'],'teachers');tasks={};sources={};caches={}
            for row in teachers:
                case=row['task']['case'];assert row['task']['condition']==plan['condition']
                task=ProfitTask(case,fold=0,role='train',**plan['condition']);assert task.identity()==row['task']
                caches[case]=metered_task(task,meter);tasks[case]=task
                source=tuple(tuple(r) for r in row['routes']);sources[case]=source
                score,ind=audited(task,source,meter)
                for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality'):
                    assert abs(score[k]-row['evaluation'][k])<=1e-7,k
                dump(a.out/f'source_{case}.json',dict(task=task.identity(),routes=source,score=score,independent=ind))
            for ci,spec in enumerate(plan['contexts']):
                meter.check();task=tasks[spec['case']];source=sources[spec['case']]
                current=dict(index=ci,spec=spec,source_routes=source,candidates=[],feature_s=None,forward_s=None)
                contexts.append(current);t=time.perf_counter()
                batch,visible=partial_batch(task,source,spec['removed'],'maskco_base')
                current['feature_s']=time.perf_counter()-t;inputs={k:batch[k] for k in ('features','adjacency','timestep')}
                original_inputs={k:v.copy() for k,v in inputs.items()}
                meter.check();t=time.perf_counter();forwards+=1;logits=predict(model,inputs)
                current['forward_s']=time.perf_counter()-t;meter.check()
                np.savez_compressed(a.out/f'input_{ci:02d}.npz',**inputs,logits=logits,
                    source_targets=batch['targets'],row_weights=batch['row_weights'],removed=spec['removed'])
                heat=logits-logits.max(axis=1,keepdims=True);heat=heat-np.log(np.exp(heat).sum(axis=1,keepdims=True));heat.setflags(write=False)
                distance=-np.asarray(task.ins['distance'],dtype=np.float64);distance.setflags(write=False)
                for arm,name in enumerate(ARMS):
                    meter.begin_repair();begin=meter.now();caches[spec['case']].cache_clear()
                    before=meter.snapshot();attempts+=1
                    result=dict(context=ci,candidate_index=arm,arm=name,valid=False,routes=None,score=None,independent=None,
                        status='STARTED',stats={},shortlists=[],insertions=[],started_total_s=begin-meter.start)
                    current['candidates'].append(result)
                    try:
                        routes=reconstruct(task,visible,spec['removed'],distance if arm==7 else heat,
                            meter=meter,context=ci,arm=arm,stats=result['stats'],shortlists=result['shortlists'],steps=result['insertions'])
                        result['routes']=routes
                        assert partial(routes,spec['removed'])==canonical(visible)
                        meter.candidate();result['stats']['terminal_full_evaluations']=1
                        score,ind=audited(task,routes,meter)
                        for k in inputs:np.testing.assert_array_equal(inputs[k],original_inputs[k])
                        assert source==sources[spec['case']]
                        meter.check();result.update(valid=True,status='AUDITED_WITHIN_CAP',score=score,independent=ind,
                            route_timelines=[asdict(meter.last_results[tuple(r)]) for r in routes],audit_completed_s=meter.now()-begin)
                    except CollectionLimit as exc:
                        result.update(status='STOP_LIMIT',failure=str(exc));raise
                    except ValueError as exc:
                        result.update(status='INVALID_CANDIDATE',failure=str(exc))
                    finally:
                        result['elapsed_s']=meter.now()-begin;after=meter.snapshot()
                        result['counters']=dict(exact_candidate_requests=meter.candidate_requests,
                            route_requests=after['route_requests']-before['route_requests'],
                            cache_misses=after['cache_misses']-before['cache_misses'],cache_hits=after['cache_hits']-before['cache_hits'])
                        meter.repair_end=float('inf');meter.candidate_requests=0
                        dump(a.out/f'candidate_{ci:02d}_{arm}.json',result)
                    meter.check()
                current['analysis']=context_analysis(current['candidates'],logits)
                dump(a.out/f'context_{ci:02d}.json',current)
                print(json.dumps(dict(context=ci,case=spec['case'],valid=current['analysis']['valid_candidates'],
                    unique=current['analysis']['unique_candidates'],pairs=current['analysis']['learnable_pairs'],near10=current['analysis']['near10_context'],
                    route_requests=meter.requests,forwards=forwards)),flush=True)
            status='COMPLETE_COLLECTION'
        except CollectionLimit as exc:
            status='STOP_LIMIT';failure=str(exc)
        except Exception as exc:
            status='FAILED';failure=type(exc).__name__+': '+str(exc);dump(a.out/'failure.json',dict(error=failure,traceback=traceback.format_exc()))
        finally:
            for ctx in contexts:
                if 'analysis' not in ctx:
                    p=a.out/f"input_{ctx['index']:02d}.npz"
                    ctx['analysis']=context_analysis(ctx['candidates'],np.load(p)['logits']) if p.exists() else context_analysis([],np.zeros((101,101)))
                    dump(a.out/f"context_{ctx['index']:02d}.json",ctx)
            gate=admission(contexts,complete=status=='COMPLETE_COLLECTION' and len(contexts)==26 and attempts==208 and forwards==26)
            dump(a.out/'admission.json',gate)
            dump(a.out/'completion.json',dict(status=status,failure=failure,attempts=attempts,
                completed_reconstructions=sum(r['routes'] is not None for c in contexts for r in c['candidates']),
                valid_candidates=sum(r['valid'] for c in contexts for r in c['candidates']),forwards=forwards,training_updates=0,
                trajectory_search_calls=0,checkpoint_load_s=load_s,requests=meter.snapshot(),gate=gate,
                versions={n:md.version(n) for n in ('jax','jaxlib','numpy','flax','optax')},
                devices=[str(d) for d in jax.devices()],cpu_affinity=sorted(os.sched_getaffinity(0))))
    if status!='COMPLETE_COLLECTION':raise SystemExit(124 if status=='STOP_LIMIT' else 1)


if __name__=='__main__':main()
