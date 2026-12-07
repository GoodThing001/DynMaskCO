"""Extend the active registry to ten; keep the seven-method metadata as evidence."""
import hashlib
import json
from pathlib import Path
import sys

from acquire_additional_baselines import CC, ROOT, OUT, METHODS, verify

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    verify()
    registry=CC/'configs/methods.json';pins_path=CC/'configs/SOURCE_PINS.json'
    old=read(registry);pins=read(pins_path)
    assert len(old['selected_by_user'])==7 and len(pins)==6,'refusing repeat registration'
    for p in (registry,pins_path):
        with (OUT/('before_expansion_'+p.name)).open('xb') as dest:dest.write(p.read_bytes())
    details={
      'AttentionModel':dict(paper_title='Attention, Learn to Solve Routing Problems!',venue='ICLR 2019',
            paper_url='https://openreview.net/forum?id=ByxBFsRqYm',native_entry='models/AttentionModel/run.py',
            native_task='CVRP construction with REINFORCE and rollout baseline',
            adaptation='Add explicit frozen time windows, dispatch/quality feasibility and full net-benefit reward; train only on allowed geometry roles'),
      'POMO':dict(paper_title='POMO: Policy Optimization with Multiple Optima for Reinforcement Learning',venue='NeurIPS 2020',
            paper_url='https://proceedings.neurips.cc/paper/2020/hash/f231f2107df69eab0a3862d50018a9b2-Abstract.html',
            native_entry='models/POMO/NEW_py_ver/CVRP/POMO/train_n100.py',
            native_task='CVRP multi-start policy; NEW_py_ver is author 2021 restructuring, OLD_ipynb_ver is original-paper code',
            adaptation='Keep genuine multi-start policy and baseline; add hard TW/quality/return masks and full net-benefit reward, no synthetic customer generation'),
      'CaDA':dict(paper_title='CaDA: Cross-Problem Routing Solver with Constraint-Aware Dual-Attention',venue='ICML 2025',
            paper_url='https://proceedings.mlr.press/v267/li25bi.html',native_entry='models/CaDA/100/run.py',
            native_task='16 cross-problem VRP variants; constraint prompts with global and sparse attention',
            adaptation='Extend constraint prompt and state/masking for frozen transport quality; same-objective fine-tuning/training; external HF checkpoints absent'),
    }
    for spec in METHODS:
        method=spec['method'];prov=CC/'models'/method/'SNAPSHOT_PROVENANCE.json'
        meta=read(prov)
        old['selected_by_user'].append(method)
        old['methods'].append(dict(method=method,model_dir='models/'+method,
              status='source_downloaded_requires_frozen_profit_adaptation_and_training',
              formal_comparison_qualified=False,runtime_implementation=None,
              pretrained_quality_profit_claim=False,source_downloaded=True,
              source_commit=spec['commit'],**details[method]))
        pins.append(dict(method=method,snapshot_name=method,upstream_repo=spec['repo'],commit=spec['commit'],
              original_provenance=prov.relative_to(ROOT).as_posix(),original_provenance_sha256=sha(prov),
              full_snapshot_remains_at=meta['archive'],archive_sha256=meta['archive_sha256'],
              distributed_asset_destinations_recorded_in_provenance=True))
    old.update(selection_basis='User requested approximately ten comparators and local open-source downloads; adviser added AttentionModel/POMO/CaDA for classic construction, multi-start, and constraint-aware coverage',
       current_comparator_count=10,official_code_snapshots=9,custom_implementations=['VNS'],
       direct_reference_not_counted=dict(method='objective_adapted_MaskCO',source='MASKCO_code',
           implementation='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py'),
       proposed_and_ablations_not_counted=True,
       execution_instruction='CC_Compare/docs/执行端Codex_十方法复现任务.txt',
       download_does_not_establish_replication=True,formal_analysis_plan_unchanged=True,
       source_verifier='CC_Compare/scripts/verify_layout.py',
       historical_seven_method_migration_plan_retained=True)
    save(registry,old);save(pins_path,pins)
    save(OUT/'registration.json',dict(methods=old['selected_by_user'],source_snapshots=len(pins),
        original_methods_sha256=sha(OUT/'before_expansion_methods.json'),
        original_pins_sha256=sha(OUT/'before_expansion_SOURCE_PINS.json'),
        methods_sha256=sha(registry),source_pins_sha256=sha(pins_path),
        original_research_freeze_modified=False,official_source_bytes_modified=False,
        formal_analysis_plan_modified=False,third_party_code_executed=False))
    print(json.dumps(dict(method_count=10,official_source_snapshots=9,added=[s['method'] for s in METHODS])))

if __name__=='__main__':main()
