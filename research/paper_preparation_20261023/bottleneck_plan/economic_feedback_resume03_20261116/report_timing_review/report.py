"""Select feedback semantics from complete paired fixed-iteration evidence."""
from collections import defaultdict
import csv
import gzip
import json
import random
from statistics import fmean

from contract import read
from stage_plan import save

MODES=('ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH')
EPS=1e-7


def stats(groups):
    values=list(groups.values())
    rng=random.Random(20261116)
    draws=sorted(fmean(rng.choices(values,k=len(values))) for _ in range(20000))
    return dict(mean={'U':fmean(values)},improved=sum(v>EPS for v in values),worst=min(values),
        interval=[draws[500],draws[19499]],by_geometry={g:{'U':v} for g,v in groups.items()})


def decide(blocks):
    comparisons={}
    by_seed={str(seed):{} for seed in (17000,17001)}
    pairs=[('ARCHIVE_ONLY','ARCHIVE_ONLY','RESET_BOTH'),('BEST_ONLY','BEST_ONLY','RESET_BOTH'),
           ('BEST_MINUS_ARCHIVE','BEST_ONLY','ARCHIVE_ONLY')]
    for label,left,right in pairs:
        groups=defaultdict(list)
        for row in blocks:
            groups[row['geometry']].append(row[left]-row[right])
        comparisons[label]=stats({geo:fmean(values) for geo,values in groups.items()})
        for seed in (17000,17001):
            by_seed[str(seed)][label]=stats({r['geometry']:r[left]-r[right] for r in blocks if r['seed']==seed})
    covered=sorted({row['geometry'] for row in blocks if row['candidate_gain_U']>EPS})
    checks={}
    for arm in ('ARCHIVE_ONLY','BEST_ONLY'):
        effect=comparisons[arm]
        checks[arm]=dict(mean_ge5=effect['mean']['U']>=5,improved_ge6=effect['improved']>=6,
            both_seed_means_positive=all(by_seed[str(seed)][arm]['mean']['U']>0 for seed in (17000,17001)),
            worst_geometry_ge_minus25=effect['worst']>=-25,positive_candidate_geometries_ge4=len(covered)>=4)
    eligible=[arm for arm in ('ARCHIVE_ONLY','BEST_ONLY') if all(checks[arm].values())]
    selected=max(eligible,key=lambda arm:(comparisons[arm]['mean']['U'],arm=='ARCHIVE_ONLY')) if eligible else None
    return dict(selected=selected,decision='RUN_DEVELOPMENT' if selected else 'STOP_MECHANISM',
        comparisons=comparisons,by_seed=by_seed,selection_checks=checks,checks=checks,
        candidate_positive_geometries=covered,candidate_positive_blocks=sum(row['candidate_gain_U']>EPS for row in blocks),
        evidence='PAIRED_FIXED_ITERATION_FEEDBACK_MECHANISM',performance_comparison='NOT_ESTIMATED',
        aggregation='two seeds within geometry; eleven geometries equally weighted')


