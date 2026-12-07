"""Artificial 304-effective-slot / 305-attempt report mapping."""
from pathlib import Path
import tempfile
from unittest.mock import patch

from canonical_split_plan import build
from canonical_split_runtime import write,KEYS
from canonical_split_report import report,METRICS


def test_report(project):
    with tempfile.TemporaryDirectory(prefix='_rds02_report_',dir=project) as td:
        root=Path(td);plan,_=build(project,None,root)
        outputs=root/'recovered/outputs';(outputs/'cells').mkdir(parents=True)
        (outputs/'audit').mkdir()
        for cell in plan['cells']:
            directory=outputs/'cells'/cell['id'];directory.mkdir()
            write(directory/'identity.json',cell,new=True)
            write(directory/'terminal.json.gz',dict(failure=None,selected_incumbent_in_budget=True,
                history=[],final=dict(net_benefit_U=1000.,quality_loss_value_U=10.,distance_km=100.,
                    refrigeration_cost_U=1.,used_vehicles=10),
                distance_decomposition=dict(roundtrip_depot_km=70.,customer_internal_km=30.),
                anytime={t:dict(incumbent=None) for t in ('1','10','30','60')},
                timing=dict(budget_s=60.)),new=True)
            write(outputs/'audit'/(cell['id']+'_receipt.json'),dict(status='COMPLETE'),new=True)
        write(outputs/'completion.json',dict(ledger=dict(search_starts=303),quota={}),new=True)
        receipts=[dict(kind='load',id='f0_r0')]
        receipts += [dict(kind='post',id=c['id']) for c in plan['cells']]
        receipts += [dict(kind='search',id=c['id']) for c in plan['cells'][1:]]
        assert len(receipts)==608
        fees=dict(status='PASS',issues=[],known_receipt_totals={k:0 for k in KEYS},
                  producer_totals={k:0 for k in KEYS},records=receipts)
        comparisons={name:dict(by_geometry={g:{metric:0. for metric in METRICS} for g in ('RC','R')},
            RC_positive_cases=0,RC_worst_case_U=0.) for name in
            ('M_minus_C','M_minus_J','M_minus_ALNS','C_minus_ALNS')}
        def decision(matrix,records,**kwargs):
            assert len(records)==304 and records[0]['id']==plan['history']['old_C_id']
            assert kwargs['accounting_closed'] is True
            return dict(status='COMPLETE',decision='STOP_FIXED_RECIPE',checks={},
                        comparisons=comparisons,mechanism={},per_case=[dict(case='artificial')])
        with patch('canonical_split_report.reconstruct',return_value=fees),\
             patch('canonical_split_report.development_decision',side_effect=decision),\
             patch('canonical_split_plan.history_for',return_value=plan['history']):
            result=report(plan,root/'recovered',root/'report',identity_passed=True,numerical_exit=0)
        assert result['valid_cells']==304
        assert result['search_starts']==303 and result['total_search_starts']==305
        assert result['historical_failed_M_cost']==plan['history']['old_failed_M_cost']
        assert result['historical_cost_closed']
        assert result['combined_cost']['core_strict']==4750081


if __name__=='__main__':
    test_report(Path(__file__).resolve().parents[5])
    print('PASS_ATTEMPT02_304_EFFECTIVE_305_ATTEMPTS')
