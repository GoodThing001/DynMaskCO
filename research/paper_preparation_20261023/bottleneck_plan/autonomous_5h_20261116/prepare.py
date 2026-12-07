"""Bind the bounded autonomous mechanism study to existing execution modules."""
import csv
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'second_slot_20261116'
ONLINE=ROOT/'online'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def put(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    ONLINE.mkdir()
    for p in (OLD/'online').iterdir():
        if p.is_file() and (p.suffix=='.py' or p.name in read(OLD/'online/locked_modules.json')):
            shutil.copyfile(p,ONLINE/p.name)
    shutil.copyfile(OLD/'online/locked_modules.json',ONLINE/'locked_modules.json')
    auth=read(ROOT/'authorization.json')
    budget=dict(status='AUTHORIZED',name='AUTONOMOUS_5H_20261116',approval_token=auth['token'],wall_s=18000,
        allocation_s=dict(preparation=2600,screen=4600,dev=4600,confirm=5600,closing=600),
        stages={},policies={'SPLIT':[[29,30],[58,59]]},component='FULL',feedback='RESET_BOTH',
        candidate_variants=['RR_RESERVE','REHEAT'],reference_variant='STANDARD',
        maximum_cells=213,maximum_stage_submissions=3,numerical_retries=0,training_runs=0,weight_loads=0,forwards=0,
        old_remaining_budget_reused=False,formal_test=False,method_final=False,
        started_utc=auth['started_utc'],deadline_utc=auth['deadline_utc'],implementation_status='BOUND_PENDING_PREFLIGHT')
    inherited=read(OLD/'budget_request.json')
    for phase,seeds,sourcephase in [('screen',[21600,21601],'screen'),('dev',[21700,21701],'screen'),('confirm',[21800,21801,21802],'confirm')]:
        template=inherited['stages'][sourcephase]
        stage={k:v for k,v in template.items() if k not in ('cell_limits','post_limits','pools')}
        arms=['STANDARD','RR_RESERVE','REHEAT'] if phase=='screen' else ['ALNS','STANDARD','SELECTED']
        stage['cell_limits']={a:inherited['stages']['dev']['cell_limits']['ALNS' if a=='ALNS' else 'LATE'] for a in arms}
        stage['post_limits']={a:inherited['stages']['dev']['post_limits']['ALNS' if a=='ALNS' else 'LATE'] for a in arms}
        oldrows=list(csv.DictReader((OLD/'online'/f'matrix_{sourcephase}.csv').open(encoding='utf-8')))
        cases=list(dict.fromkeys((r['geometry'],r['case']) for r in oldrows))
        rows=[];rng=random.Random(2026111600+len(rows)+{'screen':1,'dev':2,'confirm':3}[phase])
        for seed in seeds:
            for geo,case in cases:
                order=arms.copy();rng.shuffle(order)
                for a in order:rows.append(dict(id=f'A5_{phase}_{case}_{seed}_{a}',case=case,geometry=geo,block_seed=seed,arm=a,seconds=60,search_seed=seed*10))
        assert len(rows)==stage['cells']
        with (ONLINE/f'matrix_{phase}.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        keys=['prep_strict','core_strict','post_closing_strict','independent','forward_attempts']
        stage['pools']={k:stage['load_limits'].get(k,0)+sum(stage['cell_limits'][r['arm']].get(k,0)+stage['post_limits'][r['arm']].get(k,0) for r in rows) for k in keys}
        budget['stages'][phase]=stage
    budget['request_pools']={k:sum(s['pools'][k] for s in budget['stages'].values()) for k in keys}
    budget['total_route_request_pools']=sum(budget['request_pools'].values())
    for folder in (ROOT,ONLINE):put(folder/'budget_request.json',budget)
    p=ONLINE/'contract.py';s=p.read_text(encoding='utf-8').replace('APPROVE_SECOND_SLOT_20261116',auth['token']);p.write_text(s,encoding='utf-8')
    p=ONLINE/'stage_plan.py';s=p.read_text(encoding='utf-8')
    s=s.replace("read(HERE/'selected.json')['policy']","read(HERE/'selected.json')['variant']")
    s=s.replace("policy=selected if row['arm']=='SELECTED' else (None if row['arm']=='ALNS' else row['arm'])","policy=None if row['arm']=='ALNS' else 'SPLIT',variant=selected if row['arm']=='SELECTED' else row['arm']")
    s=s.replace('_second_slot_','_autonomous5h_').replace('second_slot_{phase}','autonomous5h_{phase}').replace('selected_policy=selected','selected_variant=selected')
    p.write_text(s,encoding='utf-8')
    p=ONLINE/'ejection_worker.py';s=p.read_text(encoding='utf-8')
    s=s.replace('SELECTED_POLICY','SELECTED_VARIANT').replace("plan.get('selected_policy')","plan.get('selected_variant')")
    s=s.replace("policy = cell['policy']","policy = cell['policy']\n    variant = cell['variant']\n    recipe = 'RR_RESERVE' if variant=='RR_RESERVE' else 'FULL'\n    intervention = 'REHEAT' if variant=='REHEAT' else 'STANDARD'")
    s=s.replace('recipe=COMPONENT, feedback_mode=feedback_mode','recipe=recipe, feedback_mode=feedback_mode')
    s=s.replace('enter_closing=closing, policy=policy):','enter_closing=closing, policy=policy, intervention=intervention):')
    s=s.replace("component=COMPONENT,","component=recipe, variant=variant,")
    a=s.index('    for cell in plan[\'cells\']:');b=s.index('    xtw_adapter.install(plan)',a)
    s=s[:a]+'''    for cell in plan['cells']:
        expected=SELECTED_VARIANT if cell['arm']=='SELECTED' else cell['arm']
        if cell['variant']!=expected or expected not in ('ALNS','STANDARD','RR_RESERVE','REHEAT'):
            raise ValueError('Unregistered variant')
        if cell['policy'] != (None if expected=='ALNS' else 'SPLIT'):
            raise ValueError('Timing policy must remain fixed')
'''+s[b:]
    p.write_text(s,encoding='utf-8')
    p=ONLINE/'dispatch.py';s=p.read_text(encoding='utf-8').replace('18100','18000').replace('second_slot','autonomous5h')
    s=s.replace("selected['policy']","selected['variant']")
    s=s.replace('stage["wall_s"]+500','stage["wall_s"]+600').replace('remaining_global()-500','remaining_global()-600').replace('remaining_global()-530','remaining_global()-630')
    p.write_text(s,encoding='utf-8')
    s=(OLD/'dispatch.py').read_text(encoding='utf-8').replace('APPROVE_SECOND_SLOT_20261116',auth['token']).replace('18100','18000')
    s=s.replace('18000-700','18000-2600').replace("])+500","])+600")
    s=s.replace("('SINGLE','EARLY_SECOND')","('RR_RESERVE','REHEAT')").replace("dict(policy=result['selected']","dict(variant=result['selected']")
    (ROOT/'dispatch.py').write_text(s,encoding='utf-8')
    shutil.copyfile(OLD/'launch.ps1',ROOT/'launch.ps1')
    print(json.dumps(dict(status='BOUND',cells=budget['maximum_cells'],wall_s=budget['wall_s'],request_pools=budget['request_pools']),indent=2))

if __name__=='__main__':main()
