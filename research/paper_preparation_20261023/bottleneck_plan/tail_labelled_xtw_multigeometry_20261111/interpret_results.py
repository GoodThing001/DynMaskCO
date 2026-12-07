"""Summarize the completed paired records without reevaluating routes."""
import csv,json,gzip,statistics
from collections import defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_text(encoding='utf-8'))
def rows(name):
    with (HERE/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def signed(x):return f'{float(x):+.3f}'
s=read('summary.json');assert s['status']=='COMPLETE' and s['accounting_status']=='PASS' and s['recovery']['status']=='PASS'
p=rows('paired_by_geometry.csv');g={r['geometry']:{} for r in p}
for r in p:g[r['geometry']][r['comparator']]=r
m=rows('mechanism_by_geometry.csv');totals=defaultdict(lambda:defaultdict(float))
for r in m:
    for k,v in r.items():
        if k not in ('geometry','arm'):totals[r['arm']][k]+=float(v)
values=[float(x['OFS_C']['net_benefit_U']) for x in g.values()]
pair_values=[float(x['TAIL_PAIR']['net_benefit_U']) for x in g.values()]
sens=dict(median_L_C_U=statistics.median(values),mean_without_n110_n125_L_C_U=statistics.fmean(float(v['OFS_C']['net_benefit_U']) for k,v in g.items() if k not in ('XTW-n110','XTW-n125')),
    share_n110_n125_of_L_C_sum=sum(float(g[k]['OFS_C']['net_benefit_U']) for k in ('XTW-n110','XTW-n125'))/sum(values),
    mean_without_n110_L_PAIR_U=statistics.fmean(float(v['TAIL_PAIR']['net_benefit_U']) for k,v in g.items() if k!='XTW-n110'),
    median_L_PAIR_U=statistics.median(pair_values))
states=s['audits'];quota=s['counts'];print(json.dumps(dict(audits=states,checks=s['checks'],totals=totals,sensitivity=sens,counts=quota),ensure_ascii=False))
lines=['# 多新几何迁移：结果与机制解释','',
'**250/250审计有效，费用重建与回收通过；COMPLETE / STOP_FIXED_RECIPE_TRANSFER。** LABELLED相对C60、PAIR和TRIPLE的几何等权净效益均为正，但未达到相对ALNS的均值与改善几何数门槛。原R/RC开发候选和XTW-n101单例停止记录保留各自身份。','',
'## 同批配对结果','',
'每几何先平均9000—9004五个搜索种子的配对差，再对10个几何等权。所有差额都是LABELLED减同批对照，单位U；负的费用差表示节省。','',
'|对照|净效益|品质损失|距离费|制冷费|车辆数|往返仓km|客户间km|改善几何|最差几何均值|',
'|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for arm in ('OFS_C','TAIL_PAIR','TAIL_TRIPLE','ALNS'):
    a=s['paired'][arm];v=a['mean'];lines.append('|'+arm+'|'+'|'.join(signed(v[k]) for k in ('net_benefit_U','quality_loss_U','distance_fee_U','refrigeration_U','vehicles','depot_km','internal_km'))+f"|{a['positive_geometries']}/10|{signed(a['worst_geometry_U'])}|")
lines+=['','## 十个几何的端点与费用构成','',
'费用列均相对C60；表中的三个其他对照差额各自在本批同种子内配对，不能从中推导相同中间状态的速度比。','',
'|几何|L−C60|L−PAIR|L−TRIPLE|L−ALNS|品质损失Δ|距离费Δ|制冷费Δ|车辆数Δ|',
'|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for name,d in g.items():
    c=d['OFS_C'];lines.append('|'+name+'|'+'|'.join(signed(d[a]['net_benefit_U']) for a in ('OFS_C','TAIL_PAIR','TAIL_TRIPLE','ALNS'))+'|'+'|'.join(signed(c[k]) for k in ('quality_loss_U','distance_fee_U','refrigeration_U','vehicles'))+'|')
lines+=['',
'相对C60，平均品质损失增加119.615 U，距离与制冷合计节省598.157 U，净增478.541 U；平均少0.66辆。这与原R/RC开发批“增加运输费用换品质”的主要方向不同，本批主要通过减少运输开销获益。',
'',
f"收益存在明显异质性：XTW-n110和XTW-n125贡献了L−C60差额总和的{sens['share_n110_n125_of_L_C_sum']:.1%}；10几何差额中位数为{sens['median_L_C_U']:.3f} U。描述性地去除这两个几何，其余8几何仍平均提高{sens['mean_without_n110_n125_L_C_U']:.3f} U。此敏感性描述不改变预先锁定的全10几何判定。",
'',
'XTW-n125的L−C60达到3425.555 U：品质损失增加1090.093 U，被距离与制冷合计4515.648 U的节省覆盖；平均少3.8辆。然而它对ALNS仍低636.264 U。相对ALNS，LABELLED虽少亏品质442.032 U，却多付距离937.488 U及制冷140.808 U，仍多1.2辆。基础搜索的运输缺口得到明显修复，但尚未追上强基线。',
'',
f"相对PAIR的平均优势56.266 U主要由XTW-n110推动，该例提高493.677 U；其余9几何描述性均值为{sens['mean_without_n110_L_PAIR_U']:.3f} U，中位数为{sens['median_L_PAIR_U']:.3f} U。XTW-n115和n139仍分别低5.914与9.114 U。不能把宏平均优势表述为所有几何都需要三路线联合重组。",
'',
'相对TRIPLE，LABELLED在8/10几何的均值为正，另2个相同，平均提高3.254 U；这支持本批下有限的端点增量。个别种子的差额为负，因此不能写成每次运行单调优于无支配版本。','',
'## 最终结构保留与运行开销','',
'每个尾段都相对本臂自己的55秒已审计解计算局部收益；它不同于相对独立C60的60秒配对差。新路线数是最终有向路线集合相对该55秒状态的差集。','',
'|臂|尾段接受次数|最终新路线数|每单元尾段增益 U|每单元尾段实耗 s|严格请求|缓存命中|实际严格计算|独立复算|原生前缀|被支配前缀|',
'|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for arm in ('TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED'):
    t=totals[arm];lines.append(f"|{arm}|{t['tail_accepted']:.0f}|{t['final_new_routes']:.0f}|{t['tail_gain_U']/50:.3f}|{t['tail_wall_s']/50:.6f}|{t['strict_requests']:.0f}|{t['cache_hit']:.0f}|{t['strict_actual_computation_attempts']:.0f}|{t['independent']:.0f}|{t['native_prefixes']:.0f}|{t['native_dominated']:.0f}|")
lines+=['',
'运行级尾段成本和枚举数量来自独立轨迹，不能当作同状态严格提速证据。已有304组同状态支配开关对照仍是机制等价性与耗时比较的主要依据；它显示减少前缀但核函数耗时增加。本批也不据较小的端点差额改写这一结论。',
'','## 判定与适用范围','',
'L−C60均值、至少7/10几何改善、最差几何不低于−25 U，以及L−PAIR、L−TRIPLE门槛均通过。L−ALNS平均−111.035 U、4/10几何改善，未达到至少+25 U及7/10的双门槛。因此停止本固定迁移配方，不改选PAIR、不调参、不补跑。',
'',
'当前证据支持：冻结MASKCO上的保序多路线重组能在若干新派生几何中显著改善自身基线，收益强度随几何及品质—运输权衡变化；尚不支持“跨新几何稳定超越ALNS”的论文主张。后续论文宜明确限定模型、候选域与适用条件，保留强基线差距，正式测试仍关闭。',
'',
'## 复现、审计与费用','',
f"后处理独立审计{states['states']}个完整状态、{states['routes']}条路线；511条加载/数据准入/搜索/后审计记录独立重建通过。工作器退出0，自有tmux结束；回收2219个原件及1份归档清单，核对通过。",
'',
'新批独立保护25,200秒，旧专项余额未转入。初读准备实耗UNKNOWN、保守借记600秒；其后连续单调时钟覆盖准备、远端运行、回收和交付，不把重叠区间重复相加。最终交付累计费用以[delivery_close.json](delivery_close.json)为准，原[activity_close.json](activity_close.json)保留程序关账时点。',
'',
'[250项状态](matrix_status.csv) · [逐种子配对](paired_by_seed.csv) · [逐几何配对](paired_by_geometry.csv) · [机制明细](mechanism_by_geometry.csv) · [费用重建](accounting_reconstruction.json) · [原件](recovered/outputs) · [锁定协议](PROTOCOL.md)']
(HERE/'INTERPRETATION.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
(HERE/'interpretation_metrics.json').write_text(json.dumps(dict(sensitivity=sens,mechanism=totals),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
