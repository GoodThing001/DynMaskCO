"""Append-only v3 development baseline with per-member SHA and explicit scope."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify',action='store_true');args=parser.parse_args()
    evidence=E/'results/static_delivery/algorithm_crossfold_20261021'
    target=E/'results/static_delivery/algorithm_baselines/v3_fixed_recipe_crossfold'
    if args.verify:
        lock=read(target/'BASELINE_LOCK.json')
        assert sha(target/'BASELINE_LOCK.json')==(target/'BASELINE_LOCK.sha256').read_text().split()[0]
        assert all(sha(target/n)==h for n,h in lock['files'].items())
        with zipfile.ZipFile(target/'evidence.zip') as z:
            members=json.loads(z.read('ARCHIVE_MANIFEST.json'))
            assert len(z.namelist())==len(members)+1
            assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in members.items())
        print(json.dumps(dict(status='PASS_V3_OUTER_AND_ALL_MEMBER_SHA',members=len(members))));return
    report=read(evidence/'crossfold_audit.json')
    assert report['status']=='COMPLETE_AUDITED_DEVELOPMENT_PANEL'
    assert report['observed_solve_cells']==141 and len(report['training'])==3
    assert report['scientific_freeze']['files']==72 and report['readonly_python_sources_unchanged']==780
    assert report['outer_test_cases_used']==0 and not report['formal_seeds']
    tests=read(evidence/'tests_final.json');assert tests['failures']==tests['errors']==0
    target.mkdir(parents=True,exist_ok=False)
    members={}
    def add(path,name):
        assert name not in members;members[name]=path.read_bytes()
    for p in sorted(evidence.rglob('*')):
        if p.is_file() and p.suffix in ('.json','.py','.sh','.md','.log','.csv','.sha256'):
            add(p,'evidence/'+p.relative_to(evidence).as_posix())
    remote=E/'results/static_delivery/algorithm_dev_20261021/remote'
    jobs=read(evidence/'corrective_runtime_v2.json')['jobs']
    for label in [j['label'] for j in jobs]+['dev17']:
        root=remote/label
        receipt=read(root/'download_verification.json');manifest=read(root/'output_manifest.json')
        assert receipt['exit_code']==(130 if label=='dev17' else 0)
        for n in receipt['downloaded_verified']:assert sha(root/n)==manifest[n]
        for p in sorted(root.rglob('*')):
            if p.is_file() and p.suffix in ('.json','.py','.sh','.log'):add(p,label+'/'+p.relative_to(root).as_posix())
        # Preserve EXACT executed extension source bytes, including earlier orchestration versions.
        with zipfile.ZipFile(root/'payload.zip') as z:
            for name in z.namelist():
                if name.startswith('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/') and name.endswith('.py'):
                    assert hashlib.sha256(z.read(name)).hexdigest()==read(root/'stage.json')['manifest'][name]
                    members[label+'/executed_source/'+Path(name).name]=z.read(name)
    for case in ('c205','c206','c207','c208'):
        path=remote/'dev11/outputs/diagnostics/wall'/('maskco_base_'+case+'_trained_top8_m10.json')
        add(path,'reused_dev11/'+path.name)
    for name in ('identity.json','checkpoints.json','warmups.json'):
        add(remote/'dev11/outputs/diagnostics'/name,'reused_dev11/'+name)
    for name in ('selected_recipe.json','validation_configuration_registry_v2.json'):
        add(E/'results/static_delivery/algorithm_diagnostics_20261021'/name,'previous_identity/'+name)
    for p in (E/'scripts/static_profit').glob('*.py'):add(p,'current_sources/'+p.name)
    for name in ('prepare_static_profit_crossfold.py','static_profit_crossfold_remote.py','static_profit_crossfold_teachers_3080.py',
                 'queue_static_profit_crossfold.py','probe_static_profit_3080.py','probe_crossfold_environment.py',
                 'verify_static_profit_crossfold.py','seal_static_profit_crossfold.py','report_static_profit_crossfold.py',
                 'register_crossfold_precision_correction.py','stop_crossfold_precision_deviation.py',
                 'finalize_static_profit_crossfold.py','monitor_static_profit_crossfold.py'):
        add(E/'tools'/name,'tools/'+name)
    for p in (E/'scripts/tests').glob('test_static_profit*.py'):add(p,'tests/'+p.name)
    for suffix in ('.json','.sha256'):
        p=E/('configs/static_delivery/crossfold_prereg_v1'+suffix);add(p,'registration/'+p.name)
    add(E/'docs/static_delivery_research_20261021/固定配方跨折验证_v3.md','docs/固定配方跨折验证_v3.md')
    manifest={n:hashlib.sha256(b).hexdigest() for n,b in members.items()}
    with zipfile.ZipFile(target/'evidence.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n,b in members.items():z.writestr(n,b)
        z.writestr('ARCHIVE_MANIFEST.json',json.dumps(manifest,indent=2))
    summary=dict(status='SEALED_FIXED_RECIPE_DEVELOPMENT_BASELINE_NOT_FORMAL_METHOD_FREEZE',
        independent_proposed_method=None,failures=report['failures'],geometry_macro=report['geometry_macro'],
        readiness='see evidence/readiness.json; historical geometry visibility and missing independent method remain unresolved',
        outer_test_cases_used=0,formal_seeds=[],large_checkpoints='retained on authorized5090 server; identity/SHA recorded, not a full local weight backup')
    (target/'comparison.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    lock=dict(baseline_id='v3_fixed_recipe_crossfold',files={p.name:sha(p) for p in target.iterdir() if p.is_file()})
    (target/'BASELINE_LOCK.json').write_text(json.dumps(lock,indent=2),encoding='utf-8')
    (target/'BASELINE_LOCK.sha256').write_text(sha(target/'BASELINE_LOCK.json')+'  BASELINE_LOCK.json\n',encoding='ascii')
    print(json.dumps(dict(status=summary['status'],members=len(members),lock_sha256=sha(target/'BASELINE_LOCK.json'))))


if __name__=='__main__':main()
