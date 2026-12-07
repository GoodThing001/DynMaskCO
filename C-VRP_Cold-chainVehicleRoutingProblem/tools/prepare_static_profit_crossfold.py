"""Write once, before runs: cumulative budget, method identities and fixed plan."""
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False)


def main():
    out=E/'results/static_delivery/algorithm_crossfold_20261021';out.mkdir(exist_ok=False)
    previous=E/'results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json'
    old=json.loads(previous.read_text(encoding='utf-8'))
    counts=old['historical_counts']
    counts['0']=old['reserved_or_spent_fold0'].copy()
    entries=[]
    for fold in range(4):
        for method in ('maskco_base','alns','vns'):
            reuse=fold==0 and method=='maskco_base'
            if not reuse:counts[str(fold)][method]+=1
            entries.append(dict(fold=fold,method=method,charge=0 if reuse else 1,
                identity=method,configuration='strict60_fixed1440_mask20_remove10_top8' if method=='maskco_base' else 'strict60_seed1000_1000000_fixed_operators',
                origin='dev11/wall/maskco_base_*_trained_top8_m10.json' if reuse else 'prospective dev13..dev19',
                state='REUSED_COMPLETE' if reuse else 'RESERVED_NO_REFUND_ON_FAILURE'))
    registry=dict(cap=12,created_utc=datetime.now(timezone.utc).isoformat(),
        previous_registry=str(previous.relative_to(E)),previous_sha256=sha(previous),
        inherited_history=old,new_entries=entries,reserved_or_spent=counts,
        remaining={f:{m:12-v for m,v in methods.items()} for f,methods in counts.items()},
        accounting='same original method identities; cases/repeats within this single fixed setting not additional configurations; failures never refunded; no tuning')
    write(out/'validation_configuration_registry_v3.json',registry)
    jobs=[dict(label='dev'+str(13+f),fold=f,phase='classical',timeout_s=60*2*n+600) for f,n in enumerate([4,23,15,5])]
    jobs += [dict(label='dev'+str(16+f),fold=f,phase='pipeline',timeout_s=60*n+2400) for f,n in [(1,23),(2,15),(3,5)]]
    recipe=json.loads((E/'results/static_delivery/algorithm_diagnostics_20261021/selected_recipe.json').read_text())
    plan=dict(created_utc=registry['created_utc'],purpose='fixed recipe crossfold DEVELOPMENT validation, not formal hypothesis confirmation',
        jobs=jobs,seed=1000,formal_seeds=[],outer_test=False,fold0_base='reuse dev11 trained_top8_m10 strict60; 12/12 exhausted',
        methods=['maskco_base','alns','vns'],independent_proposed_method=None,D='candidate only, not run again',
        model='full original CVRPModel backbone; 1440 steps from scratch, batch1, AdamW lr1e-4 wd1e-4 clip1, shuffled seed1001, mask20 seed1000',
        search='60s; remove10 top8; compiled/highest/vectorized; exact profit regret2 and singleton; no all-position fallback; 1000000 work ceiling',
        teachers='fresh only current fold train, six kinetic/qmin conditions, nominal price; VNS .2s max1000 seed1000 then ALNS 1s max100000 seed1000 monotone refinement; audited labels',
        teacher_limitations='same algorithmic rule as selected recipe, wall-time teacher labels hardware dependent; not identical labels across hardware; record iterations and before/after values',
        warmup='first sorted existing current-fold train case; all cases 100 customers; no hardcoded r101',
        classical='pinned official ALNS framework with current fixed destroy/repair/SA/RouletteWheel; native VNS relocate/swap/reverse/merge; same exact profit objective; no parameter selection',
        accounting='independent cache per solve; shared online NN; one CPU each solve, neural one GPU; loading and train-only warmup separately; all initialization/features/transfers/repair/preaccept independent audit timed; no late candidates; final audit/overrun disclosed',
        resource_monitoring='own process-tree sampled RSS and per-process GPU MiB; JAX allocator stats when available; historical fold0 peaks absent, explicitly unavailable',
        failure_policy='no automatic retry, no refill/refund, no result-dependent changes; retain exit/log/partial outputs; abort pipeline training failure; all expected cells including missing counted; timeout job shell retains exit124',
        analysis='case and fold means; four equal-weight geometry means; paired differences and net benefit decomposition, rates/vehicles/timing; descriptive only, no independent 47-geometry or untouched-test claim',
        selected_recipe=recipe,registry_sha256=sha(out/'validation_configuration_registry_v3.json'))
    path=E/'configs/static_delivery/crossfold_prereg_v1.json';write(path,plan)
    path.with_suffix('.sha256').write_text(sha(path)+'  '+path.name+'\n',encoding='ascii')
    source={}
    for root in (E.parent/'MASKCO_code',E.parent/'CC_Compare/models'):
        for p in root.rglob('*.py'):source[p.relative_to(E.parent).as_posix()]=sha(p)
    write(out/'readonly_sources_before.json',source)
    native={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')}
    write(out/'method_source_identity.json',dict(native=native,upstream_readonly=source,
        alns_provenance=json.loads((E/'comparisons/static_coldchain/upstream/ALNS/SNAPSHOT_PROVENANCE.json').read_text()),
        methods=dict(maskco_base='profit_neural original backbone + profit_core partial features + timed_search guided + exact repair; selected adaptation reference',
        proposed=None,directed_only='directed partial context, successor labels, asymmetric query/key head; negative relative evidence retained',
        alns='official pinned framework, native exact-objective operators and strict timing wrapper',vns='native full-profit relocate/swap/reverse/merge and strict timing wrapper')))
    print(json.dumps(dict(out=str(out),prereg_sha256=sha(path),counts=counts,jobs=jobs)))


if __name__=='__main__':main()
