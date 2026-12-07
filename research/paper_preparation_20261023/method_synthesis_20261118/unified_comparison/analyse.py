"""Build the 12-method comparison from immutable cell endpoints and replay the delivered routes."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean,stdev
from itertools import combinations
import sys
from collections import Counter

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import supplement as ref

ARCH={'ALNS','REFERENCE','PREFILTER'}
EPS=1e-7


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def csv_write(name,rows):
    with (HERE/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def checkpoint_sources(mat):
    root=ref.EXT.parent
    ten=root/'CC_Compare/results/ten_methods_20261021'
    baseline=ten/'run10_six_methods_dev72'
    catalogue=read(baseline/'source_and_checkpoint_identity.json')
    records={}
    for method,binding in mat['methods'].items():
        if not binding['checkpoint']:continue
        if method in ('CaDA','RouteFinder'):
            prior=read(ten/'final_dev_delivery_20261024/METHODS_FINAL.json')['methods']
            source=next(r for r in prior if r['method']==method)['training']['checkpoint']
            path=(root/source).parent/'identity.json'
            identity=read(path)
        else:
            path=baseline/'source_and_checkpoint_identity.json'
            identity=catalogue[method]['identity']
        digest=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        if method not in ('CaDA','RouteFinder'):
            cfg=read(baseline/f'recovery_r1/remote/budget/{method}_1000/configuration.json')
            assert cfg['training_identity_sha256']==digest and cfg['checkpoint_sha256']==binding['checkpoint_sha256']
        records[method]=dict(checkpoint_sha256=binding['checkpoint_sha256'],cursor=binding['cursor'],
            training_identity_sha256=digest,training_record=str(path.relative_to(root)),role=binding['role'])
    return dict(note='Reservation training_identity_sha256 identifies the complete checkpoint bytes. The separate hashes below identify the archived training metadata.',methods=records)


def main():
    mat=read(HERE/'matrix.json')
    cols=mat['methods']
    sources=checkpoint_sources(mat)
    keys={(b['geometry'],b['block_seed'],m) for b in mat['blocks'] for m in b['order']}
    cells={}
    statuses=[]
    for batch in sorted(HERE.glob('comparison*/status.json')):
        data=read(batch)
        if not data['ended']:raise ValueError('Only closed batches can be analysed')
        statuses.append(data)
        for p in sorted(batch.parent.glob('*/result.json')):
            r=read(p)
            key=(r['geometry'],r['block_seed'],r['method'])
            if key not in keys or key in cells:raise ValueError('Unexpected or duplicate successful cell '+str(key))
            cells[key]=r
    if set(cells)!=keys:raise ValueError(f'{len(cells)}/{len(keys)} search endpoints')
    geo=mat['geometries'];seeds=mat['seeds'];anchor=mat['anchor_seed']
    models={};initials={}
    for g in geo:
        nodes=read(ref.C/f'xtw_n{g}_p100.json')['nodes']
        ins=dict(nodes=nodes,distance=[[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes])
        model=ref.PublicationModel(ins,ref.load_config(),'main_Product1',.8)
        models[g]=model
        witness=ref.nearest_neighbour_witness(model,True)
        initials[g]=ref.independent_audit(model,witness,True)
    rows=[]
    for g in geo:
        model=models[g]
        for s in seeds:
            for m in cols:
                archived=(g,s,m) not in cells
                if archived:
                    if m not in ARCH or s==anchor:raise ValueError('Unexpected historical cell')
                    p=ref.C/f'recovered/outputs/cells/RS_C_XTW-n{g}_{s}_{m}/terminal.json.gz'
                    with gzip.open(p,'rt') as f:t=json.load(f)
                    e=t['anytime']['60']['incumbent']
                    assert e['score']['independently_audited'] and not t['failure']
                    ref.same(t['final']['net_benefit_U'],e['score']['net_benefit_U'])
                    r=dict(routes=t['routes'],final=t['final'],common_initial_U=t['initial']['net_benefit_U'],accepted_s=e['elapsed_s'],
                        native_best=None,native_routes=None,native_reasons=None,iterations=t['iterations'],
                        accounting=t['timing'],setup_s=None,online_and_post_cpu_s=None)
                else:r=cells[g,s,m]
                routes=r['routes']
                assert all(routes) and sorted(i for route in routes for i in route)==list(range(1,101))
                assert r['accounting']['budget_s']==60 and 0<=r['accepted_s']<=60 and r['final']['independently_audited']
                rr=model.solution(routes)
                audited=ref.independent_audit(model,rr,True)
                ref.same(audited,r['final']['net_benefit_U'])
                ref.same(initials[g],r['common_initial_U'])
                delivered=audited>initials[g]+EPS
                native=r.get('native_best')
                native_feasible=None
                violations=None
                raw_profit=None
                if m in ('OR-Tools','PyVRP'):
                    nr=r['native_routes']
                    reasons=r['native_reasons']
                    tests=[model.route(route) for route in nr]
                    native_feasible=bool(nr) and sorted(i for route in nr for i in route)==list(range(1,101)) and all(v.feasible for v in tests)
                    assert native_feasible==(not reasons)
                    violations='|'.join(reasons)
                    if native_feasible:raw_profit=ref.independent_audit(model,tests,True)
                    if native is not None:ref.same(raw_profit,native)
                if native is not None:
                    ref.same(max(native,initials[g]),audited)
                t=r['final']
                rows.append(dict(geometry=g,block_seed=s,search_seed=10*s,method=m,role=cols[m]['role'],
                    batch='archived_C' if archived else 'unified',net_U=audited,initial_U=initials[g],
                    improved_initial=int(delivered),quality_loss_U=t['quality_loss_value_U'],distance_km=t['distance_km'],
                    refrigeration_U=t['refrigeration_cost_U'],vehicles=t['used_vehicles'],accepted_s=r['accepted_s'],
                    measured_s=r['accounting']['total_measured_s'],setup_s=r['setup_s'],online_and_replay_cpu_s=r['online_and_post_cpu_s'],
                    timely_native_best_U=native,native_solver_feasible=native_feasible,raw_native_solver_U=raw_profit,
                    raw_native_violations=violations,iterations=r['iterations']))
    values={(r['geometry'],r['block_seed'],r['method']):r['net_U'] for r in rows}
    with (ref.C/'paired_blocks.csv').open(encoding='utf-8-sig') as f:
        reference={int(r['geometry'].split('-n')[1]):r for r in csv.DictReader(f) if int(r['seed'])==anchor}
    repeats=[]
    for g in geo:
        for m,other in [('PREFILTER','ALNS'),('REFERENCE','ALNS'),('PREFILTER','REFERENCE')]:
            earlier=float(reference[g][m])-float(reference[g][other])
            fresh=values[g,anchor,m]-values[g,anchor,other]
            repeats.append(dict(geometry=g,block_seed=anchor,method=m,reference=other,earlier_delta_U=earlier,
                                fresh_delta_U=fresh,change_in_delta_U=fresh-earlier))
    csv_write('同种子跨批复核.csv',repeats)
    summaries=[];by_geo=[];by_seed=[]
    for panel,ss in [('contemporaneous',[anchor]),('three_seed',seeds)]:
        for m in cols:
            subset=[r for r in rows if r['method']==m and r['block_seed'] in ss]
            ds={}
            for g in geo:
                geom={k:mean(values[g,s,m]-values[g,s,k] for s in ss) for k in ('ALNS','PREFILTER')}
                ds[g]=geom
                by_geo.append(dict(panel=panel,geometry=g,method=m,net_U=mean(values[g,s,m] for s in ss),
                                   delta_ALNS_U=geom['ALNS'],delta_P_U=geom['PREFILTER']))
            for s in ss:
                by_seed.append(dict(panel=panel,block_seed=s,method=m,net_U=mean(values[g,s,m] for g in geo),
                    delta_ALNS_U=mean(values[g,s,m]-values[g,s,'ALNS'] for g in geo),
                    delta_P_U=mean(values[g,s,m]-values[g,s,'PREFILTER'] for g in geo)))
            native=[r['timely_native_best_U'] for r in subset if r['timely_native_best_U'] is not None]
            ngood=[r for r in subset if r['native_solver_feasible'] is True]
            summaries.append(dict(panel=panel,method=m,n=len(subset),net_U=mean(r['net_U'] for r in subset),
                delta_ALNS_U=mean(v['ALNS'] for v in ds.values()),win_ALNS=sum(v['ALNS']>EPS for v in ds.values()),
                delta_P_U=mean(v['PREFILTER'] for v in ds.values()),win_P=sum(v['PREFILTER']>EPS for v in ds.values()),
                tie_P=sum(abs(v['PREFILTER'])<=EPS for v in ds.values()),
                initial_fallback=sum(not r['improved_initial'] for r in subset),native_scored_n=len(native),
                mean_native_scored_U=mean(native) if native else None,
                native_solver_feasible_n=len(ngood) if m in ('OR-Tools','PyVRP') else None,
                native_solver_reasons=dict(Counter(r['raw_native_violations'] for r in subset if r['raw_native_violations'])),
                mean_vehicles=mean(r['vehicles'] for r in subset),mean_distance_km=mean(r['distance_km'] for r in subset),
                mean_refrigeration_U=mean(r['refrigeration_U'] for r in subset),mean_quality_loss_U=mean(r['quality_loss_U'] for r in subset)))
    csv_write('逐单元统一比较.csv',rows)
    csv_write('逐几何配对.csv',by_geo)
    csv_write('逐种子配对.csv',by_seed)
    pairs=[]
    for panel,ss in [('contemporaneous',[anchor]),('three_seed',seeds)]:
        for a,b in combinations(cols,2):
            diff=[mean(values[g,s,a]-values[g,s,b] for s in ss) for g in geo]
            avg=mean(diff)
            half=2.2621571628540993*stdev(diff)/math.sqrt(len(diff))
            pairs.append(dict(panel=panel,method_a=a,method_b=b,delta_a_minus_b_U=avg,
                geometry_wins=sum(x>EPS for x in diff),geometry_ties=sum(abs(x)<=EPS for x in diff),
                geometry_losses=sum(x < -EPS for x in diff),worst_delta_U=min(diff),best_delta_U=max(diff),
                descriptive_t95_low_U=avg-half,descriptive_t95_high_U=avg+half))
    csv_write('全部方法两两比较.csv',pairs)
    summaries.sort(key=lambda r:(r['panel'],-r['net_U']))
    csv_write('方法汇总.csv',summaries)
    fresh=[r for r in rows if r['batch']=='unified']
    summary=dict(fresh_count=len(fresh),archived_count=len(rows)-len(fresh),audited_solutions=len(rows),
        independent_routes=sum(r['vehicles'] for r in rows),methods=len(cols),budget_s_per_unit=60,
        sum_fresh_timed_wall_s=sum(r['measured_s'] for r in fresh),sum_fresh_online_and_replay_cpu_s=sum(r['online_and_replay_cpu_s'] for r in fresh),
        sum_recorded_setup_s=sum(r['setup_s'] for r in fresh),runs=statuses,summaries=summaries,
        anchor_repeat={m+'-'+b:{k:mean(r[k] for r in repeats if r['method']==m and r['reference']==b)
            for k in ['earlier_delta_U','fresh_delta_U','change_in_delta_U']}
            for m,b in [('PREFILTER','ALNS'),('REFERENCE','ALNS'),('PREFILTER','REFERENCE')]})
    (HERE/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    (HERE/'权重与训练来源.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')
    print(len(rows),'audited',len(fresh),'new')
    for r in summaries:print(r['panel'],r['method'],round(r['net_U'],2),round(r['delta_ALNS_U'],2),r['initial_fallback'])


if __name__=='__main__':main()
