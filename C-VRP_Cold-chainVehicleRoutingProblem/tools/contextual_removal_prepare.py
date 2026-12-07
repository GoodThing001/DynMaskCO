"""Lock the finite campaign inputs, implementation choices and payload files."""
import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile
import hashlib

ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/contextual_removal_campaign_20261027'
OLD=E/'results/static_delivery/economic_destroy_region_20261025/b02'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/contextual_removal_campaign_20261027/attempt01'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def prepare():
    import psutil
    state=read(OUT/'campaign_state.json')
    state['engineering_repairs_used']=2
    state['repair_records'].append(dict(id=2,phase='bundled resource detector recommendation export',
        failure="KeyError available_gb before numeric work",repair='explicit psutil RAM/CPU plus standard-library disk snapshot; bundled detector unchanged'))
    save(OUT/'campaign_state.json',state)
    p=psutil.Process();p.cpu_affinity([p.cpu_affinity()[0]])
    save(OUT/'local_resources.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        cpu_affinity=p.cpu_affinity(),available_ram_gib=psutil.virtual_memory().available/2**30,
        free_disk_gib=shutil.disk_usage(str(OUT)).free/2**30,python=sys.executable,
        environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','CUDA_VISIBLE_DEVICES')}))
    rows=[];groups={};histories={}
    with (E/'results/static_delivery/archival_removal_ranking_20261026/a02/admitted_candidates.jsonl').open(encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            if not r['group_supported']:continue
            gid=r['source_group']
            if gid not in groups:
                ref=r['observations'][0]['source_record'];filename=ref.split('#')[0].split('/')[-1]
                if filename not in histories:histories[filename]=read(OLD/'outputs/cells'/filename)
                index=int(ref.split('#history/')[1].split(';')[0]);event=histories[filename]['history'][index]
                groups[gid]=dict(id=gid,case=r['case'],origin='old',routes=event['routes'],source_score=event['score'],
                    source_reference=ref,candidates=[])
            groups[gid]['candidates'].append({k:r[k] for k in ('removed','labels','target','source_money','vehicles','source_vehicles','x','refs','observations')})
    assert len(groups)==146 and sum(len(g['candidates']) for g in groups.values())==15864
    save(OUT/'archive_groups.json',list(groups.values()))
    selection=[]
    for case in ('r101','r201','rc101','rc201'):
        events=[];seen=set()
        # The fixed concatenation of the two archived U histories is independent of scores.
        for seed in (1006,1007):
            h=read(OLD/f'outputs/cells/{case}_{seed}_wall60_U.json')
            for index,event in enumerate(h['history']):
                key=tuple(sorted(tuple(r) for r in event['routes']))
                if key in seen:continue
                seen.add(key);events.append(dict(case=case,routes=event['routes'],source_score=event['score'],
                    source_reference=f'{case}_{seed}_wall60_U.json#history/{index}'))
        if len(events)<16:raise ValueError('fewer than16 distinct accepted sources: '+case)
        indices=[round(j*(len(events)-1)/15) for j in range(16)]
        assert len(set(indices))==16
        for j,index in enumerate(indices):selection.append(dict(events[index],id=f'new_{case}_{j:02d}',origin='new'))
    save(OUT/'v2_locked_sources.json',selection)
    inventory=read(ROOT/'research/paper_preparation_20261023/bottleneck_plan/acceptance_utility_target_variant_prepared_20261027/reference_inventory.json')
    save(OUT/'inherited_split_inventory.json',inventory)
    scope=read(OLD/'scope.json');scope['scope_id']='contextual-removal-campaign-20261027'
    scope['operations']=['initialize','warmup','infer','search','train'];save(OUT/'scope.json',scope)
    plan=read(OLD/'execution.json')
    spec=dict(campaign='contextual_removal_20261027',authorization='AUTHORIZED_CONTINUOUS_TRAIN_ONLY',
        remote=REMOTE,deadline_utc='2026-10-27T09:58:00+00:00',implementation_deadline_utc='2026-10-27T03:58:00+00:00',
        checkpoint_reference=plan['checkpoint_reference'],warmup_context=plan['warmup_context'],
        cases=['r101','r201','rc101','rc201'],runtime=None,
        limits=dict(end_to_end_s=28800,implementation_s=7200,gpu_s=14400,resource_wait_s=1800,
            fits=48,updates=19200,fit_s=120,fit_total_s=5400,labels=512,label_s=2,label_total_s=1800,
            cells=88,cell_core_s=60,cell_outer_s=75,forwards=200000,cell_requests=3000000,
            core_requests=180000000,post_strict=2000000,independent=2000000,total_requests=184000000,
            memory_gib=4,output_gib=10,load_s=1800,post_s=3600),
        mathematical_choices=dict(dtype='float64 for small model and features; original neural float32 highest inference',
            customer_margin='completion quality minus frozen minimum, unnormalised retention units',
            position='one-based source position divided by route length+1',
            age='completion minus normative departure',remaining_window='original due minus source service start',
            nominal='sum original100 customer masses times frozen nominal price',
            initialization='independent Gaussian Xavier sqrt(2/(fan_in+fan_out)); zero biases; each fit starts fresh',
            optimizer='Adam beta1=.9 beta2=.999 eps1e-8; coupled L2 1e-4 all parameters before global clip1; lr1e-3',
            target_scale='training side case/origin/group equally weighted RMS group-centred acceptable gain; zero ->1',
            batch='4 iid draws: origin uniform (.5/.5 inV2), train case uniform, source uniform; retain every candidate',
            model_seed=[6100,6101],sampling_seed='model seed+10000; paired across arms',
            permutation_seed='7100+heldout case index; fixed source order; entire label/cost tuple',
            topology='exact original four features, no rounding; verified against stored x',
            N_static_customer_columns=[0,13,14,15],N_topology_columns=[0,1,2,3],
            online_pool='8 distinct unordered uniform10 subsets, rejection only exact duplicates; no outcome filtering',
            online_streams='B original default_rng(search_seed); pools default_rng(seed); choice default_rng(seed+100000)',
            v2_source_order='concatenate U1006 then U1007 accepted histories; first occurrence unique unordered route-set; round(j*(n-1)/15)',
            v2_sets='8 distinct uniform10 subsets per source; one rng5100+case_index carried across16sources',
            tie='exact prediction equality, uniform among tied maxima, independent choice RNG',
            offline_isolation='reuse original a02 train group IDs; V2 remove source/candidate overlaps using original route-set signatures',
            online_order='case-major, seed-major; rotate B/Q/C/ALNS by block modulo4; confirmation rotate B/C/ALNS modulo3'),
        old_base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED')
    save(OUT/'execution_locked.json',spec)
    (OUT/'README.md').write_text('# 状态条件化经济移除价值模型\n\n状态：IMPLEMENTING。用户授权的连续train-only研发；既有STOP、METHOD_FINAL、12终点及基础16/5/4/4不变。\n\n实际配方见execution_locked.json；146源组/15864候选、V2的64源及继承划分已锁定。工程启动故障及成本见campaign_state.json。\n',encoding='utf-8')

if __name__=='__main__':prepare()
