"""Data-free acceptance before any scientific job is submitted."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    root=Path(__file__).resolve().parent;plan=json.loads((root/'plan.json').read_text())
    sys.path[:0]=[str(root),str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    attempt=os.environ['QUALIFICATION_ATTEMPT']
    result=dict(status='NOT_COMPLETE',real_data_loaded=False,scientific_runs=0,phase=plan['phase'])
    try:
        assert os.sched_getaffinity(0)=={0}
        for path in root.glob('*.py'):ast.parse(path.read_text())
        subprocess.run([sys.executable,'-B','-X','utf8',str(root/'check_split.py')],check=True,timeout=60)
        if not (root/'regroup.so').exists():
            subprocess.run(['g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(root/'regroup.cpp'),'-o',str(root/'regroup.so')],check=True,timeout=60)
            import native_tail
            native_tail.qualify(root)
        name='check_D_fullpath.py' if plan['phase']=='D' else 'check_online_fullpath.py'
        subprocess.run([sys.executable,'-B','-X','utf8',str(root/name)],check=True,timeout=180)
        subprocess.run(['bash','-n',str(root/'job.sh')],check=True,timeout=10)
        result['status']='PASS'
    except BaseException:
        result['error']=traceback.format_exc();raise
    finally:
        with (root/'qualification'/('result_'+attempt+'.json')).open('x') as stream:json.dump(result,stream,indent=2)


if __name__=='__main__':main()
