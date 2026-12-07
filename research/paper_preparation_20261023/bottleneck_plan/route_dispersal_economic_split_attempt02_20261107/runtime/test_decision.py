"""Artificial paired gate check for the fixed 304-slot development decision."""
from pathlib import Path
from unittest.mock import patch

from canonical_split_plan import cells_for
from canonical_split_report import development_decision


def test_decision(project):
    matrix = cells_for(project)
    scores = {}
    records = []
    for cell in matrix:
        arm, geometry = cell['arm'], cell['geometry']
        benefit = 1000 + (30 if arm == 'M' and geometry == 'RC' else
                          20 if arm == 'J' and geometry == 'RC' else 0)
        depot = 100 - (30 if arm == 'M' and geometry == 'RC' else 0)
        vehicles = 10 - (1 if arm == 'M' and geometry == 'RC' else 0)
        scores[cell['id']] = dict(final=dict(net_benefit_U=benefit,
            quality_loss_value_U=100., refrigeration_cost_U=10., used_vehicles=vehicles),
            distance_decomposition=dict(roundtrip_depot_km=depot, customer_internal_km=50.),
            split=dict(dispersal_events=[]))
        records.append(dict(id=cell['id'], status='COMPLETE', audit_complete=True,
            credited_seconds=60, accepted_after_deadline=0, U=benefit))
    with patch('canonical_split_report.read', side_effect=lambda path: scores[Path(path).parent.name]):
        decision = development_decision(matrix, records, accounting_closed=True, out=project)
    assert decision['decision'] == 'PROPOSE_INDEPENDENT_CONFIRMATION'
    assert decision['comparisons']['M_minus_C']['RC_positive_cases'] == 15
    assert decision['comparisons']['M_minus_J']['by_geometry']['RC']['net_benefit_U'] == 10
    incomplete = development_decision(matrix, records[:-1], accounting_closed=True, out=project)
    assert incomplete['status'] == 'NOT_COMPLETE'


if __name__ == '__main__':
    test_decision(Path(__file__).resolve().parents[5])
    print('PASS_DISPERSAL_DECISION')
