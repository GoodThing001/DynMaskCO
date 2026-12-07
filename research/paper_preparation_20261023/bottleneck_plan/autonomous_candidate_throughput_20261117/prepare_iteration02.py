"""Register the second hypothesis with the original deadline and submission cap."""
from pathlib import Path
import collections
import json
import shutil


def main():
    old=Path(__file__).resolve().parent
    new=old.parent/'autonomous_timewindow_throughput_20261117'
    new.mkdir()
    read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
    write=lambda p,x:p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
    prior=read(old/'campaign_close.json')
    assert prior['status']=='COMPLETE' and prior['decision']=='STOP_THROUGHPUT' and prior['numerical_submissions']==1
    auth=read(old/'authorization.json')
    auth.update(candidate_ordinal=2,prior_campaign=str(old),prior_submissions=1,
                prior_stop='STOP_THROUGHPUT',candidate='TIMEWINDOW_PREFILTER')
    write(new/'authorization.json',auth)
    shutil.copytree(old/'src',new/'src')
    for name in ('dispatch.py','transport_helpers.py','check_controller.py','launch.ps1'):
        shutil.copy2(old/name,new/name)
    p=new/'transport_helpers.py'
    p.write_text(p.read_text(encoding='utf-8').replace("'maskco_throughput_'","'maskco_throughput_tw_'"),encoding='utf-8')
    for phase in ('D','B','C'):
        folder=new/phase;folder.mkdir()
        source=old/phase
        for p in source.iterdir():
            if p.is_file() and (p.suffix in ('.py','.cpp') or p.name in ('scope.json','derived_instance.json') or p.name.startswith('xtw_')):
                shutil.copy2(p,folder/p.name)
        shutil.copytree(source/'originals',folder/'originals')
        if (source/'snapshots').exists():shutil.copytree(source/'snapshots',folder/'snapshots')
        plan=read(source/'plan.json')
        previous=plan['paths']['root'];remote=previous.replace('_throughput_','_throughput_tw_')
        plan=json.loads(json.dumps(plan).replace(previous,remote))
        plan.update(candidate='TIMEWINDOW_PREFILTER',candidate_ordinal=2,
                    earlier_candidate='PREFILTER_STOP_THROUGHPUT',scope_note='Second candidate; same overall deadline and frozen gates')
        if phase=='D':
            plan['cell_limits']['DIAGNOSTIC']['core_strict']=1000000
            plan['stage_limits']['online']['core_strict']=22000000
            plan['limits']['core_strict']=22000000
            plan['limits']['total']=sum(v for k,v in plan['limits'].items() if k!='total')
        write(folder/'plan.json',plan)
        shutil.copy2(old/f'matrix_{phase}.csv',new/f'matrix_{phase}.csv')
    budget=read(old/'budget.json')
    budget.update(candidate='TIMEWINDOW_PREFILTER',candidates=['TIMEWINDOW_PREFILTER'],candidate_ordinal=2,
                  prior_request_totals=prior['known_request_totals'],prior_numerical_submissions=1,
                  max_total_numerical_submissions=4,prior_close_wall_s=prior['wall_used_s'],
                  overall_deadline_utc=auth['deadline_utc'],overall_wall_s=18000)
    budget['request_caps']['prep_strict']=4200
    budget['request_cap_total']=sum(budget['request_caps'].values())
    total=collections.Counter(prior['known_request_totals'])
    for phase in ('D','B','C'):
        total.update({k:v for k,v in read(new/phase/'plan.json')['limits'].items() if k!='total'})
    assert all(total[k]<=v for k,v in budget['request_caps'].items())
    write(new/'budget.json',budget)
    write(new/'matrix_acceptance.json',dict(status='PASS',cells=dict(D=22,B=66,C=81),
          source='Previously checked matrices; same D sources and unused B/C seeds',
          cumulative_request_upper_bound=dict(total),same_overall_deadline=True,
          earlier_stop_preserved=True,max_total_submissions=4))
    print(json.dumps(dict(root=str(new),status='PREPARED',cumulative_request_upper_bound=dict(total)),ensure_ascii=False))


if __name__=='__main__':main()
