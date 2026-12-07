"""Allowlisted DATA-FREE gate tests only. No unittest discovery or solver fixtures."""
import argparse
import io
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import current_scope

MODULES=('test_static_profit_scope',)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--modules',nargs='+',default=list(MODULES))
    p.add_argument('--out',type=Path,default=E/'results/static_delivery/method_identity_design_20261021/gate_tests')
    args=p.parse_args()
    if len(set(args.modules))!=len(args.modules) or any(n not in MODULES for n in args.modules):
        p.error('only the explicit data-free test whitelist is allowed; no generic discovery')
    os.environ['STATIC_PROFIT_SCOPE_FILE']=str(E/'configs/static_delivery/method_audit_access_v1.json')
    scope=current_scope()
    assert scope.operations==frozenset() and not scope.artifacts
    sys.path.insert(0,str(E/'scripts/tests'))
    import profit_core
    args.out.mkdir(parents=True,exist_ok=False)
    stream=io.StringIO();start=time.perf_counter()
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in args.modules)
    with patch.object(profit_core,'load_original',side_effect=AssertionError('original dataset reader forbidden in data-free tests')) as reader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('initializer forbidden in data-free tests')) as initializer:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
        assert reader.call_count==initializer.call_count==0
    (args.out/'tests.log').write_text(stream.getvalue(),encoding='utf-8')
    report=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),elapsed_s=time.perf_counter()-start,
        modules=args.modules,scope_id=scope.scope_id,instance_files_read=0,teachers_read=0,checkpoint_weights_read=0,
        searches=0,training_updates=0,validation_experiments=0,scope='mocked metadata and static source only; no original instance loading',
        preserves_prior_access_disclosure=True,observed_original_loader_calls=reader.call_count,observed_initializer_calls=initializer.call_count,
        tested_source_sha256={p.relative_to(E).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in
            list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/tests/test_static_profit_scope.py',Path(__file__)]})
    (args.out/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(stream.getvalue());print(json.dumps(report))
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
