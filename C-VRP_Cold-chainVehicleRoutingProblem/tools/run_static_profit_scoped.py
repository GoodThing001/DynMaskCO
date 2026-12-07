"""Explicit access-policy launcher; not an experiment admission or budget reset."""
import argparse
import os
from pathlib import Path
import runpy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import current_scope,restricted_scope

ENTRIES={'run':'run.py','crossfold':'crossfold.py'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scope-file',required=True,type=Path)
    p.add_argument('--entry',required=True,choices=ENTRIES)
    p.add_argument('arguments',nargs=argparse.REMAINDER);args=p.parse_args()
    os.environ['STATIC_PROFIT_SCOPE_FILE']=str(args.scope_file.resolve())
    scope=current_scope()
    if not scope.operations:p.error('metadata/test-only policy cannot launch a solver or trainer')
    target=E/'scripts/static_profit'/ENTRIES[args.entry]
    sys.argv=[str(target)]+(args.arguments[1:] if args.arguments[:1]==['--'] else args.arguments)
    with restricted_scope(scope):runpy.run_path(str(target),run_name='__main__')

if __name__=='__main__':main()
