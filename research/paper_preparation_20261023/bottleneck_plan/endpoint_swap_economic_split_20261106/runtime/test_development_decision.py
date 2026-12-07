"""Artificial paired matrix for the locked RC development gate."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from canonical_split_runtime import read
import canonical_split_report as report


def fixture(matrix, *, f_matches_t=False):
    terminal, audits = {}, []
    for cell in matrix:
        rc = cell['geometry'] == 'RC'
        arm = cell['arm']
        delta = (30 if arm == 'T' else 30 if f_matches_t and arm == 'F' else
                 20 if arm == 'F' else 0) if rc else 0
        benefit = 1000 + delta
        depot = 70 if arm == 'T' and rc else 100
        internal = 195 if arm == 'T' and rc else 200
        terminal[cell['id']] = dict(final=dict(net_benefit_U=benefit,
            quality_loss_value_U=100,refrigeration_cost_U=50,used_vehicles=10),
            distance_decomposition=dict(roundtrip_depot_km=depot,
                customer_internal_km=internal),
            split=dict(final_selected_swaps=1 if arm == 'T' else 0,events=[]))
        audits.append(dict(id=cell['id'],status='COMPLETE',audit_complete=True,
                           credited_seconds=60,accepted_after_deadline=0,U=benefit))
    return terminal,audits


def check():
    package=Path(__file__).resolve().parent.parent
    matrix=read(package/'plan_DISABLED.json')['cells']
    assert len(matrix)==304
    for equal,expected in ((False,'PROPOSE_INDEPENDENT_CONFIRMATION'),
                           (True,'STOP_FIXED_RECIPE')):
        terminal,audits=fixture(matrix,f_matches_t=equal)
        with patch.object(report,'read',side_effect=lambda path: terminal[Path(path).parent.name]):
            result=report.development_decision(matrix,audits,accounting_closed=True,
                                               out=Path('unused'))
        assert result['decision']==expected
        assert result['comparisons']['T_minus_C']['by_geometry']['RC']['net_benefit_U']==30
        assert result['comparisons']['T_minus_C']['RC_positive_cases']==15
    print('PASS 304 paired rows, RC/R aggregation and fixed T-F gate')


if __name__=='__main__':
    check()
