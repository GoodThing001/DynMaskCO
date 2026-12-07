"""Independently reconcile saved tables against source JSON records and archived summaries."""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))


def equal(x,y):
    if x is None or y is None:
        assert x is y,(x,y)
    elif isinstance(x,(float,int)):
        assert math.isclose(x,y,rel_tol=0,abs_tol=1e-7),(x,y)
    else:assert x==y,(x,y)


def independently_average(rows,metric):
    geometries=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for row in rows:
        geometries[row['geometry']][row['instance']][row['search_seed']].append(row[metric])
    if any(row[metric] is None for row in rows):return None
    return mean(mean(mean(mean(values) for values in searches.values()) for searches in cases.values()) for cases in geometries.values())


def verify(out):
    run=read(out/'run.json');root=Path(run['source_root']);tables=read(out/'tables.json')
    metrics=['net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','equivalent_loss_cost_U']
    counts=defaultdict(int)
    rawrows=[]
    for row in tables['per_record']:
        p=root/row['raw_path']
        if not row['record_present']:
            assert not p.exists()
            assert all(row[m] is None for m in metrics)
            counts['missing_rows']+=1;continue
        d=read(p)
        assert d['task']['case']==row['instance'] and d['task']['fold']==row['fold']
        assert d['status']==row['status']
        score=d.get('final')
        expected=score if row['valid_budget_result'] else None
        for metric in metrics:
            equal(row[metric],expected.get(metric) if expected else None);counts['raw_metric_cells']+=1
        if expected:
            equal(row['distance_cost_U'],expected['distance_km'])
            equal(row['delivered_value_U'],expected['net_benefit_U']+expected['distance_km']+expected['refrigeration_cost_U'])
        rawrows.append(row)
    for e in tables['anytime_per_record']:
        if e['endpoint_status']=='MISSING_RECORD':
            assert not (root/e['raw_path']).exists()
            assert all(e[m] is None for m in metrics)
            continue
        d=read(root/e['raw_path']);inc=d['anytime'][str(e['seconds'])]['incumbent']
        for metric in metrics:
            equal(e[metric],inc['score'][metric] if inc else None);counts['endpoint_metric_cells']+=1
    matchkeys=['panel','method','method_version','objective','model_id','profile','quality_threshold','value_multiplier','hardware','budget_s','timing_contract']
    panels={r['panel']:r for r in read(out/'panels.json')}
    for row in tables['geometry_equal_weight']:
        selected=[r for r in tables['per_record'] if all(r[k]==row[k] for k in matchkeys)]
        for metric in metrics:
            expect=independently_average(selected,metric)
            if len({r['geometry'] for r in selected})!=panels[row['panel']]['expected_geometries']:expect=None
            equal(row[metric],expect);counts['macro_metric_cells']+=1
    for p in tables['paired_by_instance']:
        selected=[r for r in tables['per_record'] if all(r[k]==p[k] for k in ['panel','fold','instance','objective','budget_s','profile','quality_threshold','value_multiplier'])]
        arm={method:[r for r in selected if r['method']==method] for method in [p['left'],p['right']]}
        seeds={r['search_seed'] for r in selected}
        for metric in metrics:
            differences=[]
            for seed in seeds:
                lhs=[r[metric] for r in arm[p['left']] if r['search_seed']==seed]
                rhs=[r[metric] for r in arm[p['right']] if r['search_seed']==seed]
                if not lhs or not rhs or any(v is None for v in lhs+rhs):differences.append(None)
                else:differences.append(mean(lhs)-mean(rhs))
            expect=mean(differences) if differences and all(v is not None for v in differences) else None
            equal(p['delta_'+metric],expect);counts['paired_metric_cells']+=1
    for row in tables['batch_summary']:
        selected=[r for r in tables['per_record'] if all(r[k]==row[k] for k in matchkeys)]
        equal(row['expected_cells'],len(selected))
        equal(row['failed_cells'],sum(r['failed'] for r in selected))
        equal(row['missing_cells'],sum(not r['record_present'] for r in selected))
        equal(row['infeasible_cells'],sum(r['hard_feasible'] is False for r in selected))
        counts['count_strata']+=1
    for name,rows in tables.items():
        with (out/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:exported=list(csv.DictReader(f))
        equal(len(exported),len(rows))
        for row,saved in zip(rows,exported):
            for k,v in row.items():
                expected=json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else '' if v is None else str(v)
                equal(saved[k],expected);counts['csv_roundtrip_cells']+=1
    for r in tables['reference_reconciliation']:
        if r.get('status')=='NOT_COMPLETE':continue
        equal(r['pipeline_value'],r['archived_value']);counts['archived_macro_reconciliations']+=1
    for row in tables['geometry_equal_weight']:
        if row['panel']=='ten_run04_epoch50':
            d=read(root/'CC_Compare/results/ten_methods_20261021/run04_cpu_resume/stage3_summary.json')
            selected=[r['selected_U'] for r in d['validation'] if r['method']==row['method']]
            equal(row['net_benefit_U'],mean(selected));counts['archived_stage3_method_means']+=1
    figures=read(out/'figure_index.json')
    if tables['pending_cells']:
        plan=read(root/'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/fixed_adapt_repeat03_execution_v1.json')
        assert len(tables['pending_cells'])==len(plan['cells'])==705
        assert read(out/'statistics_protocol.json')['primary_repeat03_delta_U'] is None
        for pending,cell in zip(tables['pending_cells'],plan['cells']):
            assert pending['expected_cell_id']==cell['id']
            assert pending['instance']==cell['case'] and pending['search_seed']==cell['search_seed']
            assert pending['net_benefit_U'] is None and pending['raw_path'] is None
            counts['pending_protocol_cells']+=1
    for fig in figures:
        assert len(fig['panels'])==1 or fig['figure']=='distance_controls_status'
        for name in fig['files']:assert (out/name).stat().st_size>1000
        counts['figure_families']+=1
    result=dict(status='PASS',counts=dict(counts),solver_calls=0,route_evaluator_calls=0,
                description='Reopened JSON -> normalized cells -> independent hierarchy/pairs -> CSV round-trip -> saved figures')
    (out/'independent_reconciliation.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    print(json.dumps(verify(p.parse_args().run),ensure_ascii=False))
