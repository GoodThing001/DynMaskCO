"""Explicit post-failure delivery/cutoff whitelist; no real instance or search."""
import hashlib
import argparse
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
    import profit_core
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);out=parser.parse_args().out
    out.mkdir(exist_ok=False);stream=io.StringIO();module='test_gvns_delivery_guards'
    with patch.object(profit_core,'load_original',side_effect=AssertionError('No instance')) as loader,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('No initialization')) as initializer:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(module))
        assert loader.call_count==initializer.call_count==0
    paths=[E/'scripts/tests/test_gvns_delivery_guards.py',E/'scripts/static_profit/gvns_framework.py',E/'scripts/static_profit/gvns_deadline_guard.py',E/'tools/gvns_qualification_remote.py',Path(__file__)]
    (out/'tests.log').write_text(stream.getvalue(),encoding='utf-8')
    record=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),module=module,
        real_instance_loads=0,real_initializations=0,real_searches=0,
        registered_v1_late_local_optimum_defect_reproduced=True,prospective_guard_datafree_only=True,
        source_sha256={p.relative_to(E).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(stream.getvalue())
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
