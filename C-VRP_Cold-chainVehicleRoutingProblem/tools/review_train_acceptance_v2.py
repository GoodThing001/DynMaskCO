"""Condition-wise TRAIN gate; never read a validation instance or validation score."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT
CONFIG=ROOT/'CC_Compare/configs/TRAIN_ACCEPTANCE_V2_1.json'
METHODS=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def review(method,stage,*,extended=False):
    criteria=json.loads(CONFIG.read_text(encoding='utf-8'))
    original=stage/('training50_complete.json' if extended else 'acceptance.json')
    old=json.loads(original.read_text(encoding='utf-8'))
    rows=[json.loads(line) for line in (stage/'training.jsonl').read_text(encoding='utf-8').splitlines()]
    last_epoch=max(r['epoch'] for r in rows);last=[r for r in rows if r['epoch']==last_epoch]
    by_condition=collections.defaultdict(list)
    for r in last:
        if r['case']['role']!='train':raise ValueError('Validation data is forbidden in train acceptance')
        by_condition[json.dumps(r['case']['condition'],sort_keys=True)].append(r)
    reasons=list(old.get('reasons',[]));cells=[]
    for name,rs in sorted(by_condition.items()):
        di=[r['diagnostic'] for r in rs];nonzero=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>criteria['gradient_epsilon_before_clipping_or_weight_decay'] for d in di)
        zero=sum(d['advantage_abs_mean']<=1e-10 for d in di if d['multi_choice_states']>0)/max(1,sum(d['multi_choice_states']>0 for d in di))
        cell=dict(condition=json.loads(name),tasks=len(rs),cases=len({r['case']['case'] for r in rs}),
            nonzero_policy_gradient_batches=nonzero,zero_advantage_fraction=zero,
            mean_entropy=statistics.fmean(d['mean_entropy'] for d in di),
            mean_depot_probability=statistics.fmean(d['mean_depot_probability'] for d in di),
            mean_reward_std_U=statistics.fmean(d['reward_std'] for d in di),
            native_group_nonzero_batches={})
        if len(rs)!=38 or cell['cases']!=38:reasons.append('incomplete_condition:'+name)
        if nonzero<criteria['minimum_nonzero_gradient_batches_per_final_condition']:reasons.append('too_few_nonzero_policy_gradients:'+name)
        if zero>criteria['maximum_zero_advantage_fraction_per_final_condition']:reasons.append('sustained_zero_advantage:'+name)
        for group in criteria['required_native_gradient_groups_if_present']:
            present=any(group in d['gradient_groups'] for d in di)
            active=sum(d['gradient_groups'].get(group,{}).get('norm_before_weight_decay',0)>1e-10 for d in di)
            cell['native_group_nonzero_batches'][group]=active if present else None
            if present and active==0:reasons.append('native_group_has_no_policy_gradient:'+group+':'+name)
        cells.append(cell)
    if len(cells)!=6:reasons.append('six_conditions_not_present')
    result=dict(old,method=method,original_aggregate_passed=old['passed'],passed=old['passed'] and not reasons,reasons=reasons,
        condition_wise=cells,gate_config_sha256=sha(CONFIG),original_gate_sha256=sha(original),
        checkpoint_sha256=sha(stage/('epoch50.pt' if extended else 'epoch2.pt')),
        validation_accessed=False,formal_test_enabled=False)
    target=stage/('training50_review.json' if extended else 'train_acceptance_review.json')
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    return dict(method=method,passed=result['passed'],reasons=reasons,cells=cells)

def main():
    p=argparse.ArgumentParser();p.add_argument('--outputs',type=Path,required=True);p.add_argument('--extended',action='store_true');a=p.parse_args()
    reports=[]
    if not a.extended:
        for method in METHODS:
            stage=a.outputs/method/('acceptance_adamw_v2a' if method=='CaDA' else 'acceptance')
            if not(stage/'acceptance.json').exists():raise ValueError('Wait for every original two-epoch train record before writing any reviews')
    for method in METHODS:
        stage=a.outputs/method/('train50' if a.extended else 'acceptance_adamw_v2a' if method=='CaDA' else 'acceptance')
        if a.extended and not(stage/'training50_complete.json').exists():continue
        reports.append(review(method,stage,extended=a.extended))
    print(json.dumps(reports))
if __name__=='__main__':main()
