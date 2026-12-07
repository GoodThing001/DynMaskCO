"""Independent local replay of the three CUDA branches' first actual updates."""
import hashlib
import json
from pathlib import Path
import math
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('static_profit',))
from profit_core import ProfitTask,verify_research_freeze,fold_definition
from experiment_scope import Scope,restricted_scope

def audit():
    folder=ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel'
    records=[];total=0
    for method in ['AttentionModel','POMO','DeepACO']:
        p=folder/'r2_initial_evidence_v2'/method
        proof=json.loads((p/'next_update_resume.json').read_text(encoding='utf-8'))
        if not proof['passed'] or hashlib.sha256((p/'interrupt_step1.pt').read_bytes()).hexdigest()!=proof['checkpoint_sha256']:
            raise ValueError('CUDA checkpoint/proof identity differs')
        rows=[json.loads(line) for line in (p/'training_first_two.jsonl').read_text(encoding='utf-8').splitlines()]
        for row in rows:
            task=ProfitTask(row['case']['case'],fold=0,role='train',**row['case']['condition'])
            if task.ins['sha256']!=row['case']['source_sha256']:raise ValueError('Original source data differs')
            if len(row['routes'])!=32:raise ValueError('Expected actual batch of 32 complete original routes')
            for routes,stored in zip(row['routes'],row['scores']):
                actual=task.evaluate(routes,audit=True)
                for key in ['net_benefit_U','quality_loss_value_U','equivalent_loss_cost_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
                    if not math.isclose(actual[key],stored[key],abs_tol=1e-7,rel_tol=0):raise ValueError('Independent CUDA result replay differs: '+key)
                total+=1
        records.append(dict(method=method,next_update_exact=True,updates=2,full_original_solutions=64,
            positive_policy_gradients=[x['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'] for x in rows],
            checkpoint_sha256=proof['checkpoint_sha256']))
    result=dict(passed=True,strict_full_solutions_replayed=total,methods=records,freeze=verify_research_freeze(),
        numerical_tolerance_U=1e-7,validation_accessed=False,formal_tests=False,complete_two_epoch_acceptance_claimed=False)
    with (folder/'r2_initial_independent_replay.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps(result))

def main():
    folder=ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel/r2_initial_evidence_v2'
    cases=set()
    for method in ['AttentionModel','POMO','DeepACO']:
        for line in (folder/method/'training_first_two.jsonl').read_text(encoding='utf-8').splitlines():
            row=json.loads(line)
            if row['case']['role']!='train':raise ValueError('Only train evidence is authorized')
            cases.add(row['case']['case'])
    if not cases<=set(fold_definition(0)['train']):raise ValueError('No validation/test case may enter the audit scope')
    scope=Scope('comparison-gpu-v3-initial-independent-replay',frozenset((0,'train',c) for c in cases))
    with restricted_scope(scope):audit()
if __name__=='__main__':main()
