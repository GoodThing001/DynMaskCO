"""No-data acceptance of the actual plan, launch and recovery wiring."""
import json
from pathlib import Path
import tempfile

from canonical_split_execute import make_job, collector
from canonical_split_plan import build, validate


def test_entry(project):
    with tempfile.TemporaryDirectory(prefix='_rds_fixture_', dir=project) as temporary:
        prepared = Path(temporary)
        (prepared / 'stage_a').mkdir()
        (prepared / 'stage_a' / 'summary.json').write_text(json.dumps(dict(
            decision='PROCEED_STAGE_B', quota=dict(stage_a_strict=17,
                independent=11, operations={}, first_failure=None))), encoding='utf-8')
        plan, scope = build(project, None, prepared)
        assert validate(plan) == 'PASS_LOCAL_ROUTE_DISPERSAL_SPLIT_304_PLAN'
        assert len(plan['cells']) == 304
        assert {c['arm'] for c in plan['cells']} == {'S_C', 'M', 'J', 'ALNS'}
        assert {c['search_seed'] for c in plan['cells']} == {8300, 8301}
        assert plan['limits']['independent'] == 10000000 - 11
        assert plan['paths']['workspace'].startswith('/home/hzeng/project/MASKCO-Main/')
        assert plan['paths']['local_attempt'].startswith(str(project))
        assert scope['artifacts'][0]['path'].endswith('/checkpoint.json')
        script = make_job(plan, template=True)
        assert '\r' not in script and 'taskset -c' in script and 'canonical_split_entry.py' in script
        assert 'M' in {c['arm'] for c in plan['cells']}
        assert 'evidence.zip' in collector(plan)


if __name__ == '__main__':
    project = Path(__file__).resolve().parents[5]
    test_entry(project)
    print('PASS_DISPERSAL_PLAN_ENTRY_RECOVERY')
