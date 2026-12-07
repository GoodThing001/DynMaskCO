"""Collect frozen benchmark tables for presentation use; no solver is invoked."""
import csv
import json
import re
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
EXP = ROOT / 'research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments'
V2 = EXP / 'P5_standard_vrp_v2'
METHODS = ['ORDER_SPLIT', 'ORDER_SPLIT_D', 'MASK', 'SLOT', 'DIST', 'DIST_SLOT']
SOURCES = {}

def read_csv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def write(name, rows, sources):
    if rows:
        with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
    SOURCES[name] = [str(p.resolve()) for p in sources]

def avg(xs):
    return st.mean(xs) if xs else None

cv = read_csv(V2 / 'tables/V2-1_cvrp_per_instance.csv')
vr = read_csv(V2 / 'tables/V2-4_vrptw_per_instance.csv')
ext = read_csv(V2 / 'tables/V2-ext_pyvrp_vrptw.csv')
old = json.loads((EXP / 'P5_standard_vrp/analysis_p5a.json').read_text(encoding='utf-8'))

rows = []
for label, lo, hi in [('100–199',100,199), ('200–499',200,499), ('500–1000',500,1000), ('全100实例',100,1000)]:
    sub = [r for r in cv if lo <= int(r['n']) <= hi]
    for m in METHODS:
        rows.append(dict(规模=label, 方法=m, 实例数=len({r['instance'] for r in sub}), 配对端点数=len(sub), 平均Gap百分比=avg([float(r[m+'_gap%']) for r in sub]), 来源批次='P5-V2', 目标='CVRP逐边整数距离最小化'))
    names = {r['instance'] for r in sub}
    for m in ['ALNS','VNS','PyVRP']:
        vals = [v for k,v in old['per'].items() if k.rsplit('|',1)[1] == m and k.rsplit('|',1)[0] in names]
        rows.append(dict(规模=label, 方法=m, 实例数=len(vals), 配对端点数=sum(v['seeds'] for v in vals), 平均Gap百分比=avg([v['gap_mean'] for v in vals]), 来源批次='P5-V1外部冻结结果，V2明确允许复用', 目标='CVRP逐边整数距离最小化'))
write('cvrp_gap_by_size.csv', rows, [V2/'tables/V2-1_cvrp_per_instance.csv',EXP/'P5_standard_vrp/analysis_p5a.json',V2/'audit/EXTERNAL_BASELINE_MATRIX.md'])

def cat(name):
    return re.match(r'(RC[12]|C[12]|R[12])', name).group(0)

ext_lookup = {(r['instance'],r['seed']):r for r in ext}
vr_rows=[]
for r in vr:
    for m in METHODS + ['PyVRP']:
        e = ext_lookup[(r['instance'],r['seed'])] if m=='PyVRP' else r
        k=float(e['pyvrp_K'] if m=='PyVRP' else e[m+'_K'])
        d=float(e['pyvrp_D'] if m=='PyVRP' else e[m+'_D'])
        vr_rows.append(dict(instance=r['instance'],seed=r['seed'],category=cat(r['instance']),method=m,K=k,D=d,reference_K=int(r['bks_K']),reference_D=float(r['bks_D']),reference_feasible_double=r['ref_feasible_double']=='True'))
write('vrptw_endpoints_tidy.csv',vr_rows,[V2/'tables/V2-4_vrptw_per_instance.csv',V2/'tables/V2-ext_pyvrp_vrptw.csv'])
rows=[]
for panel,strict in [('全56实例',False),('双精度可行参考48实例',True)]:
    for c in ['C1','C2','R1','R2','RC1','RC2','全部']:
        for m in METHODS+['PyVRP']:
            ss=[r for r in vr_rows if r['method']==m and (c=='全部' or r['category']==c) and (not strict or r['reference_feasible_double'])]
            same=[r for r in ss if r['K']==r['reference_K']]
            rows.append(dict(面板=panel,类别=c,方法=m,实例数=len({r['instance'] for r in ss}),端点数=len(ss),平均K=avg([r['K'] for r in ss]),平均D=avg([r['D'] for r in ss]),参考平均K=avg([r['reference_K'] for r in ss]),参考平均D=avg([r['reference_D'] for r in ss]),K少于参考=sum(r['K']<r['reference_K'] for r in ss),K等于参考=len(same),K多于参考=sum(r['K']>r['reference_K'] for r in ss),同K平均距离差=avg([r['D']-r['reference_D'] for r in same]),参考身份='CVRPLIB距离优先路线；不是SINTEF车辆数优先最优'))
