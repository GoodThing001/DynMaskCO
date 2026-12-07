"""Explicit search-reuse integration whitelist. Abstract oracles only."""
import argparse
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,configure_imports
configure_imports(('static_profit','tests'))
import profit_core
MODULES=('test_static_profit_scope','test_gvns_framework','test_gvns_v2','test_gvns_replay_reuse','test_gvns_reuse_search')
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=E/'results/static_delivery/gvns_reuse_search_20261022/tests');args=p.parse_args()
out=args.out
out.mkdir(exist_ok=False)
suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in MODULES)
stream=io.StringIO()
with patch.object(profit_core,'load_original',side_effect=AssertionError('no real instance read')) as load,patch.object(profit_core,'nearest_neighbour_witness',side_effect=AssertionError('no initializer')) as init:
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    assert load.call_count==init.call_count==0
(out/'tests.log').write_text(stream.getvalue(),encoding='utf-8')
record=dict(tests=result.testsRun,errors=len(result.errors),failures=len(result.failures),whitelist=MODULES,real_instance_loads=0,real_initializations=0)
(out/'result.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(stream.getvalue());print(json.dumps(record))
if not result.wasSuccessful():raise SystemExit(1)
