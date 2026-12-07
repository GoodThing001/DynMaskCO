"""Geometry-level paired analysis and independent receipt reconstruction."""
from collections import Counter,defaultdict
import csv,datetime as dt,gzip,json,math
from pathlib import Path
from statistics import fmean
import sys,time

HERE=Path(__file__).resolve().parent
ARMS=('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS')
METRICS=('net_benefit_U','quality_loss_U','distance_fee_U','refrigeration_U','vehicles','depot_km','internal_km')
def read(p):
    if p.suffix=='.gz':
        with gzip.open(p,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(p.read_text(encoding='utf-8'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def csv_write(p,rows):
    if not rows:return
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def endpoint(t):
    a,b=t['final'],t['distance_decomposition']
    return dict(net_benefit_U=a['net_benefit_U'],quality_loss_U=a['quality_loss_value_U'],distance_fee_U=a['distance_km'],refrigeration_U=a['refrigeration_cost_U'],vehicles=a['used_vehicles'],depot_km=b['roundtrip_depot_km'],internal_km=b['customer_internal_km'])
def gates(p):
    c,a=p['OFS_C'],p['ALNS']
    return dict(L_C_mean_ge25=c['mean']['net_benefit_U']>=25,L_C_geometries_ge7=c['positive_geometries']>=7,
        L_C_worst_geometry_ge_minus25=c['worst_geometry_U']>=-25,
        L_PAIR_mean_positive=p['TAIL_PAIR']['mean']['net_benefit_U']>1e-7,
        L_TRIPLE_mean_ge_minus5=p['TAIL_TRIPLE']['mean']['net_benefit_U']>=-5,
        L_ALNS_mean_ge25=a['mean']['net_benefit_U']>=25,L_ALNS_geometries_ge7=a['positive_geometries']>=7)
def close_cost(status,decision):
    a=read(HERE/'activity_start.json');measured=time.perf_counter()-a['started_monotonic_s'];charged=measured+a['preclock_upper_bound_s']
    return dict(status=status,decision=decision,closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),metered_activity_s=measured,preclock_actual_s='UNKNOWN',preclock_upper_bound_s=a['preclock_upper_bound_s'],cumulative_actual_s='UNKNOWN',cumulative_debit_s=charged,total_guard_s=a['budget_s'],remaining_s=a['budget_s']-charged,overlap_rule='remote wall included in local continuous activity, not added again',old_experiment_credit_used_s=0)
def main():
    plan=read(HERE/'plan.json');out=HERE/'recovered/outputs';rec=read(HERE/'RECOVERY.json')
    prod=read(out/'completion.json') if (out/'completion.json').exists() else None
    fail=read(out/'failure.json') if (out/'failure.json').exists() else None
    state=prod or fail or read(out/'progress.json')
    sys.path.insert(0,str(HERE/'report_runtime'))
    import canonical_split_runtime as runtime
    for a,k in [('LIMITS','limits'),('STAGES','stage_limits'),('CELL','cell_limits'),('POST','post_limits'),('STATE_LIMIT','state_limits')]:getattr(runtime,a).update(plan[k])
    from canonical_split_report import reconstruct
    accounting=reconstruct(out,state.get('quota'),plan);save(HERE/'accounting_reconstruction.json',accounting)
    slots=[];terminals={};mechanisms=defaultdict(Counter);audit=Counter()
    for cell in plan['cells']:
        cid,arm=cell['id'],cell['arm'];folder=out/'cells'/cid
        row=dict(id=cid,case=cell['case'],geometry=cell['geometry'],search_seed=cell['search_seed'],arm=arm,status='NOT_STARTED')
        receipt=read(folder/'receipt.json') if (folder/'receipt.json').exists() else None
        if receipt:row.update(status='NOT_COMPLETE',**receipt['cost'])
        if (folder/'terminal.json.gz').exists():
            t=read(folder/'terminal.json.gz');ctrl=read(folder/'controller.json') if (folder/'controller.json').exists() else {}
            post=read(out/'audit'/(cid+'_receipt.json')) if (out/'audit'/(cid+'_receipt.json')).exists() else {}
            valid=(receipt and receipt['status']=='COMPLETE' and ctrl.get('status')=='COMPLETE' and post.get('status')=='COMPLETE' and not t['failure'] and t['selected_incumbent_in_budget'] and t['final']['independently_audited'] and t['timing']['budget_s']==60 and t['anytime']['60']['incumbent']['score']==t['final'])
            row.update(status='AUDITED_COMPLETE' if valid else 'NOT_COMPLETE',**endpoint(t),online_finished_s=t['timing']['search_finished_s'],outer_s=ctrl.get('elapsed_s'),rebuilds=t['iterations'],post_states=post.get('states'),post_independent=post.get('cost',{}).get('independent'))
            if valid:terminals[cell['case'],cell['search_seed'],arm]=t
            if post.get('status')=='COMPLETE':audit.update(states=post['states'],routes=post['cost']['independent'],seconds=post['elapsed_s'])
            if valid and arm.startswith('TAIL_'):
                tail=t['tail'];base=[e for e in t['history'] if e['elapsed_s']<=55][-1]
                m=mechanisms[cell['geometry'],arm];m.update(tail['counts']);m.update(tail['native'])
                m.update(tail_accepted=len(tail['history']),tail_wall_s=tail['actual_wall_s'],tail_gain_U=tail['gain_U'],final_new_routes=len(set(map(tuple,t['routes']))-set(map(tuple,base['routes']))))
        slots.append(row)
    csv_write(HERE/'matrix_status.csv',slots)
    expected={('load','f0_r0')}|{('load','data_admission_'+c) for c in plan['derived_instances']}|{(kind,c['id']) for c in plan['cells'] for kind in ('search','post')}
    actual={(r['kind'],r['id']) for r in accounting['records']}
    complete=(len(terminals)==250 and prod is not None and fail is None and prod['status']=='COMPLETE' and rec['worker_exit']==0 and rec['status']=='PASS' and accounting['status']=='PASS' and actual==expected and not (HERE/'dispatch_failure.json').exists())
    paired=[];geo=[];pairs={};checks={};decision='NOT_COMPLETE'
    if complete:
        for case,entry in plan['derived_instances'].items():
            for arm in ARMS:
                if arm=='TAIL_LABELLED':continue
                rows=[]
                for seed in range(9000,9005):
                    l,r=endpoint(terminals[case,seed,'TAIL_LABELLED']),endpoint(terminals[case,seed,arm]);d={k:l[k]-r[k] for k in METRICS}
                    if abs(math.fsum(d[k] for k in METRICS[:4]))>1e-7:raise ValueError('economic decomposition does not close')
                    rows.append(d);paired.append(dict(case=case,geometry=entry['source_name'],seed=seed,comparator=arm,**d))
                geo.append(dict(case=case,geometry=entry['source_name'],comparator=arm,positive_seeds=sum(d['net_benefit_U']>1e-7 for d in rows),worst_seed_U=min(d['net_benefit_U'] for d in rows),**{k:fmean(d[k] for d in rows) for k in METRICS}))
        for arm in ARMS:
            if arm=='TAIL_LABELLED':continue
            rows=[r for r in geo if r['comparator']==arm]
            pairs[arm]=dict(mean={k:fmean(r[k] for r in rows) for k in METRICS},positive_geometries=sum(r['net_benefit_U']>1e-7 for r in rows),worst_geometry_U=min(r['net_benefit_U'] for r in rows),worst_geometry=min(rows,key=lambda r:r['net_benefit_U'])['geometry'])
        checks=gates(pairs);decision='MULTIGEOMETRY_TRANSFER_SUPPORTED' if all(checks.values()) else 'STOP_FIXED_RECIPE_TRANSFER'
        csv_write(HERE/'paired_by_seed.csv',paired);csv_write(HERE/'paired_by_geometry.csv',geo)
    mechanism_rows=[dict(geometry=g,arm=a,**dict(v)) for (g,a),v in mechanisms.items()]
    if mechanism_rows:
        keys=set().union(*(r.keys() for r in mechanism_rows));mechanism_rows=[{k:r.get(k,0) for k in sorted(keys)} for r in mechanism_rows]
        csv_write(HERE/'mechanism_by_geometry.csv',mechanism_rows)
    cost=close_cost('COMPLETE' if complete else 'NOT_COMPLETE',decision)
    if cost['remaining_s']<0:complete=False;decision='NOT_COMPLETE';checks['total_guard']=False
    summary=dict(status='COMPLETE' if complete else 'NOT_COMPLETE',decision=decision,valid_cells=len(terminals),matrix_size=250,independent_geometries=10,seeds=5,paired=pairs if complete else {},checks=checks,audits=dict(audit),counts=state.get('quota'),accounting_status=accounting['status'],recovery=rec,first_failure=fail,hardware=read(HERE/'server_selection.json'),**{k:v for k,v in cost.items() if k not in ('status','decision')})
    save(HERE/'summary.json',summary)
    lines=['# TAIL_LABELLED 多新几何派生迁移','',f"**{summary['status']} / {decision}**",'',f"10个预先选定的XTW空间投影，每几何5个搜索种子；审计有效{len(terminals)}/250。旧批分数不合入。本批不是原XTW标准问题或物理实测。",'','|LABELLED相对|净效益 U|品质损失 U|距离费 U|制冷费 U|改善几何|最差几何 U|','|---|---:|---:|---:|---:|---:|---:|']
    for arm,p in pairs.items():
        m=p['mean'];lines.append(f"|{arm}|{m['net_benefit_U']:+.3f}|{m['quality_loss_U']:+.3f}|{m['distance_fee_U']:+.3f}|{m['refrigeration_U']:+.3f}|{p['positive_geometries']}/10|{p['worst_geometry_U']:+.3f}|")
    if not complete:lines+=['','矩阵或交付不完整，不作整体方法收益判定。']
    lines+=['','## 判定', '',json.dumps(checks,ensure_ascii=False),'','## 审计与成本','',f"逐记录重建 {accounting['status']}；回收 {rec['status']}；工作器退出{rec['worker_exit']}。后审计{audit['states']}个状态、{audit['routes']}条路线。",f"累计扣账{cost['cumulative_debit_s']:.6f}秒，总保护25,200秒；其中初读600秒为保守上界，完整实耗UNKNOWN。",'','[逐几何配对](paired_by_geometry.csv) · [逐种子配对](paired_by_seed.csv) · [250项状态](matrix_status.csv) · [机制](mechanism_by_geometry.csv) · [费用重建](accounting_reconstruction.json) · [回收](RECOVERY.json)','', '正式测试、训练、监控、提交和推送均未开启。所有旧STOP及METHOD_FINAL保留。']
    (HERE/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    save(HERE/'activity_close.json',close_cost(summary['status'],decision))
    print(json.dumps(dict(status=summary['status'],decision=decision,valid_cells=len(terminals),paired=pairs,accounting=accounting['status'])))
if __name__=='__main__':main()
