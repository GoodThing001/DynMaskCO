"""Reopen case-study exports and trace every archived time and metric to its source."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))


def resolve(document,pointer):
    obj=document
    for key in pointer.strip('/').split('/'):
        obj=obj[int(key)] if isinstance(obj,list) else obj[key]
    return obj


def eq(x,y):assert math.isclose(float(x),float(y),rel_tol=0,abs_tol=1e-6),(x,y)


def verify(out):
    root=next(p for p in out.resolve().parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').exists())
    cases=read(out/'cases.json');counts=Counter()
    fields=['net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles']
    details=read(root/cases[0]['detail_source'])
    for case in cases:
        folder=out/case['case'];data=read(folder/'case_data.json');assert case==data
        raw={m:read(root/p) for m,p in case['raw_paths'].items()}
        with (folder/'metrics.csv').open(encoding='utf-8-sig',newline='') as f:metrics=list(csv.DictReader(f))
        for row in metrics:
            method='maskco_base' if row['method']=='MASKCO-base' else 'alns'
            for key in fields:eq(row[key],raw[method]['final'][key]);counts['final_metric_cells']+=1
        with (folder/'customer_schedule.csv').open(encoding='utf-8-sig',newline='') as f:stops=list(csv.DictReader(f))
        assert len(stops)==200
        for row in stops:
            original=resolve(details,row['detail_pointer'])
            route=resolve(details,row['detail_pointer'].rsplit('/stops/',1)[0])
            assert int(row['customer'])==original['customer']
            for key,rawkey in [('arrival_min','arrival'),('start_min','start'),('completion_min','completion'),('waiting_min','wait'),('quality','quality')]:
                eq(row[key],original[rawkey]);counts['archived_stop_cells']+=1
            eq(row['departure_min'],route['departure']);eq(row['transport_age_min'],original['completion']-route['departure'])
            counts['dispatch_and_age_cells']+=2
        with (folder/'coordinates.csv').open(encoding='utf-8-sig',newline='') as f:coordinates=list(csv.DictReader(f))
        source=[list(map(float,s.split())) for s in (root/case['original_coordinates']).read_text().splitlines() if s.strip()]
        assert len(coordinates)==len(source)==101
        for row,node in zip(coordinates,source):
            eq(row['customer'],node[0]);eq(row['x'],node[1]);eq(row['y'],node[2]);counts['original_coordinate_pairs']+=1
        with (folder/'routes.csv').open(encoding='utf-8-sig',newline='') as f:routes=list(csv.DictReader(f))
        for row in routes:
            original=resolve(details,row['detail_pointer'])
            assert json.loads(row['sequence'])==[0]+original['route']+[0]
            eq(row['departure_min'],original['departure']);eq(row['return_min'],original['returned'])
            counts['archived_directed_routes']+=1
        components=case['components'];assert sorted(i for c in components for i in c['customers'])==list(range(1,101))
        for c in components:
            for method,prefix in [('MASKCO-base','MASKCO'),('ALNS','ALNS')]:
                ids=c[prefix+'_routes'];group=[r for r in routes if r['route_id'] in ids]
                assert sorted(i for r in group for i in json.loads(r['sequence'])[1:-1])==c['customers']
                eq(c[method+'_net_benefit_U'],sum(float(r['net_benefit_U']) for r in group))
            eq(c['delta_net_benefit_U'],c['quality_contribution_U']+c['distance_contribution_U']+c['cold_contribution_U'])
            counts['closed_components']+=1
        eq(sum(c['delta_net_benefit_U'] for c in components),case['delta_MASKCO_minus_ALNS']['net_benefit_U'])
        with (folder/'customer_pairs.csv').open(encoding='utf-8-sig',newline='') as f:pairs=list(csv.DictReader(f))
        eq(sum(float(r['quality_value_gain_U']) for r in pairs),-case['delta_MASKCO_minus_ALNS']['quality_loss_value_U'])
        for pair in pairs:
            for prefix,label in [('MASKCO','MASKCO-base'),('ALNS','ALNS')]:
                original=next(r for r in stops if r['method']==label and r['customer']==pair['customer'])
                for key in ['departure_min','arrival_min','start_min','completion_min','waiting_min','transport_age_min','quality']:
                    eq(pair[prefix+'_'+key],original[key]);counts['customer_pair_cells']+=1
    selected=read(out/'selection.json')
    assert len(selected['selected'])==3 and selected['candidates']==47
    assert any(s['delta_U']>0 for s in selected['selected']) and any(s['delta_U']<0 for s in selected['selected'])
    index=read(out/'figure_index.json');assert len(index)==15
    for r in index:
        for filename in r['files']:assert (out/filename).stat().st_size>1000
        counts['figure_families']+=1
    result=dict(status='PASS_SOURCE_TO_CASE_RECONCILIATION',cases=[c['case'] for c in cases],counts=dict(counts),
         solver_calls=0,schedule_reconstruction_calls=0,route_evaluator_calls=0)
    (out/'independent_reconciliation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    print(json.dumps(verify(p.parse_args().run),ensure_ascii=False))
