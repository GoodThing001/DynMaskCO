"""Actual unpacked payload import preflight. Hash I/O separate from denied data I/O."""
import argparse
import ast
import datetime
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys

def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    root=a.workspace.resolve();ext=root/'C-VRP_Cold-chainVehicleRoutingProblem'
    manifest=json.loads((root/'payload_manifest.json').read_text(encoding='utf-8'))
    for n,h in manifest.items():
        path=(root/n).resolve();assert path.is_relative_to(root)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h,n
    assert os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('JAX_PLATFORMS')=='cpu'
    sys.path.insert(0,str(ext/'scripts'));sys.path.insert(0,str(ext/'scripts/static_profit'));sys.path.insert(0,str(ext/'tools'))
    import project_paths
    layout=project_paths.validate_layout();assert Path(layout['workspace_root'])==root
    expected=('models','training','helpers','modules','decoding')
    for folder in expected:assert any(n.startswith('MASKCO_code/'+folder+'/') and n.endswith('.py') for n in manifest),folder
    planpath=ext/'configs/static_delivery/gvns_reuse_search_execution_v1.json';plan=json.loads(planpath.read_text(encoding='utf-8'))
    assert hashlib.sha256(planpath.read_bytes()).hexdigest()==planpath.with_suffix('.sha256').read_text().split()[0]
    policy=ext/plan['access_policy'];assert hashlib.sha256(policy.read_bytes()).hexdigest()==plan['access_sha256']
    os.environ['STATIC_PROFIT_SCOPE_FILE']=str(policy)
    observed=dict(instance_file_attempts=0,task_constructions=0,initializations=0,search_entries=0)
    denied_root=str((ext/'data/classic_static_sources_20261020').resolve()).casefold()
    def audit_hook(event,args):
        if event!='open' or not args or not isinstance(args[0],(str,bytes,os.PathLike)):return
        try:name=str(Path(os.fsdecode(args[0])).resolve()).casefold()
        except (TypeError,ValueError):return
        if name.startswith(denied_root):observed['instance_file_attempts']+=1;raise RuntimeError('preflight must not read instance data')
    sys.addaudithook(audit_hook)
    def profile(frame,event,arg):
        if event!='call':return
        filename=frame.f_code.co_filename.replace('\\','/');fn=frame.f_code.co_name
        category=None
        if filename.endswith('profit_core.py') and fn=='__init__' and type(frame.f_locals.get('self')).__name__=='ProfitTask':category='task_constructions'
        elif fn in ('load_original',) and 'static_coldchain/adapters/' in filename:category='instance_file_attempts'
        elif fn in ('initial','nearest_neighbour_witness') and ('static_profit/' in filename or 'preflight_publication_model_v1.py' in filename):category='initializations'
        elif (fn in ('solve','main') and 'run_gvns_' in filename) or (fn in ('run','vnd','shake') and 'gvns_' in filename) or (fn in ('vns_search','alns_search','classical_search','repair') and '/static_profit/' in filename):category='search_entries'
        if category:observed[category]+=1;raise RuntimeError('preflight execution tripwire: '+category)
    sys.setprofile(profile)
    try:
        from experiment_scope import Scope,restricted_scope,require_case,require_operation,ScopeViolation
        scope=Scope.from_dict(json.loads(policy.read_text(encoding='utf-8')))
        assert scope.allowed==frozenset((0,'train',c) for c in ('r101','r201','rc101','rc201'))
        assert scope.operations==frozenset({'initialize','search'}) and not scope.artifacts
        imports={}
        for name in ('profit_core','profit_search','timed_search','gvns_framework_v2','gvns_reuse_search','run_gvns_reuse_search','gvns_reuse_search_matrix'):
            module=importlib.import_module(name);assert Path(module.__file__).resolve().is_relative_to(root);imports[name]=str(Path(module.__file__).resolve().relative_to(root))
        sys.path.insert(0,str(ext/'comparisons/static_coldchain/upstream/ALNS'))
        import alns
        from alns.accept import SimulatedAnnealing
        from alns.select import RouletteWheel
        assert Path(alns.__file__).resolve().is_relative_to(ext/'comparisons/static_coldchain/upstream/ALNS')
        imports['alns']=str(Path(alns.__file__).resolve().relative_to(root))
        worker=sys.modules['run_gvns_reuse_search'];tree=ast.parse(Path(worker.__file__).read_text(encoding='utf-8'))
        solve=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='solve')
        assert any(isinstance(n,ast.ImportFrom) and n.module=='gvns_framework_v2' and any(x.name=='GVNS' for x in n.names) for n in ast.walk(solve))
        assert any(isinstance(n,ast.ImportFrom) and n.module=='gvns_reuse_search' for n in ast.walk(solve))
        with restricted_scope(scope):
            for case in plan['cases']:require_case(case,0,'train')
            for args in [('c205',0,'validation'),('r102',0,'train'),('r101',0,'test')]:
                try:require_case(*args)
                except ScopeViolation:pass
                else:raise AssertionError('scope widened')
            for operation in ('train','infer','warmup'):
                try:require_operation(operation)
                except ScopeViolation:pass
                else:raise AssertionError('unexpected operation')
        assert all(v==0 for v in observed.values()) and 'jax' not in sys.modules
    finally:sys.setprofile(None)
    result=dict(status='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        workspace=str(root),verified_payload_files=len(manifest),plan_sha256=hashlib.sha256(planpath.read_bytes()).hexdigest(),
        protected_import_phase=observed,manifest_integrity_hashing_is_separate=True,layout=layout,imports=imports,corrected_engine=True,gpu_backend_imported=False)
    if a.out.exists():raise ValueError('preflight receipt exists; use a new path')
    a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:result[k] for k in ('status','verified_payload_files','protected_import_phase')}))
if __name__=='__main__':main()