write('vrptw_six_categories.csv',rows,[V2/'tables/V2-4_vrptw_per_instance.csv',V2/'tables/V2-ext_pyvrp_vrptw.csv',V2/'audit/参考口径核验_V2.md'])

pairs=[('神经增量','ORDER_SPLIT','ORDER_SPLIT_D'),('神经增量','MASK','DIST'),('神经增量','SLOT','DIST_SLOT'),('Split','ORDER_SPLIT','MASK'),('Split距离','ORDER_SPLIT_D','DIST'),('保护插位','SLOT','MASK'),('保护插位距离','DIST_SLOT','DIST')]
rows=[]
for kind,a,b in pairs:
    vals=[]
    for r in vr:
        ak,bk=float(r[a+'_K']),float(r[b+'_K']);ad,bd=float(r[a+'_D']),float(r[b+'_D'])
        # A common 1e-6 distance tolerance prevents roundoff from becoming a tie break.
        outcome=-1 if ak<bk or ak==bk and ad<bd-1e-6 else 1 if ak>bk or ak==bk and ad>bd+1e-6 else 0
        vals.append((ak-bk,100*(ad-bd)/bd,ad-bd,outcome))
    same=[v for v in vals if v[0]==0]
    rows.append(dict(对比类型=kind,方法A=a,方法B=b,端点数=len(vals),A字典序胜=sum(v[3]<0 for v in vals),平=sum(v[3]==0 for v in vals),A字典序负=sum(v[3]>0 for v in vals),平均DeltaK=avg([v[0] for v in vals]),A车辆更少=sum(v[0]<0 for v in vals),车辆相等=len(same),A车辆更多=sum(v[0]>0 for v in vals),同K平均DeltaD百分比=avg([v[1] for v in same]),同K平均DeltaD=avg([v[2] for v in same]),距离平局容差=1e-6))
write('vrptw_neural_mechanism_separate_metrics.csv', rows,[V2/'tables/V2-4_vrptw_per_instance.csv'])

rows=[]
for r in read_csv(V2/'tables/V2-7_neural_contribution.csv'):
    if r['objective']=='cvrp':
        rows.append(dict(方法A=r['neural'],方法B=r['distance_only'],端点数=int(r['n']),A胜=int(r['neural_better']),A负=int(r['distance_better']),平均距离变化百分比=float(r['mean_delta']),中位距离变化百分比=float(r['median_delta'])))
write('cvrp_neural_effect.csv',rows,[V2/'tables/V2-7_neural_contribution.csv'])
for oldname,newname in [('V2-6_norm_effect.csv','std_norm.csv'),('V2-8_mechanism_ablation.csv','mechanism_source_table.csv')]:
    write(newname,read_csv(V2/'tables'/oldname),[V2/'tables'/oldname])
for name in ['表11_Solomon冷链18法.csv','表11b_Solomon配对增量.csv','表11c_Solomon轨迹汇总.csv','表6b_相对MASK与SLOT配对增量表.csv','表5_三前瞻来源表.csv','表2_对比方法及发表信息.csv']:
    write(name,read_csv(EXP/'tables'/name),[EXP/'tables'/name])

(OUT/'source_map.json').write_text(json.dumps(SOURCES,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'files':list(SOURCES),'cvrp_overall':[r for r in read_csv(OUT/'cvrp_gap_by_size.csv') if r['规模']=='全100实例'],'vrptw_pairs':read_csv(OUT/'vrptw_neural_mechanism_separate_metrics.csv')},ensure_ascii=False,indent=2))
