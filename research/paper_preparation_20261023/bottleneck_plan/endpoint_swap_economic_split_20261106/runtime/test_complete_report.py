"""Artificial complete recovered matrix through the actual report entry."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from canonical_split_runtime import read, write
import canonical_split_report as report_module


def check():
    package=Path(__file__).resolve().parent.parent
    project=package.parents[3]
    plan=read(package/'plan_DISABLED.json')
    short=project/'_ess01_fixture'
    short.mkdir(exist_ok=True)
    assert short.resolve().is_relative_to(project.resolve())
    with tempfile.TemporaryDirectory(dir=short) as temporary:
        root=Path(temporary)
        outputs=root/'recovered/outputs'
        write(outputs/'completion.json',dict(status='COMPLETE',
            ledger=dict(search_starts=304,post_seconds=1.0),quota={}),new=True)
        for cell in plan['cells']:
            rc=cell['geometry']=='RC'
            arm=cell['arm']
            delta=30 if arm=='T' and rc else 20 if arm=='F' and rc else 0
            net=1000+delta
            depot=70 if arm=='T' and rc else 100
            internal=195 if arm=='T' and rc else 200
            final=dict(net_benefit_U=net,quality_loss_value_U=100,
                       refrigeration_cost_U=50,used_vehicles=10,distance_km=depot+internal)
            terminal=dict(final=final,distance_decomposition=dict(
                roundtrip_depot_km=depot,customer_internal_km=internal),
                failure=None,selected_incumbent_in_budget=True,
                history=[dict(elapsed_s=1.0)],
                anytime={str(point):dict(incumbent=None) for point in (1,10,30,60)},
                timing=dict(budget_s=60),
                split=dict(final_selected_swaps=1 if arm=='T' else 0,events=[]))
            write(outputs/'cells'/cell['id']/'terminal.json.gz',terminal,new=True)
            write(outputs/'audit'/(cell['id']+'_receipt.json'),dict(status='COMPLETE'),new=True)
        receipts=[dict(kind='load',id='f0_r0')]
        receipts.extend(dict(kind=kind,id=cell['id']) for cell in plan['cells']
                        for kind in ('search','post'))
        accounting=dict(status='PASS',records=receipts,issues=[])
        with patch.object(report_module,'reconstruct',return_value=accounting):
            result=report_module.report(plan,root/'recovered',root/'report',
                                        identity_passed=True,numerical_exit=0)
        assert result['status']=='COMPLETE'
        assert result['decision']=='PROPOSE_INDEPENDENT_CONFIRMATION'
        assert (root/'report/paired_by_case.csv').is_file()
        assert len((root/'report/matrix_status_304.csv').read_text(encoding='utf-8-sig').splitlines())==305
        assert (root/'report/RESULTS.md').is_file()
    print('PASS complete 304-cell report, paired table and fixed decision')


if __name__=='__main__':
    check()
