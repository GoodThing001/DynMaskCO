"""No-data acceptance of the actual stage worker and audit interfaces."""
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    root=Path(__file__).resolve().parent;plan=json.loads((root/'plan.json').read_text())
    sys.path[:0]=[str(root),str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
    (root/'qualification').mkdir(exist_ok=True);(root/'outputs').mkdir(exist_ok=True)
    result=dict(status='NOT_COMPLETE',phase=plan['phase'],real_data_loaded=False,numerical_experiments_started=0)
    try:
        assert os.sched_getaffinity(0)=={0}
        subprocess.run([sys.executable,'-B',str(root/'detect_resources.py'),'-o',str(root/'qualification'/('resources_'+os.environ['QUALIFICATION_ATTEMPT']+'.json'))],check=True,timeout=30)
        import diagnostic_worker
        diagnostic_worker.configure(plan)
        subprocess.run([sys.executable,'-B','-X','utf8',str(root/'check_filter.py')],check=True,timeout=90)
        if plan['phase']=='D':
            for name in ('check_diagnostic_core.py','check_diagnostic_fullpath.py'):
                subprocess.run([sys.executable,'-B','-X','utf8',str(root/name)],check=True,timeout=180)
            failure_env=dict(os.environ,QUALIFICATION_ATTEMPT=os.environ['QUALIFICATION_ATTEMPT']+'_failure')
            subprocess.run([sys.executable,'-B','-X','utf8',str(root/'check_diagnostic_fullpath.py'),str(root/'plan.json'),'--failure'],env=failure_env,check=True,timeout=180)
        else:
            if not (root/'outputs/native_qualification.json').exists():
                subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(root/'regroup.cpp'),'-o',str(root/'regroup.so')],check=True,timeout=60)
                from native_tail import qualify
                qualify(root)
            assert json.loads((root/'outputs/native_qualification.json').read_text())['status']=='PASS'
            for name in ('check_sessions.py','check_online_fullpath.py'):
                subprocess.run([sys.executable,'-B','-X','utf8',str(root/name)],check=True,timeout=180)
            import online_worker
            online_worker.configure_runtime(plan)
            assert online_worker.worker.CELL_OUTER==plan['cell_protection_s']
            assert online_worker.worker.WORKER_SECONDS==plan['worker_s']
        subprocess.run(['bash','-n',str(root/'job.sh')],check=True,timeout=10)
        result.update(status='PASS',filter_semantics='PASS',actual_worker_audit_report='PASS')
    except BaseException:
        result['error']=traceback.format_exc();raise
    finally:
        target=root/'qualification'/('result_'+os.environ['QUALIFICATION_ATTEMPT']+'.json')
        with target.open('x') as f:json.dump(result,f,indent=2)


if __name__=='__main__':main()
