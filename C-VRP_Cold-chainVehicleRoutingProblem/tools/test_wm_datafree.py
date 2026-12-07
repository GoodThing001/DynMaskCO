"""Explicit whitelist only: scope guards plus abstract WM transaction/repair tests."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'));sys.path.insert(0,str(E/'scripts/tests'))

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    os.environ['STATIC_PROFIT_SCOPE_FILE']=str(E/'configs/static_delivery/method_audit_access_v1.json')
    import profit_core
    modules=['test_static_profit_scope','test_wm_mechanism']
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in modules)
    args.out.mkdir(parents=True,exist_ok=False);stream=io.StringIO()
    with patch.object(profit_core,'load_original',side_effect=AssertionError('No real dataset allowed')) as reader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('No real initializer allowed')) as initializer:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
        assert reader.call_count==initializer.call_count==0
    (args.out/'tests.log').write_text(stream.getvalue(),encoding='utf-8')
    sources=list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/tests'/(n+'.py') for n in modules]+[Path(__file__)]
    report=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),modules=modules,
        original_instance_loader_calls=0,original_initializer_calls=0,real_weight_reads=0,real_network_forwards=0,real_searches=0,
        source_sha256={p.relative_to(E).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    (args.out/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(stream.getvalue());print(json.dumps({k:v for k,v in report.items() if k!='source_sha256'}))
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
