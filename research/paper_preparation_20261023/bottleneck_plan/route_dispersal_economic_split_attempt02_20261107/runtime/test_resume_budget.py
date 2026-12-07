"""Historical debit, residual parent/child limits and distinct attempt records."""
from pathlib import Path
import tempfile
import zipfile

from canonical_split_plan import build,history_for,validate
from canonical_split_runtime import LIMITS,Pools,cell_limits
from canonical_split_execute import package_payload,make_job,collector


def test_budget(project):
    history=history_for(project)
    assert history['spent']==dict(prep_strict=1955,core_strict=4750081,
        post_closing_strict=42,independent=1243506,forward_attempts=6240)
    assert history['prior_first_failure']=='independent ticket protection: RDS_f0_r101_8300_M'
    assert history['old_C_id']!=history['old_failed_M_id']
    assert cell_limits('M')['independent']==70000
    assert cell_limits('J')['independent']==16000
    assert cell_limits('S_C')['independent']==cell_limits('ALNS')['independent']==8000
    with tempfile.TemporaryDirectory(prefix='_rds02_plan_',dir=project) as td:
        prepared=Path(td)
        plan,scope=build(project,None,prepared)
        assert validate(plan)=='PASS_LOCAL_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_PLAN'
        assert plan['limits']['independent']==16000000-1243506
        assert plan['limits']['core_strict']==1800000000-4750081
        assert plan['limits']['total']==sum(plan['limits'][k] for k in
            ('prep_strict','core_strict','post_closing_strict','independent'))
        assert plan['history']['old_search_starts']==2 and plan['search_starts_max']==303
        assert plan['cells'][0]['execution_source']=='INHERITED_ATTEMPT01'
        assert all(c['execution_source']=='ATTEMPT02' for c in plan['cells'][1:])
        assert scope['artifacts'][0]['path'].endswith('/checkpoint.json')
        pool=Pools(plan['limits'])
        assert pool.first_failure is None and pool.remaining()==plan['limits']
        pool.begin('attempt02_M',domain='online',limits=cell_limits('M'))
        pool.independent_route(70000)
        try:pool.independent_route()
        except RuntimeError:pass
        else:raise AssertionError('M ticket limit not enforced')
        destination=prepared/'payload.zip'
        package_payload(plan,scope,project,Path(__file__).parent,destination)
        with zipfile.ZipFile(destination) as archive:
            names=set(archive.namelist())
        assert 'inherited/attempt01/C/terminal.json.gz' in names
        assert 'inherited/attempt01/failed_M_receipt.json' in names
        assert 'inherited/attempt01/load_receipt.json' in names
        assert 'inherited/attempt01/stage_a_summary.json' in names
        assert '\r' not in make_job(plan,template=True)
        assert 'evidence.zip' in collector(plan)


if __name__=='__main__':
    test_budget(Path(__file__).resolve().parents[5])
    print('PASS_ATTEMPT02_HISTORY_RESIDUAL_ENTRY')
