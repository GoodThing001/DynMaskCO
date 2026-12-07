"""Reprice all remote pilot histories with the original local development reader."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

from pilot import ARMS, CASES, SEED

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'data'))
from admission_dev import FreightDevTask

EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def audit_state(task, routes, claimed, t, cap):
    observed = task.evaluate(routes,audit=True)
    if not observed['independently_audited'] or abs(observed['net_benefit_U']-claimed) > EPS or not 0.<=t<=cap:
        raise ValueError('Original route price, feasibility or time does not match the saved record')


def audit_block(folder, seconds, first, cpu):
    plan = read(folder/'plan.json')
    if plan['seconds']!=seconds or plan['prefix']!=first or plan['cpu']!=cpu or plan['seed']!=SEED or set(plan['order'])!=set(ARMS):
        raise ValueError('Paired plan differs from the registered clock, seed, CPU or arms')
    case = plan['case']
    task = FreightDevTask(case)
    initial = task.initial()
    if initial != tuple(map(tuple,plan['initial'])):
        raise ValueError('Initial solution differs from original task')
    audit_state(task,initial,plan['U'],0.,seconds)
    audits = 1
    values, tail = {}, {}
    for arm in ARMS:
        row = read(folder/f'{arm}.json')
        if row['case']!=case or row['seed']!=SEED or row['seconds']!=seconds or row['arm']!=arm:
            raise ValueError('Mismatched block record')
        if tuple(map(tuple,row['initial_routes']))!=initial or abs(row['initial_U']-plan['U'])>EPS:
            raise ValueError('Arms did not share an audited initial solution')
        handoff = row['handoff']
        cap = seconds if arm=='v1_60' else first
        audit_state(task,handoff['routes'],handoff['U'],handoff['global_elapsed_s'],cap)
        phase = row.get('refinement') or {}
        previous_U, previous_t = handoff['U'], handoff['global_elapsed_s']
        if arm=='alns_58_tail':
            alns = row['phase_one']
            if alns['failure'] or not alns['selected_incumbent_in_budget'] or not alns['iterations']:
                raise ValueError('Expected an actual ALNS run')
            for event in alns['history']:
                audit_state(task,event['routes'],event['score']['net_benefit_U'],event['global_elapsed_s'],first)
                audits += 1
        else:
            native = row['native']
            method = 'ORDER_SPLIT_D' if arm=='distance_58_tail' else 'ORDER_SPLIT'
            if (native['method']!=method or native['status']!='AUDITED'
                or row['native_requested_s']!=cap or row['cpu']!=[cpu]
                or (arm=='distance_58_tail' and native['forwards'])
                or (seconds==60 and arm!='distance_58_tail' and not native['forwards'])):
                raise ValueError('Wrong frozen native policy, clock or inference record')
        for event in phase.get('history',[]):
            audit_state(task,event['routes'],event['U'],event['global_elapsed_s'],seconds)
            if event['U']<previous_U-EPS or event['global_elapsed_s']<previous_t:
                raise ValueError('Tail acceptance trace is not monotone')
            previous_U, previous_t = event['U'], event['global_elapsed_s']
            audits += 1
        audit_state(task,row['routes'],row['U'],row['selected_s'],seconds)
        if abs(previous_U-row['U'])>EPS or previous_t!=row['selected_s']:
            raise ValueError('Terminal solution is not the last audited incumbent')
        audits += 2
        values[arm] = row['U']
        tail[arm] = dict(gain_U=row['U']-handoff['U'],calls=phase.get('candidate_calls',0),late=phase.get('late_calls',0))
    contrasts = {arm:values['v1_58_tail']-values[arm] for arm in ARMS if arm!='v1_58_tail'}
    return dict(case=case,strict_audits=audits,cpu=cpu,value=values,tail=tail,contrast=contrasts)


def main(input_path, output):
    plan = read(input_path/'plan.json')
    state = read(input_path/'state.json')
    if (list(CASES)!=plan['cases'] or list(ARMS)!=plan['arms'] or plan['confirmation_days_used']!=0
        or plan['seed']!=SEED or state['status']!='COMPLETE' or read(input_path/'chain.exit')!=0):
        raise ValueError('Expected the completed registered development pilot')
    smoke = audit_block(input_path/'smoke'/CASES[0],4.,2.,plan['cpus'][0])
    rows = [audit_block(input_path/'matrix'/case,60.,58.,plan['cpus'][i%2]) for i,case in enumerate(CASES)]
    arms = tuple(smoke['contrast'])
    by_country = {c:{a:fmean(r['contrast'][a] for r in rows if f'_{c}_' in r['case']) for a in arms} for c in ('be','nl')}
    means = {a:fmean(r['contrast'][a] for r in rows) for a in arms}
    gate = (means['v1_60']>=1. and all(g['v1_60']>=-EPS for g in by_country.values())
            and sum(r['contrast']['v1_60']>=-EPS for r in rows)>=3)
    report = dict(status='PASS',gate=gate,full_endpoints=16,smoke=smoke,rows=rows,contrasts_U=means,
                  by_country=by_country,source_audits=sum(r['strict_audits'] for r in rows)+smoke['strict_audits'],
                  matrix_wall_s=state['wall_s'])
    with output.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write('\n')
    print(json.dumps(dict(gate=gate,contrasts_U=means,source_audits=report['source_audits'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    main(args.input,args.output)
