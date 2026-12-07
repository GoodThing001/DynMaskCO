"""Write-once prospective train-only study and append-only v3 percentage correction."""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
sys.path.insert(0,str(E/'scripts/static_profit'))
from profit_core import fold_definition,verify_research_freeze


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False)


def main():
    out=E/'results/static_delivery/alns_mechanism_20261021';out.mkdir(exist_ok=False)
    train=fold_definition(0)['train']
    cases=[sorted(c for c in train if c.startswith(prefix))[0] for prefix in ('r1','r2','rc1','rc2')]
    assert cases==['r101','r201','rc101','rc201']
    groups=dict(r=cases[:2],rc=cases[2:]);arms=['trained_alns','shuffled_alns','base_maskco'];runs=[]
    for index,(case,seed) in enumerate((c,s) for c in cases for s in (1000,1001)):
        for j,regime in enumerate(('fixed','wall')):
            runs.append(dict(group='cpu',case=case,seed=seed,arm='original_alns',regime=regime))
            offset=(index+j)%3
            for arm in arms[offset:]+arms[:offset]:runs.append(dict(group='r' if case in groups['r'] else 'rc',case=case,seed=seed,arm=arm,regime=regime))
    checkpoint='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev09/outputs/upgraded_teachers/train/maskco_base/checkpoint'
    selected=json.loads((E/'results/static_delivery/algorithm_diagnostics_20261021/selected_recipe.json').read_text(encoding='utf-8'))
    before={}
    for base in (E/'results/static_delivery/algorithm_baselines').iterdir():
        if base.name.startswith(('v0_','v1_','v2_','v3_')):
            for p in base.rglob('*'):
                if p.is_file():before[p.relative_to(E).as_posix()]=sha(p)
    write(out/'baselines_before.json',before)
    readonly={p.relative_to(ROOT).as_posix():sha(p) for root in (ROOT/'MASKCO_code',ROOT/'CC_Compare/models') for p in root.rglob('*.py')}
    write(out/'readonly_before.json',readonly)
    registry=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    write(out/'budget_admission.json',dict(registry_path=registry.relative_to(E).as_posix(),sha256=sha(registry),
        frozen_counts=json.loads(registry.read_text(encoding='utf-8'))['reserved_or_spent'],new_validation_configurations=0,
        accounting='train-only diagnostic under existing base/ALNS lineage; not a new validation identity or reset. Any future candidate validation requires prior parent-budget attribution, not automatically authorized.'))
    plan=dict(created_utc=datetime.now(timezone.utc).isoformat(),registration='local prospective SHA, not external preregistration',
        study='MASKCO heatmap-guided ALNS repair engineering candidate; train-only, not claimed novel/effective/generalizing',
        fold=0,role='train',cases=cases,selection='lexicographically first eligible fold0 train original case per r1/r2/rc1/rc2 family, fixed before outcomes',
        groups=groups,seeds=[1000,1001],arms=['original_alns']+arms,runs=runs,fixed_iterations=32,fixed_cap_s=180,
        probe_prefix_iterations=8,wall_seconds=60,anytime=[1,10,60],neural_training=False,
        checkpoint=dict(path=checkpoint,sha256={'checkpoint.json':selected['checkpoint']['checkpoint_json_sha256'],**selected['checkpoint']['files']}),
        warmup_case=train[0],profile='main_Product1',minimum_quality=.8,value_multiplier=1,
        alns=dict(destroy=['random','related','worst'],remove=10,selector='pinned RouletteWheel [25,5,1,0], decay.8,3x2 slots',
            acceptance='pinned SA max(1,.02 initial loss), .01 end, exponential .98; unchanged',
            original_repairs=['full-position greedy','full-position regret2'],
            candidate_repairs='both two original slots replaced by the SAME guided exact-profit regret2 (two aliases preserve selector dimensions); top8, vectorized, no all-position fallback',
            common_instrumentation='all complete candidate states independently audited before SA; saved best is separate from working state; counters are charged; counter RNG affects all ALNS arms equally, not bit-identical v3 RNG'),
        pairing='shared online NN, fresh caches; ALNS selection/destroy/accept counter streams seed/tag/iteration; random-destroy mask kth prefix matches v3 base sequential RNG; adaptive weights/states/operators may diverge. Heatmap trained/shuffle same forward/permutation-draw/gather pipeline, independent shuffle stream.',
        workload='fixed iterations is NOT automatically fixed candidate work. Count position evaluations, singleton checks, all route requests and cache misses separately. Trained/shuffle full regret10 should have440+55 per repair; verify every pairing, do not assert equal CPU/FLOPs or cache misses. Original ALNS full scans/greedy differs. Same-state prefix probes isolate sorting; not fed back into searches.',
        gate=dict(required='all expected outputs, independent audits, no solver failures/incomplete fixed runs or quota mismatches',
            ranking='same-state probe paired mean trained-minus-shuffled >1U and at least3/4 case means positive',
            search='trained60s mean > each of original_alns/base_maskco/shuffled_alns by1U; fixed32 trained >shuffled by1U; at least3/4 case means trained60 >original and shuffled',
            interpretation='gate only admits proposal for next separately authorized validation; a failure stops this candidate, no extra search. ALNS-vs-base cannot isolate exploration from regret/selection; future no-heatmap regret2 ALNS ablation required.'),
        jobs=[dict(group='cpu',gpu=False,timeout_s=1200),dict(group='r',gpu=True,timeout_s=1800),dict(group='rc',gpu=True,timeout_s=1800)],
        compute='single logicalCPU each solve; neural one explicit5090; CPU/RAM/GPU gates, own tmux/new directories, no other jobs stopped; loading/train-only JIT outside solve but separately timed; init/features/transfers/repair/preaccept audit inside; overrun/closing outside effective budget disclosed',
        failure_policy='retain exit/log/missing cells, no automatic retries/retraining/additional configurations; wall-budget expiry normal only if valid incumbent exists; any quota mismatch prevents equal-work claim and gate',
        statistics='8 case-seed blocks on 4 original instances from only2 geometries, one already-trained checkpoint; descriptive paired effects only, not independent spatial or training repetitions',
        freeze=verify_research_freeze(),budget_sha256=sha(registry),baselines_before_sha256=sha(out/'baselines_before.json'),
        native_sources={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},periodic_automation='remain PAUSED, do not create or restore',outer_test=False,formal_seeds=[],commit_push=False)
    p=E/'configs/static_delivery/alns_mechanism_prereg_v1.json';write(p,plan)
    p.with_suffix('.sha256').write_text(sha(p)+'  '+p.name+'\n',encoding='ascii')
    # Correct the percentage denominator WITHOUT touching any sealed v3 member.
    rows=list(csv.DictReader((E/'results/static_delivery/algorithm_crossfold_20261021/per_instance.csv').open(encoding='utf-8-sig')))
    corrections=[]
    for comp in ('alns','vns'):
        byfold=[]
        for fold in range(4):
            cases_here=sorted({r['case'] for r in rows if int(r['fold'])==fold})
            vals=[]
            for case in cases_here:
                b=next(r for r in rows if int(r['fold'])==fold and r['case']==case and r['method']=='maskco_base')
                c=next(r for r in rows if int(r['fold'])==fold and r['case']==case and r['method']==comp)
                lb=sum(float(b[k]) for k in ('quality_loss_value_U','distance_km','refrigeration_cost_U'))
                lc=sum(float(c[k]) for k in ('quality_loss_value_U','distance_km','refrigeration_cost_U'))
                assert lc>0;vals.append(100*(lc-lb)/lc)
            byfold.append(dict(fold=fold,case_mean_relative_loss_reduction_pct=statistics.mean(vals)))
        corrections.append(dict(comparator=comp,geometry_macro_case_relative_loss_reduction_pct=statistics.mean(r['case_mean_relative_loss_reduction_pct'] for r in byfold),per_fold=byfold))
    write(out/'v3_percentage_correction.json',dict(formula='100*(L_comparator-L_base)/L_comparator per case, mean within geometry then equal mean4; L=quality loss value + distance cost + refrigeration cost; positive=improvement',
        previous_profit_percentages='-0.0263457% ALNS/+0.0692776% VNS were profit-denominator ratios, NOT the frozen relative-loss metric; withdraw as protocol relative-performance percentages. U differences remain correct.',values=corrections))
    print(json.dumps(dict(cases=cases,runs=len(runs),plan_sha256=sha(p),readonly_sources=len(readonly),corrections=corrections)))


if __name__=='__main__':main()