def write_csv(path,rows):
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def close(folder,phase):
    plan=read(folder/'plan.json')
    recovery=read(folder/'RECOVERY.json')
    out=folder/'recovered/outputs'
    completion=read(out/'completion.json') if (out/'completion.json').is_file() else {}
    failure=read(out/'failure.json') if (out/'failure.json').is_file() else {}
    accounting=completion.get('accounting',{})
    expected={(kind,c['id']) for kind in ('search','post') for c in plan['cells']}
    expected|={('load','data_admission_'+case) for case in plan['derived_instances']}
    actual={(r['kind'],r['id']) for r in accounting.get('records',[])}
    limits=plan['experiment']
    prefix_s=limits['prefix_seconds']
    branch_s=limits['branch_seconds']
    block_s=limits['block_seconds']
    rows,terminals=[],{}
    for cell in plan['cells']:
        cid=cell['id']
        path=out/'cells'/cid
        row={key:cell[key] for key in ('id','case','geometry','block_seed','arm')}
        row['status']='NOT_STARTED' if not path.is_dir() else 'NOT_COMPLETE'
        receipts=[path/'controller.json',path/'receipt.json',out/'audit'/(cid+'_receipt.json')]
        if all(p.is_file() and read(p)['status']=='COMPLETE' for p in receipts):
            with gzip.open(path/'terminal.json.gz','rt',encoding='utf8') as stream:
                terminal=json.load(stream)
            iterations=terminal.get('prefix_iterations' if cell['arm']=='COMMON' else 'branch_iterations')
            expected_iterations=128 if cell['arm']=='COMMON' else 64
            phase_clock=terminal['prefix_phase'] if cell['arm']=='COMMON' else terminal['branch_phase']
            phase_ok=(phase_clock['finished_s']<=phase_clock['deadline_s'] and
                      abs(phase_clock['deadline_s']-phase_clock['start_s']-(prefix_s if cell['arm']=='COMMON' else branch_s))<1e-7)
            if (phase_ok and not terminal['failure'] and terminal['selected_incumbent_in_budget']
                and terminal['final']['independently_audited'] and iterations==expected_iterations
                and terminal['timing']['budget_s']==block_s
                and terminal['timing']['search_finished_s']<=block_s
                and all(0<=h['elapsed_s']<=block_s and h['score']['independently_audited'] for h in terminal['history'])):
                terminals[cid]=terminal
                row.update(status='COMPLETE',iterations=iterations,U=terminal['final']['net_benefit_U'],
                    search_finished_s=terminal['timing']['search_finished_s'])
        rows.append(row)
    blocks=[]
    for block in plan['blocks']:
        if not all(cid in terminals for cid in [block['common_id'],*block['branch_ids']]):
            continue
        common=terminals[block['common_id']]
        for cid in block['branch_ids']:
            branch=terminals[cid]
            if (branch['before_feedback']!=common['frozen_state']
                or branch['economic_candidate']!=common['economic_candidate']
                or not branch['route_cache_cleared']):
                raise ValueError('Shared prefix, candidate or branch cache identity differs')
            for key in ('rng','selector','accept'):
                if branch['after_feedback'][key]!=branch['before_feedback'][key]:
                    raise ValueError('Feedback changed randomness, temperature or operator weights')
        row=dict(block=block['id'],geometry=block['geometry'],seed=block['seed'],
            prefix_U=common['frozen_state']['best_U'],
            prefix_current_U=common['frozen_state']['current_U'],
            candidate_gain_U=(common['economic_candidate']['score']['net_benefit_U']-common['frozen_state']['best_U'])
                if common['economic_candidate'] else 0,
            prefix_wall_s=common['prefix_trace'][-1]['elapsed_s'],
            economic_wall_s=common['pipeline']['finished_s']-common['pipeline']['window_start_s'],
            branch_order=' / '.join(block['branch_order']))
        for cid in block['branch_ids']:
            branch=terminals[cid]
            arm=branch['research_arm']
            row[arm]=branch['final']['net_benefit_U']
            row[arm+'_native_U']=branch['alns_native_history'][-1]['score']['net_benefit_U']
            row[arm+'_wall_s']=branch['branch_wall_s']
        blocks.append(row)
    valid_branches=sum(cell['arm']!='COMMON' and cell['id'] in terminals for cell in plan['cells'])
    valid_prefixes=sum(cell['arm']=='COMMON' and cell['id'] in terminals for cell in plan['cells'])
    passed=(len(blocks)==22 and valid_branches==66 and valid_prefixes==22
        and completion.get('status')=='COMPLETE' and not failure and recovery['status']=='PASS'
        and recovery['worker_exit']==0 and accounting.get('status')=='PASS'
        and expected==actual and len(accounting.get('records',[]))==len(expected))
    result=dict(status='COMPLETE' if passed else 'NOT_COMPLETE',decision='NOT_COMPLETE',selected=None,
        valid_blocks=len(blocks),expected_blocks=22,valid_branches=valid_branches,expected_branches=66,
        valid_prefixes=valid_prefixes,expected_prefixes=22,valid=len(terminals),expected=88,
        accounting=accounting.get('status','UNKNOWN'),request_totals=accounting.get('known_receipt_totals'),
        ledger=(completion or failure).get('ledger'),worker_exit=recovery['worker_exit'],
        failure=failure.get('error'),missing_receipts=sorted(expected-actual))
    if passed:
        result.update(decide(blocks))
    write_csv(folder/'matrix_status.csv',rows)
    write_csv(folder/'paired_blocks.csv',blocks)
    if accounting:
        save(folder/'accounting_reconstruction.json',accounting)
    save(folder/'summary.json',result)
    return result
