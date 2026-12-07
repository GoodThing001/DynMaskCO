"""Create slide-ready content from existing evidence tables."""
import csv,json
from pathlib import Path
R=Path(__file__).resolve().parent
E=R/'evidence'/'classic_source'
def read(name):
    with (E/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def fmt(v,d=2):return f'{float(v):,.{d}f}'
def paper_figure_path(path):
    name = path.replace('\\', '/').rsplit('/', 1)[-1]
    return str(R / 'evidence/papers_car_rrnco_ccf/figures' / name)

slides=[]
def add(title,subtitle,headers,rows,source,cue,note='',**kw):
    slides.append(dict(title=title,subtitle=subtitle,headers=headers,rows=rows,source=source,cue=cue,note=note,**kw))
add('经典与冷链任务采用不同目标和评价单位','P5-V2：标准目标 Python 适配；与冷链原生求解器分别报告',
 ['任务','数据与样本','目标与单位'],[
 ['冷链主面板','三来源 26 案例，百客投影','最大化总净效益 U；品质等硬约束'],
 ['CVRP','CVRPLIB X 系列，100 实例','最小化逐边整数距离；Gap 对参考值'],
 ['VRPTW','Solomon 56 实例，C1/C2/R1/R2/RC1/RC2','车辆数优先，其次双精度距离 (K,D)'],
 ['STD_NORM','100 CVRP + 56 VRPTW，3 种子','改变输入归一化，目标和预算不变']],
 '来源：P5_standard_vrp_v2/EXPERIMENT_PROTOCOL_V2.md；FINAL_REPORT_V2.md',
 '标准任务适配保持冷链检查点不变，但目标函数与实现不同。这里检验迁移表现，不能把距离Gap和冷链净效益相加或排序。',
 '全部端点在线 60 秒、单物理核；标准任务结果不替代冷链方法主结果',widths=[170,440,540],height=350,size=18)
cvrp=read('cvrp_gap_by_size.csv');methods=['ORDER_SPLIT','ORDER_SPLIT_D','MASK','SLOT','DIST','DIST_SLOT','ALNS','VNS','PyVRP'];sizes=['100–199','200–499','500–1000']
add('CVRP：分车方法优于部分基线，但与 PyVRP 仍有差距','CVRPLIB X：100 实例 × 3 种子；Gap 越低越好',
 ['方法','100–199 客','200–499 客','500–1000 客'],[[m]+[fmt(next(r['平均Gap百分比'] for r in cvrp if r['方法']==m and r['规模']==z))+'%' for z in sizes] for m in methods],
 '来源：cvrp_gap_by_size.csv；P5-V2 自有方法，P5-V1 冻结外部结果按协议复用',
 '同为距离最小化的比较中，PyVRP在三个规模段均有更低的参考差距。学习版均值低于部分传统基线，但不优于同规则距离版。',
 '规模段实例数为 22 / 46 / 32；每实例三种子，表中先按实例平均',height=435,size=16.5,widths=[340,270,270,270])
neur=read('cvrp_neural_effect.csv')
add('CVRP 消融：结构贡献与神经引导方向不同','ΔD = 100 × (D_A − D_B) / D_B；负值表示改善',
 ['对比 A − B','平均 ΔD','A 胜 / 平 / 负'],[
 ['ORDER_SPLIT − MASK','−0.406%','196 / 0 / 104'],
 ['ORDER_SPLIT_D − DIST','−0.372%','195 / 1 / 104'],
 *[[r['方法A']+' − '+r['方法B'],fmt(r['平均距离变化百分比'],3)+'%',f"{r['A胜']} / 0 / {r['A负']}"] for r in neur]],
 '来源：mechanism_source_table.csv（CVRP 部分）；cvrp_neural_effect.csv',
 '分车搜索在两种引导下改善标准距离目标，而训练热图在同结构比较中平均增加距离。该结果帮助把搜索结构贡献与冷链训练知识的迁移能力分开。',
 '300 个配对端点来自 100 实例 × 3 种子，不当作 300 个独立几何',widths=[570,260,320],height=365,size=18)
v=read('vrptw_six_categories.csv');cats=['C1','C2','R1','R2','RC1','RC2'];rows=[]
for cat in cats:
    q=[r for r in v if r['面板']=='全56实例' and r['类别']==cat]
    vals=[]
    for m in ['ORDER_SPLIT','ORDER_SPLIT_D','PyVRP']:
        r=next(r for r in q if r['方法']==m);vals.append(fmt(r['平均K'])+' / '+fmt(r['平均D']))
    rows.append([cat]+vals)
add('VRPTW：六类实例分别报告车辆数与距离','单元格为平均 K / 平均 D；PyVRP 为距离目标参照',
 ['类别','ORDER_SPLIT','ORDER_SPLIT_D','PyVRP（距离目标）'],rows,
 '来源：vrptw_six_categories.csv；既有逐端点表重汇；PyVRP 0.11.3 冻结适配器',
 '自有求解按车辆数优先，然后距离；PyVRP适配器未设置车辆固定成本，实际优化距离，不能称它是相同字典序目标的排名赢家。各自终解通过独立双精度复算。',
 'CVRPLIB 参考为距离优先路线；其中 8/56 仅在一位小数截断下满足时窗',widths=[140,330,330,350],height=385,size=18)
vm=read('vrptw_neural_mechanism_separate_metrics.csv')
add('VRPTW 消融：分开比较车辆数与同车数距离','各比较 168 配对；胜负采用 (K,D) 字典序，距离平局容差 10⁻⁶',
 ['对比 A − B','平均 ΔK','同 K 的 ΔD%','A 胜 / 平 / 负'],[[r['方法A']+' − '+r['方法B'],fmt(r['平均DeltaK'],3),fmt(r['同K平均DeltaD百分比'],3)+'%',f"{r['A字典序胜']} / {r['平']} / {r['A字典序负']}"] for r in vm[:5]],
 '来源：vrptw_neural_mechanism_separate_metrics.csv；已有端点重新汇总',
 '分车组合更常减少车辆，但相同车辆数子集中平均距离可增加。车辆数和距离采用不同单位，分别展示才能清楚解释字典序目标的取舍。',
 '同 K 距离只在对应配对子集计算；与全样本平均 ΔK 不合并为单一百分比',widths=[490,170,210,280],height=370,size=17)
add('输入归一化对齐未带来稳定的标准任务收益','STD_NORM 相对 ORDER_SPLIT；既有 468 个正式端点',
 ['任务','归一化版 胜 / 平 / 负','数值变化','解释'],[
 ['CVRP','139 / 0 / 161','平均距离 +0.056%','方向接近持平'],
 ['VRPTW','74 / 22 / 72','平均 ΔK +0.071','同样没有一致改善'],
 ['VRPTW 车辆数','更少 22 / 相等 112 / 更多 34','总分母 168','字典序胜负与 K 胜负不同']],
 '来源：std_norm.csv；P5-V2 V2-10 输入编码对齐分析',
 'VRPTW的146是排除22个平局后的符号检验样本量，配对总数是168。该受控结果不支持把标准任务落后主要归因于输入尺度。',
 '未增加训练或选择新权重；只评价固定编码处理的效果',widths=[220,370,270,290],height=305,size=19)
p4=read('表11_Solomon冷链18法.csv')
selected=['ORDER_SPLIT','ORDER_SPLIT_D','ALNS','NDS-Econ','VNS','CaR','DeepACO','PyVRP']
add('Solomon 冷链投影：完整方法对外部基线保持优势','P4：9 个百客 C 类投影 × 3 种子 × 18 方法 = 486 端点',
 ['方法','C1 净效益 U','C2 净效益 U'],[[m]+[fmt(next(r['mean_U'] for r in p4 if r['panel']==z and r['method']==m)) for z in ['C1','C2']] for m in selected],
 '来源：表11_Solomon冷链18法.csv；P4_solomon_coldchain 完整 18 方法表',
 '本页使用Solomon几何和冷链投影目标，不是上一节的标准VRPTW。C1与C2分别报告，距离版略优于学习版的数值也保留。',
 '投影改变任务属性；不能称为原始 Solomon 标准目标上的性能',widths=[390,380,380],height=420,size=17.5)
p4d=read('表11b_Solomon配对增量.csv')
add('Solomon 冷链消融：组合有收益，学习增量为负均值','每个单元格为完整方法相对对应方法的平均 ΔU',
 ['来源','相对 MASK','相对 SLOT','相对 ALNS','相对距离版'],[[z]+[fmt(next(r['delta_U'] for r in p4d if r['panel']==z and r['comparator']==m)) for m in ['MASK','SLOT','ALNS','ORDER_SPLIT_D']] for z in ['C1','C2']],
 '来源：表11b_Solomon配对增量.csv；P4 既有端点',
 '冷链场景下也并非所有面板都有正向学习增量。本页强化结构贡献而非神经增益的普遍性，两个类群的距离版平均略优。',
 'C1：5 实例 × 3 种子；C2：4 实例 × 3 种子',widths=[150,250,250,250,250],height=230,size=21)
add('数据来源端方法按原任务与统一复评分开介绍','数据来自同一来源，不代表目标、约束与计费口径相同',
 ['来源','来源端方法或参考','本项目对接方式'],[
 ['VRPPDL','多仓取送、班次干线同步的作者 ALNS','保留数据来源；冷链百客投影统一评价'],
 ['XTW / CVRPLIB','原始距离参考与 PyVRP 等经典求解器','标准目标用距离 Gap；冷链目标单独比较'],
 ['RWVRP','零售城市实例、生成与验证流程','8 城市静态投影；与 RRNCO 100 城市区分'],
 ['Solomon','CVRPLIB 距离参考 / SINTEF 字典序参考','本批参考来自 CVRPLIB，明确其身份']],
 '来源：classic_source/source_method_evidence.csv；P5-V2 来源与评价器说明',
 '新增来源端资料用于说明任务原貌和参照方法。若缺乏同一任务、同一目标、同一预算的端点，就不能把作者原表数字放入统一冷链排名。',
 '来源原文性能、已有适配复评、数据参考值各保留其原始身份',widths=[250,450,450],height=350,size=18)
add('基线的训练与迁移身份需要同时说明','统一在线比较不意味着相同训练成本或原论文完整复现',
 ['方法组','本项目身份','汇报中的可比范围'],[
 ['AM / POMO / DeepACO / CaR','冷链任务适配，局部训练 11,400 更新','同目标、同在线预算后的本地结果'],
 ['CaDA / MVMoE / RRNCO / RouteFinder','作者预训练权重迁移','固定迁移设置的实际求解表现'],
 ['NDS-Econ / ALNS / VNS','移除、重插与传统搜索适配','统一冷链评价的车队终值'],
 ['PyVRP','冷链代理搜索 + 严格复评；标准任务直接目标','按各实验具体目标分别解释']],
 '来源：冻结基线清单、P1_original_baselines、统一前瞻实验协议',
 '公平比较在本项目的目标、在线预算和评价器层面成立，但训练数据及预训练投入不同。原论文简介解释方法思想，项目表格报告本地适配结果。',
 '正文使用统一复评数据；原论文报告的性能只作为文献背景',widths=[430,360,360],height=350,size=18)

p1=read('表6b_相对MASK与SLOT配对增量表.csv')
panels=list(dict.fromkeys(r['panel'] for r in p1))
add('基础掩码与插位保护参照补足框架贡献','P1：62 案例 × 3 种子 × 2 内部参照 = 372 端点',
 ['来源面板','完整方法 − MASK ΔU','完整方法 − SLOT ΔU'],
 [[z]+[fmt(next(r['delta_U'] for r in p1 if r['panel']==z and r['comparator']==m)) for m in ['MASK','SLOT']] for z in panels],
 '来源：表6b_相对MASK与SLOT配对增量表.csv；P1_original_baselines',
 'MASK是10客移除、topk=8的基础掩码重构；SLOT添加最短可行绕行保护位。完整方法相对这两项参照体现整体搜索框架增量，各面板按原批次和几何身份报告。',
 '这些是项目内部参照；来源投影结果不等于原作者完整任务的复现',widths=[470,340,340],height=370,size=18)
add('来源端方法：新增原作者算法的任务定位','原论文算法思想与本地统一冷链实验分列',
 ['方法与出处','原任务的核心机制','与当前方法的关系'],[
 ['VRPPDL 作者 ALNS / 列生成\nEJOR，在线 2025 / 卷期 2026','多仓取送与班次干线同步；\nALNS 与主问题结合','数据来源端算法；\n本地 ALNS 为另行冷链适配'],
 ['VRPTWQ 精确算法\nTransportation Science，2026','易腐品、时窗和品质约束的\n精确求解','提供数据与建模背景；\nP4 未运行作者精确法'],
 ['GH 进化 / 混合元启发式\nINFOR 1999；EJOR 2005','面向大规模 VRPTW 的\n进化与分阶段搜索','本项目取百客冷链投影；\n原文距离不混入净效益表']],
 '来源：source_method_evidence.csv；作者论文与数据仓库，详细链接见备注',
 'VRPPDL原仓库公开ALNS及ALNS辅助列生成代码，但尚无作者方法在当前冻结净效益目标下的完整端点。正式稿与预印本数值不混用；这里只介绍已核实方法。',
 '来源端算法未获得同目标完整复评时，不填入本地数值排名',widths=[390,390,370],height=350,size=18)
add('相关冷链研究：经济模型与算法机制各有侧重','补充 AHACO、RRP/LAHC 的文献位置与原始目标',
 ['文献方法','原始问题与目标','本项目的差异'],[
 ['AHACO\nIEEE TITS，2023','电动冷藏车、可变速度、软时窗；\n混合蚁群 + 两阶段速度优化','固定速度、硬时窗；\n总净效益与经济分车'],
 ['RRP / LAHC\nIJPR / Energies，2020','冷藏运输；年度牵引、\n制冷与工资费用','当前多车品质价值目标 U；\n历史欧元成本不混用'],
 ['RWVRP / PDPCDPG 来源','真实门店场景与模拟订单；\n动态取送 / 滚动时域背景','本次仅静态配送投影；\n按已完成面板解释结果']],
 '来源：AHACO DOI 10.1109/TITS.2023.3249403；RRP DOI 10.3390/en13236214',
 'AHACO和LAHC是相关方法，不是P1内部MASK和SLOT的别名。没有当前同目标完整复评端点时，不能声称已在本批实验中击败它们。',
 '当前实测方法排名只使用已有统一评价端点；文献背景另列',widths=[320,445,385],height=350,size=19)

a=json.loads((R/'evidence/papers_am_cada_mvmoe/methods.json').read_text(encoding='utf-8'))['methods']
b=json.loads((R/'evidence/papers_car_rrnco_ccf/methods.json').read_text(encoding='utf-8'))['methods']
by={x['id']:x for x in a+b};methodsout=[]
for mid in ['AM','CaDA','CaR','MVMoE','RRNCO']:
    m=by[mid];figures=[]
    if mid in ['AM','CaDA','MVMoE']:
        selectedfig=m['figures'][:2] if mid=='AM' else m['figures'][:1]
        figures=[{'path':str(R/'evidence/papers_am_cada_mvmoe'/f['file'])} for f in selectedfig]
        caption='；'.join(f"原图 {f['number']}，第 {f['pdf_page_1based']} 页" for f in selectedfig)
        if mid=='AM':caption+='（解码器以 TSP 展示）'
        heading=m['slide_title_zh'];venue=m['venue_short'];summary=m['summary_zh'];innov=m['innovations_zh'];links=[m['official_url']];cue=m['speaker_notes_zh'];flow=m['flow_one_line_zh']
    else:
        figures=[{'path':paper_figure_path(m['figure']['path'])}]
        if mid=='CaR':figures.append({'path':paper_figure_path(m['optional_figure']['path'])})
        caption=f"原图 {m['figure']['figure_number']}，第 {m['figure']['pdf_page']} 页"
        if mid=='CaR':caption+='；原图 2，第 6 页'
        heading=m.get('display_name',m.get('slide_title_zh'));venue='ICLR 2026';summary=m.get('abstract_zh',m.get('summary_zh'));innov=m.get('innovations',m.get('innovations_zh'));links=list(m['sources'].values());cue=m['notes'];flow=' → '.join(m['workflow'])
    # Keep the complete reading notes in methods.json; on-slide copy focuses on three mechanisms.
    concise={
      'AM':['多头注意力编码节点关系。','状态上下文与可行性掩码共同驱动逐点构造。','确定性贪心 rollout 降低策略梯度方差。'],
      'CaDA':['显式约束提示区分任务组合。','全局与 Top-k 稀疏注意力协同。','双分支逐层融合，提高多约束表示能力。'],
      'MVMoE':['稀疏专家扩大多任务模型容量。','统一静态特征和动态状态。','问题级/节点级分层门控选择计算路径。'],
      'CaR':['学习可行性精修。','构造与短时精修联合训练。','共享编码器，并用精修优解监督构造。'],
      'RRNCO':['ANE：自适应行列双表示。','NAB：融合距离、时长与方向角。','OSRM 真实路网 100 城市基准。']}
    abstracts={
      'AM':'以多头注意力编码客户与图信息，依据路径状态和可行性掩码逐点构造路线。采用 REINFORCE 与贪心 rollout 基线训练，可按各任务的输入、约束与目标进行适配。',
      'CaDA':'将容量、开放路线、时窗等约束编码为提示，融合全局注意力与 Top-k 稀疏注意力，再以自回归解码器构造路线。统一模型据此识别不同约束组合。',
      'CaR':'将神经构造与轻量精修联合训练。构造模块提供多样候选，精修模块改善可行性和路线质量，优质精修解反向监督构造，两类策略共享编码表示。',
      'MVMoE':'以统一特征表示多类 VRP，在注意力网络中引入稀疏专家混合。分层门控选择稀疏或稠密分支及参与计算的专家，平衡模型容量与推理开销。',
      'RRNCO':'面向真实路网的非对称距离与时长，融合坐标、距离、方向角和时间特征，自回归生成路线。作者构建 100 城市路网基准，检验跨城市与聚簇分布迁移。'}
    methodsout.append(dict(heading=heading,venue=f'{venue} · 会议论文 · 现行 CCF A（2026 第七版）',source=f'来源：{m["title"]}，{venue}；{caption}',summary=abstracts[mid],innovations=concise[mid],figures=figures,figureCaption=caption,links=links,cue=cue,flow=flow))
(R/'build/additional_content.json').write_text(json.dumps({'slides':slides,'methods':methodsout},ensure_ascii=False,indent=2),encoding='utf-8')
print(f'{len(slides)} evidence slides; {len(methodsout)} paper slides')
