"""Verify frozen scientific decisions and the registered timing-only recovery."""
import ast
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'economic_feedback_resume02_20261116'


def function(path,name):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    if name=='matrix':
        for item in ast.walk(node):
            if isinstance(item,ast.keyword) and item.arg=='seconds': item.value=ast.Constant(0)
    return ast.dump(node,include_attributes=False)


def main():
    checks=[]
    for file,name in [('mechanism/report.py','decide'),('online/report.py','decision'),('mechanism/stage_plan.py','matrix')]:
        assert function(ROOT/file,name)==function(OLD/file,name),file
        checks.append(file+':'+name)
    for file in ('online/matrix_dev.csv','online/matrix_confirm.csv','online/timing_engine.py',
                 'online/ejection_worker.py','online/feedback.py','online/timing_pipeline.py'):
        assert (ROOT/file).read_bytes()==(OLD/file).read_bytes(),file
        checks.append(file)
    worker=(ROOT/'mechanism/probe_worker.py').read_text(encoding='utf-8')
    for fragment in ('deadline=began+5180','phase_deadline(origin,110,block_deadline)',
                     'phase_deadline(branch_begin,35,block_deadline)','block_deadline=origin+225',
                     'deadline-5120','RuntimeProgress(out)','runtime.finish(\'FAILED\''):
        assert fragment in worker,fragment
    plan=(ROOT/'mechanism/stage_plan.py').read_text(encoding='utf-8')
    for fragment in ('seconds=225','prefix_seconds=110','branch_seconds=35',"'runtime_progress.py'"):
        assert fragment in plan,fragment
    checks.append('worker_and_packaged_phase_limits')
    result=dict(status='PASS',unchanged=checks,real_route_evaluations=0)
    (ROOT/'recovery_scope_check.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__': main()
