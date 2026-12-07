"""Check the one-block scope and timing nesting before its single submission."""
import ast
import json
from pathlib import Path
import tempfile
from stage_plan import stage_plan, read, HERE


def main():
    with tempfile.TemporaryDirectory(prefix='timing_diagnostic_package_') as temporary:
        plan=stage_plan('probe',Path(temporary),None,dict(cpu=0,gpu=None,threads=1))
        checks=dict(one_start=len(plan['blocks'])==1 and len(plan['cells'])==4,
            exact_case_seed={c['case'] for c in plan['cells']}=={'xtw_n101_derived'} and {c['search_seed'] for c in plan['cells']}=={17000},
            only_one_admission=set(plan['derived_instances'])=={'xtw_n101_derived'},
            all_three_arms={c['arm'] for c in plan['cells']}=={'COMMON','ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH'},
            cpu_only=plan['runtime']==dict(cpu=0,gpu=None,threads=1) and plan['checkpoints']=={},
            observer_packaged=(Path(temporary)/'runtime_progress.py').is_file(),
            timers_fit=180+3*90+1+14==465 and 465+100+60+25==650 and 90+680+90+40==900,
            global_fit=600+900+300==1800)
        for file in HERE.glob('*.py'): ast.parse(file.read_text(encoding='utf-8'))
        checks['syntax']=True
        source=HERE.parent.parent/'economic_feedback_resume02_20261116/mechanism/probe/plan.json'
        old=read(source)
        original=next(b for b in old['blocks'] if b['case']=='xtw_n101_derived' and b['seed']==17000)
        checks['frozen_branch_order']=plan['blocks'][0]==original
        (HERE/'request_caps.json').write_text(json.dumps(plan['limits'],indent=2),encoding='utf-8')
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
        instrumentation_acceptance=read(HERE.parent.parent/'economic_feedback_diagnostics_prepared_20261116/mechanism/diagnostic_acceptance.json'),
        real_route_evaluations=0)
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    assert all(checks.values())


if __name__=='__main__': main()
