"""Publish the current development identity without altering historical evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT
OUT=ROOT/'CC_Compare/results/ten_methods_20261021/run01'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    d=json.loads((OUT/'comparison_v2.json').read_text(encoding='utf-8'))
    methods=ROOT/'CC_Compare/configs/methods.json';backup=OUT/'methods_before_implementation.json'
    if backup.exists():raise ValueError('seal already started; review rather than overwrite')
    shutil.copyfile(methods,backup)
    conf=json.loads(methods.read_text(encoding='utf-8'))
    for row in conf['methods']:
        method=row['method']
        if method in d['training']:
            t=d['training'][method]
            row.update(status='frozen_profit_development_adapter_one_epoch_validation_complete',
                runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py',
                runtime_method_argument=method,formal_comparison_qualified=False,
                native_network_execution_passed=True,original_paper_training_replicated=False,
                trained_checkpoint=t['checkpoint'],trained_checkpoint_sha256=t['checkpoint_sha256'],
                training_updates=38,training_cases=38,validation_cases=4,
                validation_seed=1000,validation_fold=0,validation_backend='explicit local CPU, 1 core',
                training_status='collapsed_to_single_customer_routes' if method=='CaDA' else 'one_epoch_development_only',
                current_evidence='CC_Compare/results/ten_methods_20261021/run01/comparison_v2.json')
    conf.update(latest_development_study='CC_Compare/results/ten_methods_20261021/run01/comparison_v2.json',
        outer_test_enabled=False,formal_analysis_plan_unchanged=True)
    save(methods,conf)
    checkpoints=ROOT/'CC_Compare/checkpoints/ten_methods_20261021'
    checkpoints.mkdir(exist_ok=False)
    save(checkpoints/'CHECKPOINT_MANIFEST.json',dict(checkpoints=d['training'],
        identity='references to real local checkpoints, not duplicated; no claim of original-CVRP pretrained cold-chain weights',
        fold=0,seed=1000,formal_locked=False,outer_test_enabled=False))
    save(OUT/'current_metadata_update.json',dict(methods_before_sha256=sha(backup),methods_after_sha256=sha(methods),
        original_statuses_preserved_at=str(backup.relative_to(ROOT)),source_pins_modified=False,formal_test_enabled=False))

if __name__=='__main__':main()
