"""Register compatibility correction before any valid neural-ALNS iteration."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import zipfile
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    first=E/'configs/static_delivery/alns_mechanism_prereg_v1.json';plan=json.loads(first.read_text(encoding='utf-8'))
    out=E/'results/static_delivery/alns_mechanism_20261021'
    with zipfile.ZipFile(out/'remote/r/payload.zip') as z:
        old=ast.parse(z.read('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/alns_guided_mechanism.py').decode())
    current=ast.parse((E/'scripts/static_profit/alns_guided_mechanism.py').read_text(encoding='utf-8'))
    assert ast.dump(next(n for n in old.body if getattr(n,'name',None)=='base_run'))==ast.dump(next(n for n in current.body if getattr(n,'name',None)=='base_run'))
    plan.update(created_utc=datetime.now(timezone.utc).isoformat(),parent_plan_sha256=sha(first),
        compatibility_correction='v1 passed incomplete residual routes into legacy partial_batch which validates complete100 coverage; all neural ALNS failed before iteration1. v2 passes current full WORKING routes, masks edges, discards target/weight fields before inference. No teacher route or hidden teacher time is used.',
        failures_preserved='m1_r zero-iteration integration failures retained separately; no candidate efficacy conclusion from them; reuse all completed CPU controls and m1_r base controls; no parameter/data/seed change',
        correction_policy='one explicitly registered interface correction, not automatic model/hyperparameter search; no further retry or tuning if corrected candidate fails',
        native_sources={p.name:sha(p) for p in (E/'scripts/static_profit').glob('*.py')},
        reuse=dict(original_alns='remote/cpu',R_base='remote/r',base_function_AST_identical=True),
        all_primary_runs=plan['runs'],new_validation_configurations=0)
    plan['runs']=[r for r in plan['runs'] if r['arm']!='original_alns' and not (r['group']=='r' and r['arm']=='base_maskco')]
    assert len(plan['runs'])==40
    target=first.with_name('alns_mechanism_prereg_v2.json')
    with target.open('x',encoding='utf-8') as f:json.dump(plan,f,indent=2,ensure_ascii=False)
    target.with_suffix('.sha256').write_text(sha(target)+'  '+target.name+'\n',encoding='ascii')
    print(json.dumps(dict(new_plan_sha256=sha(target),corrected_runs=len(plan['runs']),reuse=plan['reuse'])))


if __name__=='__main__':main()
