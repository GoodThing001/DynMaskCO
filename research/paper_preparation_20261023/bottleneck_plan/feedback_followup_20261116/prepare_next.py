"""Prepare scheduling candidates and a bounded proposal without launching jobs."""
import csv
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
OLD=BASE/'economic_feedback_resume03_20261116/online'
POLICIES={'SPLIT':[[29,30],[58,59]],'SINGLE':[[29,30]],'EARLY_SECOND':[[29,30],[30,31]],'LATE':[[58,59],[59,60]]}


def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    folder=ROOT/'candidate'
    folder.mkdir(exist_ok=True)
    shutil.copyfile(OLD/'feedback.py',folder/'feedback.py')
    text=(OLD/'timing_engine.py').read_text(encoding='utf-8')
    text=text.replace('WINDOWS = {mode: ((29., 30.), (58., 59.)) for mode in MODES}',
        'WINDOWS = '+repr({k:tuple(map(tuple,v)) for k,v in POLICIES.items()}))
    text=text.replace('*, evaluate, state, now=time.perf_counter):','*, evaluate, state, policy="SPLIT", now=time.perf_counter):')
    text=text.replace('self.windows, self.index, self.records = WINDOWS[feedback_mode], 0, []',
        'if feedback_mode != "RESET_BOTH":\n            raise ValueError("Registered scheduling study keeps RESET_BOTH")\n        self.policy = policy\n        self.windows, self.index, self.records = WINDOWS[policy], 0, []')
    text=text.replace('origin, origin_utc, enter_closing, now=time.perf_counter):',
        'origin, origin_utc, enter_closing, policy="SPLIT", now=time.perf_counter):')
    text=text.replace('feedback_mode, evaluate=original_evaluate, state=create_state(), now=now)',
        'feedback_mode, evaluate=original_evaluate, state=create_state(), policy=policy, now=now)')
    (folder/'timing_engine.py').write_text(text,encoding='utf-8')
    old_budget=read(OLD/'budget_request.json')
    all_stages={}
    for stage,source,seeds,arms,wall,worker,post,overhead,recovery in [
        ('screen','dev',(18200,18201),('SPLIT','SINGLE','EARLY_SECOND'),4600,4400,100,76,80),
        ('dev','dev',(18300,18301,18302),('ALNS','LATE','SELECTED'),6700,6490,100,54,90),
        ('confirm','confirm',(18400,18401,18402),('ALNS','LATE','SELECTED'),5600,5390,120,86,90)]:
        with (OLD/f'matrix_{source}.csv').open() as f: original=list(csv.DictReader(f))
        cases=sorted({(r['case'],r['geometry']) for r in original})
        rows=[]
        for seed in seeds:
            for case,geometry in cases:
                order=list(arms)
                random.Random(f'SECOND_SLOT_20261116:{stage}:{case}:{seed}').shuffle(order)
                for arm in order:
                    rows.append(dict(id=f'SS_{stage}_{case}_{seed}_{arm}',case=case,geometry=geometry,
                        block_seed=seed,search_seed=seed*10,arm=arm,seconds=60))
        with (ROOT/f'matrix_{stage}.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        template=old_budget['stages'][source]
        limits={arm:template['cell_limits']['ALNS' if arm=='ALNS' else 'RESET_BOTH'] for arm in arms}
        post_limits={arm:template['post_limits']['ALNS' if arm=='ALNS' else 'RESET_BOTH'] for arm in arms}
        keys=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
        pools={k:template['load_limits'].get(k,0)+sum(limits[r['arm']].get(k,0)+post_limits[r['arm']].get(k,0) for r in rows) for k in keys}
        assert worker==len(rows)*64+post+overhead
        assert wall==60+worker+30+recovery+30
        all_stages[stage]=dict(cells=len(rows),wall_s=wall,worker_s=worker,shell_s=worker+30,
            allocation=dict(qualification=60,cells=len(rows)*64,post=post,worker_overhead=overhead,
                            shell_margin=30,recovery=recovery,local_close=30),
            load_limits=template['load_limits'],cell_limits=limits,post_limits=post_limits,pools=pools)
    allocation=dict(preparation=700,screen=4600,dev=6700,confirm=5600,closing=500)
    assert sum(allocation.values())==18100
    total={k:sum(s['pools'][k] for s in all_stages.values()) for k in keys}
    value=dict(status='PROPOSED_NOT_AUTHORIZED',name='SECOND_SLOT_20261116',approval_token='APPROVE_SECOND_SLOT_20261116',
        wall_s=18100,allocation_s=allocation,stages=all_stages,request_pools=total,
        total_route_request_pools=sum(total.values()),policies=POLICIES,feedback='RESET_BOTH',component='FULL',
        maximum_cells=246,maximum_stage_submissions=3,numerical_retries=0,training_runs=0,weight_loads=0,forwards=0,
        old_remaining_budget_reused=False,formal_test=False,method_final=False,
        implementation_status='candidate scheduler tested separately; deployment controller not registered or submitted')
    (ROOT/'budget_request.json').write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=value['status'],allocation_s=allocation,cells={s:v['cells'] for s,v in all_stages.items()},
                         request_pools=total,total_route_request_pools=value['total_route_request_pools']),indent=2))


if __name__=='__main__': main()
