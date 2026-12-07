"""Prospective provenance correction before ANY new-fold neural validation."""
import hashlib
import json
from datetime import datetime,timezone
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)


def main():
    out=E/'results/static_delivery/algorithm_crossfold_20261021'
    remote=E/'results/static_delivery/algorithm_dev_20261021/remote'
    deviation=remote/'dev17'
    receipt=read(deviation/'download_verification.json');assert receipt['exit_code']==130
    assert not list((deviation/'outputs/crossfold/validation').glob('*_maskco_base.json'))
    previous=out/'validation_configuration_registry_v3.json';registry=read(previous)
    registry['reserved_or_spent']['1']['maskco_base']+=1
    registry['remaining']['1']['maskco_base']-=1
    registry.update(previous_registry=previous.name,previous_sha256=sha(previous),
        stage='CORRECTIVE_PREFLIGHT_TRAIN_PRECISION_DEFAULT_BEFORE_NEURAL_VALIDATION',
        correction=dict(excluded='dev17',reason='training precision highest was a dispatcher error; original selected checkpoint used default training and highest inference',
            validation_cases_seen_in_deviating_job=0,conservative_extra_charge_fold1_base=1,
            refund=False,architecture_or_hyperparameter_search=False,
            policy='Original no-retry policy retained for model/search failures. Explicitly registered administrative correction restores original recipe before any new-fold neural outcomes, not result-selected retraining.'))
    registry['new_entries'].append(dict(fold=1,method='maskco_base',charge=1,label='dev20',
        state='REGISTERED_CORRECTION_NO_REFUND_DEV17',configuration='original selected training default; inference highest; all other original settings unchanged'))
    write(out/'validation_configuration_registry_v4.json',registry)
    original=E/'configs/static_delivery/crossfold_prereg_v1.json';plan=read(original)
    jobs=[j for j in plan['jobs'] if j['phase']=='classical']
    jobs += [dict(label=label,fold=fold,phase='pipeline',timeout_s=cap) for label,fold,cap in [('dev20',1,3780),('dev18',2,3300),('dev19',3,2700)]]
    amendment=dict(created_utc=datetime.now(timezone.utc).isoformat(),original_prereg_sha256=sha(original),
        original_prereg_unchanged=True,jobs=jobs,excluded_jobs=['dev17'],
        registry='validation_configuration_registry_v4.json',registry_sha256=sha(out/'validation_configuration_registry_v4.json'),
        selected_training_precision='default',inference_precision='highest',
        original_evidence=dict(path=str((remote/'dev09/outputs/upgraded_teachers/train/run_identity.json').relative_to(E)),
            sha256=sha(remote/'dev09/outputs/upgraded_teachers/train/run_identity.json')),
        correction='Restore original historical training precision explicitly; no neural validation in dev17; same teachers/order/masks/optimizer/1440 steps. Do not use dev17 weights.',
        no_result_based_selection=True,no_frozen_model_or_data_change=True,
        crossfold_source_sha256=sha(E/'scripts/static_profit/crossfold.py'),
        limitation='Original prereg did not state training precision; original source was checked too late. Preserve the deviation and extra cost, do not claim a flawless first attempt.')
    write(out/'corrective_runtime_v2.json',amendment)
    (out/'corrective_runtime_v2.sha256').write_text(sha(out/'corrective_runtime_v2.json')+'  corrective_runtime_v2.json\n',encoding='ascii')
    write(out/'precision_containment.json',dict(status='DEV17_EXCLUDED_EXIT130_BEFORE_NEURAL_VALIDATION',
        original_attempt_stop_tool_exit=1,stop_tool_error='NoSuchProcess while iterating a descendant list after an owned wrapper was stopped; original log/exit preserved; later helper restricted to python parents.',
        queue_pid_stopped=33424,other_jobs_stopped=False,dev17_reports_SHA_verified=len(receipt['downloaded_verified']),
        partial_or_complete_checkpoint_files_retained=receipt['large_checkpoints_retained_remote']))
    print(json.dumps(dict(status=amendment['correction'],fold1_base_count=registry['reserved_or_spent']['1']['maskco_base'],jobs=jobs)))


if __name__=='__main__':main()
