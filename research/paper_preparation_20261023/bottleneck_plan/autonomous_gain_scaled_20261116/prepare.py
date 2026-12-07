"""Prepare the second hypothesis cycle inside the original five-hour deadline."""
import csv
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent
FIRST=ROOT.parent/'autonomous_5h_20261116'
ONLINE=ROOT/'online'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    ONLINE.mkdir()
    oldbudget=read(FIRST/'budget_request.json');oldauth=read(FIRST/'authorization.json');firstclose=read(FIRST/'campaign_close.json')
    assert firstclose['status']=='COMPLETE' and firstclose['decision']=='STOP_SCREEN'
    for p in (FIRST/'online').iterdir():
        if p.is_file() and (p.suffix=='.py' or p.name in read(FIRST/'online/locked_modules.json')):shutil.copyfile(p,ONLINE/p.name)
    shutil.copyfile(FIRST/'online/locked_modules.json',ONLINE/'locked_modules.json')
    auth=dict(oldauth,scope='第二研究周期：GAIN_REHEAT新机制；首轮已完整STOP_SCREEN并保持原件；同一五小时窗口、同一绝对截止，无额度重置',
        parent_authorization=str(FIRST/'authorization.json'),prior_wall_used_s=firstclose['wall_used_s'],prior_request_totals=read(FIRST/'online/screen/summary.json')['request_totals'])
    put(ROOT/'authorization.json',auth)
    budget=dict(oldbudget,name='AUTONOMOUS_GAIN_SCALED_20261116',allocation_s=dict(preparation=6400,screen=2600,dev=4600,confirm=3800,closing=600),
        candidate_variants=['GAIN_REHEAT'],maximum_cells=156,maximum_total_cells_in_five_hours=222,
        maximum_stage_submissions=3,prior_stage_submissions=1,prior_wall_used_s=firstclose['wall_used_s'],
        preparation_includes_prior_cycle=True,implementation_status='BOUND_PENDING_PREFLIGHT',stages={})
    for phase,seeds in [('screen',[21900,21901]),('dev',[22000,22001]),('confirm',[22100,22101])]:
        source=oldbudget['stages'][phase]
        stage={k:v for k,v in source.items() if k not in ('cell_limits','post_limits','pools')}
        arms=['STANDARD','REHEAT','GAIN_REHEAT'] if phase=='screen' else ['ALNS','STANDARD','SELECTED']
        if phase=='screen':stage.update(cells=36,wall_s=2600,worker_s=2420,shell_s=2450,allocation=dict(qualification=60,cells=2304,post=60,worker_overhead=56,shell_margin=30,recovery=60,local_close=30))
        if phase=='confirm':stage.update(cells=54,wall_s=3800,worker_s=3600,shell_s=3630,allocation=dict(qualification=60,cells=3456,post=80,worker_overhead=64,shell_margin=30,recovery=80,local_close=30))
        stage['cell_limits']={a:oldbudget['stages']['dev']['cell_limits']['ALNS' if a=='ALNS' else 'STANDARD'] for a in arms}
        stage['post_limits']={a:oldbudget['stages']['dev']['post_limits']['ALNS' if a=='ALNS' else 'STANDARD'] for a in arms}
        oldrows=list(csv.DictReader((FIRST/'online'/f'matrix_{phase}.csv').open(encoding='utf-8')))
        cases=list(dict.fromkeys((r['geometry'],r['case']) for r in oldrows))
        if phase=='screen':cases=[x for x in cases if x[0] in {'XTW-n115','XTW-n125','XTW-n129','XTW-n134','XTW-n139','XTW-n143'}]
        rows=[];rng=random.Random('gain-scaled-20261116-'+phase)
        for seed in seeds:
            for geo,case in cases:
                order=arms.copy();rng.shuffle(order)
                for arm in order:rows.append(dict(id=f'AG_{phase}_{case}_{seed}_{arm}',case=case,geometry=geo,block_seed=seed,arm=arm,seconds=60,search_seed=seed*10))
        assert len(rows)==stage['cells']
        with (ONLINE/f'matrix_{phase}.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        keys=list(source['pools'])
        stage['pools']={k:stage['load_limits'].get(k,0)+sum(stage['cell_limits'][r['arm']].get(k,0)+stage['post_limits'][r['arm']].get(k,0) for r in rows) for k in keys}
        budget['stages'][phase]=stage
    budget['request_pools']={k:sum(s['pools'][k] for s in budget['stages'].values()) for k in keys}
    budget['total_route_request_pools']=sum(budget['request_pools'].values())
    for folder in (ROOT,ONLINE):put(folder/'budget_request.json',budget)
    p=ONLINE/'stage_plan.py';s=p.read_text(encoding='utf-8').replace('_autonomous5h_','_autonomous_gain_').replace('autonomous5h_{phase}','autonomous_gain_{phase}');p.write_text(s,encoding='utf-8')
    p=ONLINE/'dispatch.py';s=p.read_text(encoding='utf-8').replace('_autonomous5h_','_autonomous_gain_');p.write_text(s,encoding='utf-8')
    p=ONLINE/'ejection_worker.py';s=p.read_text(encoding='utf-8').replace("intervention = 'REHEAT' if variant=='REHEAT' else 'STANDARD'","intervention = variant if variant in ('REHEAT','GAIN_REHEAT') else 'STANDARD'")
    s=s.replace("('ALNS','STANDARD','RR_RESERVE','REHEAT')","('ALNS','STANDARD','REHEAT','GAIN_REHEAT')");p.write_text(s,encoding='utf-8')
    s=(FIRST/'dispatch.py').read_text(encoding='utf-8').replace('18000-2600','18000-6400').replace("('RR_RESERVE','REHEAT')","('GAIN_REHEAT',)")
    (ROOT/'dispatch.py').write_text(s,encoding='utf-8')
    for name in ('launch.ps1','write_results.py','observe_existing.py'):shutil.copyfile(FIRST/name,ROOT/name)
    print(json.dumps(dict(status='BOUND',deadline_utc=auth['deadline_utc'],allocation=budget['allocation_s'],maximum_new_cells=156,request_cap=budget['total_route_request_pools']),indent=2))

if __name__=='__main__':main()
