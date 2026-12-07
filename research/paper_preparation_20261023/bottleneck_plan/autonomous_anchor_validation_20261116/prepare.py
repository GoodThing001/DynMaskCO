"""Freeze the existing research anchor for paired ALNS validation."""
import csv
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent;FIRST=ROOT.parent/'autonomous_5h_20261116';SECOND=ROOT.parent/'autonomous_gain_scaled_20261116';ONLINE=ROOT/'online'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    ONLINE.mkdir();previous=read(SECOND/'campaign_close.json')
    assert previous['status']=='COMPLETE' and previous['decision']=='STOP_SCREEN'
    for p in (FIRST/'online').iterdir():
        if p.is_file() and (p.suffix=='.py' or p.name in read(FIRST/'online/locked_modules.json')):shutil.copyfile(p,ONLINE/p.name)
    shutil.copyfile(FIRST/'online/locked_modules.json',ONLINE/'locked_modules.json')
    auth=dict(read(FIRST/'authorization.json'),scope='固定初始研究锚点STANDARD对同期ALNS的新种子和条件保留几何验证；不运行失败候选',
        parent_authorization=str(FIRST/'authorization.json'),prior_wall_used_s=previous['wall_used_s'],prior_cycles=['autonomous_5h_20261116','autonomous_gain_scaled_20261116'])
    put(ROOT/'authorization.json',auth)
    old=read(FIRST/'budget_request.json')
    budget=dict(old,name='AUTONOMOUS_ANCHOR_VALIDATION_20261116',allocation_s=dict(preparation=9000,screen=4600,confirm=3800,closing=600),
        candidate_variants=[],reference_variant='STANDARD',maximum_cells=120,maximum_stage_submissions=2,prior_stage_submissions=2,
        prior_wall_used_s=previous['wall_used_s'],preparation_includes_prior_cycles=True,maximum_total_cells_in_five_hours=222,
        implementation_status='BOUND_PENDING_PREFLIGHT',stages={})
    for phase,seeds in [('screen',[22200,22201,22202]),('confirm',[22300,22301,22302])]:
        stage=dict(old['stages']['screen' if phase=='screen' else 'confirm'])
        if phase=='confirm':stage.update(cells=54,wall_s=3800,worker_s=3600,shell_s=3630,allocation=dict(qualification=60,cells=3456,post=80,worker_overhead=64,shell_margin=30,recovery=80,local_close=30))
        arms=['ALNS','STANDARD']
        stage['cell_limits']={a:old['stages']['dev']['cell_limits'][a] for a in arms}
        stage['post_limits']={a:old['stages']['dev']['post_limits'][a] for a in arms}
        oldrows=list(csv.DictReader((FIRST/'online'/f'matrix_{phase}.csv').open(encoding='utf-8')))
        cases=list(dict.fromkeys((r['geometry'],r['case']) for r in oldrows));rows=[];rng=random.Random('anchor-validation-20261116-'+phase)
        for seed in seeds:
            for geo,case in cases:
                order=arms.copy();rng.shuffle(order)
                for arm in order:rows.append(dict(id=f'AV_{phase}_{case}_{seed}_{arm}',case=case,geometry=geo,block_seed=seed,arm=arm,seconds=60,search_seed=seed*10))
        assert len(rows)==stage['cells']
        with (ONLINE/f'matrix_{phase}.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        keys=list(stage['pools']);stage['pools']={k:stage['load_limits'].get(k,0)+sum(stage['cell_limits'][r['arm']].get(k,0)+stage['post_limits'][r['arm']].get(k,0) for r in rows) for k in keys}
        budget['stages'][phase]=stage
    budget['request_pools']={k:sum(s['pools'][k] for s in budget['stages'].values()) for k in keys}
    budget['total_route_request_pools']=sum(budget['request_pools'].values())
    for folder in (ROOT,ONLINE):put(folder/'budget_request.json',budget)
    p=ONLINE/'stage_plan.py';s=p.read_text(encoding='utf-8').replace("selected=read(HERE/'selected.json')['variant'] if phase!='screen' else None","selected=None")
    s=s.replace('_autonomous5h_','_anchor_validation_').replace('autonomous5h_{phase}','anchor_validation_{phase}');p.write_text(s,encoding='utf-8')
    p=ONLINE/'dispatch.py';s=p.read_text(encoding='utf-8').replace('_autonomous5h_','_anchor_validation_')
    a=s.index('def activation_checks(');b=s.index('\ndef run_stage',a)
    s=s[:a]+'''def activation_checks(phase):
    if phase not in ('screen','confirm'):raise ValueError('Unknown anchor-validation phase')
    if read(HERE.parent/'preflight.json')['status']!='PASS':raise ValueError('Preflight required')
    if phase=='confirm':
        screen=read(HERE/'screen/summary.json')
        if (screen['status'],screen['decision'])!=('COMPLETE','RUN_CONFIRMATION'):raise RuntimeError('Complete anchor development gate required')
    for name in read(HERE/'locked_modules.json'):
        if (HERE/name).read_bytes()!=(BASE/'autonomous_5h_20261116/online'/name).read_bytes():raise ValueError('Fixed initial anchor changed: '+name)

''' +s[b:]
    p.write_text(s,encoding='utf-8')
    for name in ('launch.ps1','observe_existing.py'):shutil.copyfile(FIRST/name,ROOT/name)
    s=(FIRST/'dispatch.py').read_text(encoding='utf-8').replace('18000-2600','18000-9000').replace("('screen','dev','confirm')","('screen','confirm')")
    s=s.replace("{'screen':'RUN_DEVELOPMENT','dev':'RUN_CONFIRMATION','confirm':'CONFIRMATION_SUPPORTED'}","{'screen':'RUN_CONFIRMATION','confirm':'CONFIRMATION_SUPPORTED'}")
    a=s.index("            if phase=='screen':");b=s.index('    except BaseException:',a);s=s[:a]+s[b:]
    (ROOT/'dispatch.py').write_text(s,encoding='utf-8')
    print(json.dumps(dict(status='BOUND',deadline=auth['deadline_utc'],allocation=budget['allocation_s'],cells=120,request_cap=budget['total_route_request_pools']),indent=2))

if __name__=='__main__':main()
