"""Explicit data-free whitelist, no discovery and no real case loading."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'));sys.path.insert(0,str(E/'scripts/tests'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    import profit_core
    modules=('test_static_profit_scope','test_gvns_framework')
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in modules)
    args.out.mkdir(parents=True,exist_ok=False);stream=io.StringIO()
    with patch.object(profit_core,'load_original',side_effect=AssertionError('No real dataset')) as loader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('No real initialization')) as init:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
        assert loader.call_count==init.call_count==0
    (args.out/'tests.log').write_text(stream.getvalue(),encoding='utf-8')
    files=list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/tests'/(n+'.py') for n in modules]+[Path(__file__)]
    record=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),modules=modules,
        real_instance_loads=0,real_initializations=0,real_searches=0,source_sha256={p.relative_to(E).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    (args.out/'result.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(stream.getvalue());print(json.dumps({k:v for k,v in record.items() if k!='source_sha256'}))
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
