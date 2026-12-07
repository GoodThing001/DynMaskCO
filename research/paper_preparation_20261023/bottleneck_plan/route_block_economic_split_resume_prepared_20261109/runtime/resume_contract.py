"""Fixed RBS continuation mapping and cumulative fee reconciliation."""
import math
from collections import Counter
from pathlib import Path
from canonical_split_runtime import KEYS, POOLS, read, required_states
from canonical_split_report import reconstruct
from rbs_budget import CELL, GLOBAL, POST, STAGES

OLD = 'attempt01'
NEW = 'attempt02'
BROKEN = 'RBS_f0_rc101_8400_D_block'
PRIOR = 14681.076619299994
HISTORICAL = dict(zip(KEYS, (1955, 347682932, 6800, 399626, 220762)))
LOAD = dict(prep_strict=20000, independent=1000, forward_attempts=2)
INHERIT_ARMS = Counter(C=47, D_block=46, G_block=47, ALNS=47)
NEW_ARMS = Counter(C=29, D_block=30, G_block=29, ALNS=29)
EXPECTED_ISSUE = "failed producer ('search', '" + BROKEN + "')"
STAGE_FOR = dict(load='load', search='online', post='post')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_terminal(folder, cell):
    control = read(folder/'controller_status.json')
    producer = read(folder/'receipt.json')
    identity = read(folder/'identity.json')
    for k, v in cell.items():
        if k not in ('enabled', 'authorization'):
            require(identity[k] == v, f'{cell["id"]} identity {k}')
    t = read(folder/'terminal.json.gz')
    hist = t['history']
    end = t['anytime']['60']['incumbent']
    timing = t['timing']
    require(control['status']=='COMPLETE' and control['authoritative_completion'] is True
            and 60 <= control['elapsed_s'] <= 68, 'controller endpoint')
    require(producer['status']=='COMPLETE' and producer['history']==hist and hist, 'search producer/history')
    require(t['status']=='BUDGET_EXHAUSTED' and not t['failure'] and t['selected_incumbent_in_budget'] is True
            and timing['budget_s']==60 and timing['search_finished_s']>=60, '60-second terminal')
    require(end in hist and end['routes']==t['routes'] and end['score']==t['final'], 'credited endpoint')
    require(all(math.isfinite(h['elapsed_s']) and 0<=h['elapsed_s']<=60 and
                (h.get('cause')!='RBS' or h['elapsed_s']<=h['local_deadline_s']) for h in hist),
            'late accepted history')
    require(all(t['task'][k]==cell[k] for k in ('case','role','fold')) and
            (cell['arm']=='ALNS' or t['research_arm']==cell['arm']), 'archived task identity')
    if cell['arm']=='ALNS':
        children = folder.parents[1]/'children'
        request = read(children/(cell['id']+'_request.json'))
        merged = read(children/(cell['id']+'_merged.json'))
        require(t['method']=='alns' and request['cell']==identity and merged['returncode']==0,
                'ALNS method/seed/child exit')
    else:
        require(t['method']=='B' and t['removal_stream']['seed']==cell['search_seed'],
                'frozen backbone/seed')
    required_states(t)
    return t


