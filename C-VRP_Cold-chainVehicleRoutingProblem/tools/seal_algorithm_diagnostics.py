"""Seal completed diagnostics and continuation evidence, preserving all previous versions."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as EXT


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify',action='store_true');args=p.parse_args()
    results=EXT/'results/static_delivery'
    evidence=results/'algorithm_diagnostics_20261021'
    out=results/'algorithm_baselines/v2_diagnostic_fold0'
    if args.verify:
        lock=read(out/'BASELINE_LOCK.json')
        assert sha(out/'BASELINE_LOCK.json')==(out/'BASELINE_LOCK.sha256').read_text().split()[0]
        for name,expected in lock['files'].items():assert sha(out/name)==expected
        print(json.dumps(dict(status='PASS_DIAGNOSTIC_V2_ARCHIVE_SHA',files=len(lock['files']))));return
    if out.exists():raise ValueError('Never replace previous baseline; --verify only')
    diag=read(evidence/'diagnostic_audit.json');continuation=read(evidence/'continuation_audit.json')
    assert diag['status']=='PASS_INDEPENDENT_CONTRIBUTION_DIAGNOSTIC'
    assert continuation['status']=='PASS_REGISTERED_TRAINING_AND_CHECKPOINT_SELECTION'
    final=read(evidence/'final_delivery.json')
    assert final['scientific_files_unchanged']==72 and final['readonly_python_sources_unchanged']==780
    assert final['tests']['failures']==final['tests']['errors']==0
    budget=read(evidence/'validation_configuration_registry_v2.json')
    assert all(n<=12 for n in budget['reserved_or_spent_fold0'].values())
    out.mkdir(parents=True)
    report=dict(status='SEALED_FOLD0_DEVELOPMENT_DIAGNOSTICS_NOT_FORMAL_METHOD_FREEZE',
        diagnostic=diag,continuation=continuation,budget=budget,verification=final,
        checkpoint_storage='Large NPZ weights/optimizer remain on authorized server; checkpoint files/SHA/paths are recorded. This is not a full local weight backup.')
    (out/'comparison.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    files={}
    def add(path,name):
        if name in files:raise ValueError('Duplicate archive name')
        files[name]=path
    for path in sorted(evidence.rglob('*')):
        if path.is_file():add(path,'audit/'+path.relative_to(evidence).as_posix())
    for label in ('dev11','dev12'):
        root=results/'algorithm_dev_20261021/remote'/label
        receipt=read(root/'download_verification.json');manifest=read(root/'output_manifest.json')
        assert receipt['exit_code']==0
        for name in receipt['downloaded_verified']:assert sha(root/name)==manifest[name]
        for path in sorted(root.rglob('*')):
            if path.is_file() and path.suffix in ('.json','.py','.sh','.log'):
                add(path,label+'/'+path.relative_to(root).as_posix())
    for path in (EXT/'scripts/static_profit').glob('*.py'):add(path,'current_interface/'+path.name)
    for name in ('verify_static_profit_diagnostics.py','verify_static_profit_continuation.py','audit_validation_budget.py','seal_algorithm_diagnostics.py'):
        add(EXT/'tools'/name,'audit_tools/'+name)
    for name in ('算法诊断与计时_v1.md','算法诊断与续训结果_v1.md'):
        add(EXT/'docs/static_delivery_research_20261021'/name,'docs/'+name)
    for suffix in ('.json','.sha256'):
        path=EXT/('configs/static_delivery/diagnostic_prereg_v1'+suffix);add(path,'registration/'+path.name)
    archive_manifest={name:sha(path) for name,path in files.items()}
    with zipfile.ZipFile(out/'evidence.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name,path in files.items():z.write(path,name)
        z.writestr('ARCHIVE_MANIFEST.json',json.dumps(archive_manifest,indent=2))
    lock=dict(baseline_id='v2_diagnostic_fold0',files={p.name:sha(p) for p in out.iterdir() if p.is_file()})
    (out/'BASELINE_LOCK.json').write_text(json.dumps(lock,indent=2),encoding='utf-8')
    (out/'BASELINE_LOCK.sha256').write_text(sha(out/'BASELINE_LOCK.json')+'  BASELINE_LOCK.json\n',encoding='ascii')
    print(json.dumps(dict(status=report['status'],archived_files=len(files),lock_sha256=sha(out/'BASELINE_LOCK.json'),output=str(out))))


if __name__=='__main__':main()