def checked_history(plan, old, *, check_terminals=True):
    failure = read(old/'failure.json')
    state = read(old/'campaign_state.json')
    require(failure['current_cell']==BROKEN and state['current_cell']==BROKEN, 'historical interruption')
    ledger = state['ledger']
    require((ledger['search_starts'], ledger['complete_cells'], ledger['load_sessions'],
             ledger['post_seconds'])==(188,187,1,0), 'historical counts')
    old_cost = reconstruct(old, state['quota'], plan)
    require(old_cost['issues']==[EXPECTED_ISSUE] and old_cost['known_receipt_totals']==HISTORICAL,
            'historical producer/counter mismatch')
    cells = plan['cells']
    inherited, pending, files = [], [], ['receipts.jsonl','failure.json','campaign_state.json','loads/f0_r0.json']
    source_ids = set()
    for row in old_cost['records']:
        if row['kind']=='search':
            source_ids.add(row['id'])
            files.append('cells/'+row['id']+'/receipt.json')
    require(source_ids=={c['id'] for c in cells[:188]}, 'historical producer coverage')
    for c in cells:
        rid = c['id']
        folder = old/'cells'/rid
        if rid in source_ids and rid!=BROKEN:
            if check_terminals:
                validate_terminal(folder,c)
            inherited.append(rid)
            files.extend('cells/'+rid+'/'+n for n in ('identity.json','controller_status.json','terminal.json.gz'))
            if c['arm']=='ALNS':
                files.extend('children/'+rid+s for s in ('_request.json','_merged.json'))
        else:
            pending.append(rid)
    require(inherited==[c['id'] for c in cells[:187]] and pending[0]==BROKEN, 'slot boundary')
    for ids, expected in ((inherited,INHERIT_ARMS),(pending,NEW_ARMS)):
        require(Counter(c['display_arm'] for c in cells if c['id'] in ids)==expected, 'slot arm counts')
    failed = next(r for r in old_cost['records'] if r['id']==BROKEN)
    require(failed['status']=='FAILED' and failed['cost']==dict(zip(KEYS,(0,746588,0,1855,884))),
            'interrupted D cost')
    return old_cost, inherited, pending, sorted(files)


def request_budget(plan, old):
    pending = set(plan['resume']['pending'])
    future = {stage:{k:0 for k in KEYS} for stage in STAGES}
    future['load'].update(LOAD)
    for cell in plan['cells']:
        arm = cell['arm']
        for k,v in POST[arm].items():
            future['post'][k] += v
        if cell['id'] in pending:
            for k,v in CELL[arm].items():
                future['online'][k] += v
    rem = {s:{k:STAGES[s].get(k,0)-old['stage_totals'][s][k] for k in KEYS} for s in STAGES}
    glob = {k:GLOBAL[k]-HISTORICAL[k] for k in KEYS}
    require(all(future[s][k]<=rem[s][k] for s in STAGES for k in KEYS), 'insufficient cumulative stage request pool')
    require(all(sum(s[k] for s in future.values())<=glob[k] for k in KEYS), 'insufficient global request pool')
    return dict(historical=HISTORICAL, historical_stages=old['stage_totals'], remaining=glob,
                remaining_stages=rem, required_upper=future, limits=GLOBAL)


def seed_quota(quota, budget):
    require(not any(quota.values.values()), 'history already charged')
    quota.values.update(budget['historical'])
    for s, counts in budget['historical_stages'].items():
        quota.stage_values[s].update(counts)
    # Historical slot usage must not become the new D ticket's own usage.


def combined_accounting(out, quota, plan, old):
    snapshot = dict(quota)
    for k in KEYS:
        snapshot[k] -= old['known_receipt_totals'][k]
    snapshot['total'] = sum(snapshot[k] for k in POOLS)
    snapshot['stages'] = {s:{k:quota['stages'][s][k]-old['stage_totals'][s][k] for k in KEYS} for s in STAGES}
    new = reconstruct(out, snapshot, plan)
    expected = {('load','f0_r0')} | {('search', rid) for rid in plan['resume']['pending']} | {
        ('post', c['id']) for c in plan['cells']}
    actual = {(r['kind'], r['id']) for r in new['records']}
    issues = list(new['issues'])
    if actual != expected:
        issues.append('new producer coverage incomplete')
    if any(quota[k]>GLOBAL[k] for k in KEYS) or any(
            quota['stages'][s][k]>STAGES[s].get(k,0) for s in STAGES for k in KEYS):
        issues.append('cumulative protection exceeded')
    records = [dict(r,attempt=a,phase=r['kind']) for a,data in ((OLD,old),(NEW,new)) for r in data['records']]
    return dict(status='PASS' if not issues else 'UNKNOWN', issues=issues, records=records,
                historical=old['known_receipt_totals'], new=new['known_receipt_totals'],
                cumulative={k:quota[k] for k in KEYS}, cumulative_stages=quota['stages'],
                historical_failed_producer=dict(attempt=OLD, phase='search', id=BROKEN, status='FAILED'))


def historical_outputs(plan):
    return Path(plan['paths']['workspace'])/'history'/'outputs'

