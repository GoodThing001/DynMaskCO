"""从已归档实验表生成中文项目说明图。"""
from pathlib import Path
import sys
import json

import numpy as np
import pandas as pd
# 文档运行时优先；补充当前工作站已安装的绘图库。
sys.path.append(r'D:\AA_Py\A_Anaconda\Lib\site-packages')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.font_manager import FontProperties

HERE = Path(__file__).resolve().parent
DATA = HERE / 'data'
SUP = DATA / 'supplementary'
ROOT = HERE.parents[2]
FIG = HERE / 'figures'
FIG.mkdir(exist_ok=True)
FONT = FontProperties(fname=r'C:\Windows\Fonts\msyh.ttc').get_name()
plt.rcParams.update({'font.family': [FONT, 'DejaVu Sans'], 'font.size': 10, 'axes.titlesize': 11,
                     'axes.labelsize': 10, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.unicode_minus': False,
                     'pdf.fonttype': 42, 'svg.fonttype': 'none'})
BLUE, ORANGE, GREEN, GRAY = '#0072B2', '#D55E00', '#009E73', '#66717B'
registry = []

def csv(name):
    return pd.read_csv(SUP / name)

def finish(fig, name, title, source, kind='实验结果'):
    for ext in ['png', 'pdf', 'svg']:
        fig.savefig(FIG / f'{name}.{ext}', dpi=240, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    registry.append({'id': name, 'title': title, 'source': source, 'kind': kind})

def box(ax, x, y, w, h, txt, color=BLUE, size=11):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.02',
                 facecolor='white',edgecolor=color,linewidth=1.2))
    ax.text(x+w/2,y+h/2,txt,ha='center',va='center',fontsize=size,linespacing=1.7)

def arrow(ax,a,b,txt=''):
    ax.annotate('',xy=b,xytext=a,arrowprops={'arrowstyle':'->','color':GRAY,'lw':1.15})
    if txt: ax.text((a[0]+b[0])/2,(a[1]+b[1])/2+.06,txt,ha='center',fontsize=9,bbox={'facecolor':'white','edgecolor':'none','pad':1.5})

def canvas(w=7,h=3):
    fig,ax=plt.subplots(figsize=(w,h));ax.set(xlim=(0,10),ylim=(0,4));ax.axis('off');return fig,ax

def forest(df, labels, title, name, source, val='U', lo='lo', hi='hi', xlabel='配对净效益增量 ΔU（U，越右越好）', height=3.2):
    fig,ax=plt.subplots(figsize=(7.2,height)); y=np.arange(len(df))
    v=df[val].to_numpy(float);l=df[lo].to_numpy(float);h=df[hi].to_numpy(float)
    ax.axvline(0,color=GRAY,lw=.8,ls='--')
    ax.errorbar(v,y,xerr=[v-l,h-v],fmt='o',color=BLUE,capsize=3,ms=5)
    ax.set_yticks(y,labels);ax.invert_yaxis();ax.set_xlabel(xlabel);ax.grid(axis='x',alpha=.15)
    fig.tight_layout();finish(fig,name,title,source)

# 01 研究结构
fig,ax=canvas(7.2,3.2)
for x,t in [(0.1,'静态冷链任务\n订单、时窗、品质、容量'),(3.6,'MaskCO–OrderSplit\n掩码重构＋经济分车'),(7.1,'研究结论\n完整方法与机制证据')]: box(ax,x,2.25,2.8,1.2,t,size=10)
arrow(ax,(2.9,2.85),(3.6,2.85));arrow(ax,(6.4,2.85),(7.1,2.85))
box(ax,.5,.25,9,1.1,'证据体系：多来源比较　同期消融　冷链情景　精确子问题　学习诊断　规模测试',GRAY,10)
arrow(ax,(5,2.25),(5,1.35))
finish(fig,'01_overview','项目的任务、方法与证据结构','METHOD_FREEZE.md；EVIDENCE_MAP.md','结构示意')

# 02 目标分解
fig,ax=canvas(7.2,2.6)
for x,t,c in [(.1,'交付品质价值\np Σ mᵢqᵢ',BLUE),(3.55,'距离费用\nc_d Σ D_r',ORANGE),(7,'制冷费用\nc_t Σ 时长',ORANGE)]: box(ax,x,1.3,2.8,1.6,t,c)
ax.text(3.2,2.1,'−',fontsize=22,ha='center');ax.text(6.65,2.1,'−',fontsize=22,ha='center')
ax.text(5,.5,'最大化所有车辆总净效益 U；全部硬约束均须满足',ha='center',fontsize=12)
finish(fig,'02_objective','经济目标的三个组成部分','publication_model_v1.json','模型示意')

# 03 调度时序
fig,ax=plt.subplots(figsize=(7.2,2.7)); ax.set_xlim(0,10);ax.set_ylim(0,2.3);ax.axis('off')
segments=[(.3,1.9,'行驶',BLUE),(1.9,3,'等待',GRAY),(3,4.5,'服务',GREEN),(4.5,7.1,'后续客户',BLUE),(7.1,9.6,'空载回仓',ORANGE)]
for a,b,t,c in segments:ax.add_patch(Rectangle((a,.8),b-a,.4,facecolor=c,alpha=.85));ax.text((a+b)/2,1.4,t,ha='center')
for x,t in [(.3,'本车出发 tᵣ'),(3,'开始服务 Bᵢ'),(4.5,'完成交付 Cᵢ'),(9.6,'回仓 Tᵣ')]:ax.plot([x,x],[.65,1.25],c='black',lw=.6);ax.text(x,.35,t,ha='center',fontsize=9)
ax.annotate('',xy=(4.5,1.8),xytext=(.3,1.8),arrowprops={'arrowstyle':'<->'})
ax.text(2.4,2.08,'品质年龄：Cᵢ − tᵣ',ha='center',va='center')
finish(fig,'03_timeline','路线时钟与交付品质的计时边界','publication_model_v1.json；method.tex','示意，区段非比例')

# 04 品质模型曲线（由配置计算）
model=json.loads((DATA/'publication_model_v1.json').read_text(encoding='utf8'))
fig,ax=plt.subplots(figsize=(7.2,3.15));t=np.linspace(0,1000,201)
for key,label,c,ls in [('slow_Product3','慢衰减',GREEN,'--'),('main_Product1','基准衰减',BLUE,'-'),('fast_Product2','快衰减',ORANGE,':')]:
    rate=model['quality']['profiles'][key]['k_ref_per_s']*60;ax.plot(t,1-rate*t,label=label,color=c,ls=ls,lw=1.7)
for q in [.8,.85]:ax.axhline(q,color=GRAY,ls='--',lw=.65);ax.text(995,q+.004,f'q = {q:.2f}',ha='right',fontsize=9)
ax.set(xlabel='本车出发至交付完成的时间（min）',ylabel='运输品质保留率 q',ylim=(.76,1.01));ax.legend(frameon=False,loc='lower left');ax.grid(alpha=.13);fig.tight_layout()
finish(fig,'04_quality','275 K 恒温下的品质模型曲线','publication_model_v1.json；由冻结参数解析计算','模型计算，非测量')

# 05 算法流程
fig,ax=canvas(7.2,4.2)
for x,y,t in [(.3,2.8,'共同可行初解'),(3.65,2.8,'掩码 → 一次预测'),(7,2.8,'重复经济修复'),(7,.5,'跨车顺序＋Split'),(3.65,.5,'严格评价与接受'),(.3,.5,'预算内最好可行解')]:box(ax,x,y,2.65,.85,t,size=10)
arrow(ax,(2.95,3.23),(3.65,3.23));arrow(ax,(6.3,3.23),(7,3.23));arrow(ax,(8.3,2.8),(8.3,1.35),'每三轮')
arrow(ax,(7,.92),(6.3,.92));arrow(ax,(3.65,.92),(2.95,.92));arrow(ax,(5,1.35),(5,2.8),'继续下一轮')
ax.text(1.6,2.05,'每四轮回到最好解\n全局在线预算 60 s',ha='center',fontsize=10)
finish(fig,'05_algorithm','完整求解器的在线流程','method.tex；locked_method.json','算法示意')

# 06 网络
fig,ax=canvas(7.2,2.8)
for x,t in [(.1,'节点静态属性\n保留的车队边'),(3.55,'编码器 16 层\n解码器 6 层'),(7,'对称边热图 hᵢⱼ\n指导候选排序')]:box(ax,x,1.4,2.8,1.6,t)
arrow(ax,(2.9,2.2),(3.55,2.2));arrow(ax,(6.35,2.2),(7,2.2));ax.text(5,.55,'特征维度 256；8 个注意力头；一次热图供多次修复复用',ha='center',fontsize=10)
finish(fig,'06_network','掩码重构网络的输入、结构与输出','method.tex','网络结构示意')

# 07 候选插位
fig,ax=canvas(7.2,3)
box(ax,.1,2.4,2.2,1,'待插入客户 i');box(ax,3.4,2.4,2.7,1,'距离候选＋热图候选');box(ax,7.2,2.4,2.65,1,'严格路线评价')
arrow(ax,(2.3,2.9),(3.4,2.9));arrow(ax,(6.1,2.9),(7.2,2.9))
box(ax,2.2,.45,5.7,1.1,'选择经济边际增益最高的可行插位\n保留单客户路线；不可行短名单触发补充扫描',GRAY,10);arrow(ax,(8.5,2.4),(7.5,1.55))
finish(fig,'07_repair','热图排序与经济评价的分工','method.tex','算法示意')

# 08 顺序/分车
fig,axes=plt.subplots(1,3,figsize=(7.2,3.1))
for ax in axes:ax.set(xlim=(0,4),ylim=(0,4));ax.axis('off')
axes[0].set_title('① 选择完整路线',fontsize=11);axes[1].set_title('② 跨车提出顺序',fontsize=11);axes[2].set_title('③ 经济动态规划分车',fontsize=11)
for y,seq,c in [(2.7,'ABC',BLUE),(1.3,'DEF',ORANGE)]:
    for i,ch in enumerate(seq):
        x=.6+i*1.35;axes[0].scatter(x,y,s=210,facecolor='white',edgecolor=c);axes[0].text(x,y,ch,ha='center',va='center');
        if i:axes[0].plot([x-1.35,x],[y,y],c=c,lw=.9,zorder=0)
for i,ch in enumerate('ADBECF'):
    x=.2+i*.71;axes[1].text(x,2.4,ch,ha='center',va='center',color=BLUE if ch in 'ABC' else ORANGE,fontsize=12)
axes[1].plot([.2,3.75],[2,2],c=GRAY);axes[1].text(2,.8,'暂不指定车辆边界',ha='center',fontsize=9)
axes[2].text(2,2.7,'0 → A → D → B → 0',ha='center',fontsize=9);axes[2].text(2,1.7,'0 → E → C → F → 0',ha='center',fontsize=9);axes[2].text(2,.6,'给定顺序的最优切分',ha='center',fontsize=9)
fig.tight_layout();finish(fig,'08_split','跨车顺序与经济分车的结构示例','method.tex；字母为示意客户','算法示意，非实测路线')

# 09 轮次
fig,ax=plt.subplots(figsize=(7.2,2.7));epochs=np.arange(1,13)
for i in epochs:ax.add_patch(Rectangle((i-.4,1.75),.8,.5,facecolor=BLUE,alpha=.75));ax.text(i,2,str(i),ha='center',va='center',color='white',fontsize=9)
ax.scatter([3,6,9,12],[1.1]*4,marker='s',s=90,color=ORANGE,label='Split 分支');ax.scatter([4,8,12],[.4]*3,marker='D',s=70,color=GREEN,label='从最好解重启')
ax.set(xlim=(.3,12.7),ylim=(0,2.8));ax.set_yticks([2,1.1,.4],['轮次','每三轮','每四轮']);ax.set_xticks([]);ax.spines[['bottom','left']].set_visible(False)
finish(fig,'09_epochs','固定控制器的周期安排','METHOD_FREEZE.md；method.tex','控制流程示意')

# 10 来源组成
fig,ax=plt.subplots(figsize=(7.2,2.7));ax.barh(['VRPPDL 订单日','XTW 路由几何','RWVRP 城市布局'],[10,8,8],color=[BLUE,ORANGE,GREEN],height=.55)
for i,n in enumerate([10,8,8]):ax.text(n+.15,i,f'{n} 个案例',va='center')
ax.set(xlim=(0,12),xlabel='百客案例数量');ax.invert_yaxis();fig.tight_layout();finish(fig,'10_sources','主要固定外部面板的组成','protocol.tex','实验设计')

# 11 统计层级
fig,ax=canvas(7.2,3.1)
for x,t in [(.1,'同案例、同种子配对\n计算 ΔU'),(3.55,'先平均三个种子\n再计算来源均值'),(7,'三个来源各占 1/3\n形成宏平均')]:box(ax,x,1.6,2.8,1.6,t,size=10)
arrow(ax,(2.9,2.4),(3.55,2.4));arrow(ax,(6.35,2.4),(7,2.4));ax.text(5,.65,'区间：来源内重采样完整案例；三个搜索种子不增加独立几何样本数',ha='center',fontsize=10)
finish(fig,'11_statistics','配对估计与案例级统计层次','protocol.tex；factorial_confirm01/plan.json','分析方法示意')

# 12 因子设计
fig,ax=canvas(7.2,3.3)
for x,y,t,c in [(1.8,2,'HYBRID_D',GRAY),(5.8,2,'HYBRID',BLUE),(1.8,.3,'ORDER_SPLIT_D',GRAY),(5.8,.3,'ORDER_SPLIT',BLUE)]:box(ax,x,y,2.5,1,t,c)
ax.text(.2,2.5,'无 Split',ha='left');ax.text(.2,.8,'有 Split',ha='left');ax.text(3.05,3.6,'距离引导',ha='center');ax.text(7.05,3.6,'学习引导',ha='center')
arrow(ax,(4.3,2.5),(5.8,2.5),'A');arrow(ax,(4.3,.8),(5.8,.8),'B');arrow(ax,(3.05,2),(3.05,1.3),'D');arrow(ax,(7.05,2),(7.05,1.3),'C')
finish(fig,'12_factorial_design','同期四臂消融的两个因素','factorial_confirm01/plan.json','实验设计')

fac=csv('factorial_confirm01/summary.csv');labs=['C：学习条件下 Split','D：距离条件下 Split','A：无 Split 的学习增量','B：有 Split 的学习增量','交互 B−A']
forest(fac,labs,'同期四臂的五项配对效应','13_factorial_effects','factorial_confirm01/summary.csv',height=3.4)
src=csv('factorial_confirm01/source_contrasts.csv')
fig,axes=plt.subplots(1,2,figsize=(7.2,3.1),sharey=True)
for ax,k,title,c in zip(axes,['C_split_learned','D_split_distance'],['学习引导下的 Split','距离引导下的 Split'],[BLUE,ORANGE]):
    d=src[src.contrast==k].set_index('source').loc[['VRPPDL','XTW','RWVRP']];v=d.U.values
    ax.errorbar(v,range(3),xerr=[v-d.lo.values,d.hi.values-v],fmt='o',color=c,capsize=3);ax.axvline(0,c=GRAY,ls='--',lw=.7);ax.set_title(title);ax.set_xlabel('ΔU（U）');ax.set_yticks(range(3),['VRPPDL','XTW','RWVRP']);ax.grid(axis='x',alpha=.13)
axes[0].invert_yaxis();fig.tight_layout();finish(fig,'14_split_sources','Split 组合收益的来源差异','factorial_confirm01/source_contrasts.csv')

cases=csv('factorial_confirm01/case_contrasts.csv');keys=fac.contrast.tolist();pv=cases.pivot(index=['source','case'],columns='contrast',values='U').reindex(columns=keys)
order=sorted(pv.index,key=lambda x:({'VRPPDL':0,'XTW':1,'RWVRP':2}[x[0]],x[1]));pv=pv.reindex(order)
fig,ax=plt.subplots(figsize=(7.2,7));limit=max(abs(pv.values.min()),abs(pv.values.max()));im=ax.imshow(pv.values,aspect='auto',cmap='RdBu',vmin=-limit,vmax=limit)
for i in range(len(pv)):
    for j in range(5):ax.text(j,i,f'{pv.iloc[i,j]:.1f}',ha='center',va='center',fontsize=8,color='white' if abs(pv.iloc[i,j])>.57*limit else 'black')
short=[f'{s} {i+1:02d}' for s in ['VRPPDL','XTW','RWVRP'] for i in range({'VRPPDL':10,'XTW':8,'RWVRP':8}[s])]
ax.set_yticks(range(26),short);ax.set_xticks(range(5),['C：Split\n学习','D：Split\n距离','A：学习\n无 Split','B：学习\n有 Split','交互']);ax.tick_params(length=0);fig.colorbar(im,ax=ax,label='案例均值 ΔU（U）',shrink=.7);fig.tight_layout()
finish(fig,'15_case_effects','26 个案例的消融效应','factorial_confirm01/case_contrasts.csv；案例在各来源内按标识排序')
pd.DataFrame({'图中标签':short,'source':[i[0] for i in order],'case':[i[1] for i in order]}).to_csv(HERE/'case_labels.csv',index=False,encoding='utf-8-sig')

exe=csv('factorial_confirm01/execution_summary.csv')
fig,axes=plt.subplots(1,2,figsize=(7.2,3.35))
colors=[GRAY,BLUE,GRAY,BLUE]
for ax,col,label,scale in [(axes[0],'iterations','平均重构次数（万）',1e4),(axes[1],'forward_s','平均神经前向时间（s）',1)]:
    v=exe[col]/scale;ax.barh(exe.arm,v,color=colors,height=.6);ax.invert_yaxis();ax.set_xlabel(label)
    for i,x in enumerate(v):ax.text(x+max(v)*.02,i,f'{x:.2f}',va='center',fontsize=8)
    ax.set_xlim(0,max(v)*1.23)
axes[1].set_yticks([]);fig.tight_layout();finish(fig,'16_execution','同预算下的重构吞吐与前向耗时','factorial_confirm01/execution_summary.csv')

p7=csv('p7_external04/summary.csv')
forest(p7,['完整方法 − 增强 ALNS','距离版 − 增强 ALNS','增强 ALNS − 原 ALNS','完整方法 − 距离版'],'增强传统基线的配对比较','17_enhanced_baseline','p7_external04/summary.csv')

base=json.loads((DATA/'figure_values.json').read_text(encoding='utf8'))
names=list(base['panels']['VRPPDL-p100']['external_plus_candidate_ranks']);names=sorted(names,key=lambda n:sum(d['external_plus_candidate_ranks'][n] for d in base['panels'].values()))
mat=np.array([[d['external_plus_candidate_ranks'][n] for d in base['panels'].values()] for n in names])
fig,ax=plt.subplots(figsize=(7.2,4.8));im=ax.imshow(mat,cmap='Blues_r',vmin=1,vmax=15,aspect='auto')
for i in range(len(names)):
    for j in range(3):ax.text(j,i,str(mat[i,j]),ha='center',va='center',color='white' if mat[i,j]<7 else 'black')
ax.set_yticks(range(len(names)),names);ax.set_xticks(range(3),['VRPPDL','XTW','RWVRP']);ax.tick_params(length=0);fig.tight_layout();finish(fig,'18_ranks','原十二外部方法比较的来源排序','figure_values.json；数值为来源平均净效益名次')

# 19 实际路线
route=json.loads((DATA/'route_example.json').read_text(encoding='utf8'));nodes=np.array(json.loads((DATA/'route_instance.json').read_text(encoding='utf8'))['nodes']);xy=nodes[:,1:3]
fig,axes=plt.subplots(1,2,figsize=(7.2,3.7),sharex=True,sharey=True)
for ax,name in zip(axes,['ALNS','ORDER_SPLIT']):
    f=route['fleets'][name]
    for r in f['routes']:
        pts=xy[[0]+r+[0]];ax.plot(pts[:,0],pts[:,1],lw=.65,alpha=.65,color=BLUE)
    ax.scatter(xy[1:,0],xy[1:,1],s=6,c=GRAY);ax.scatter(*xy[0],s=75,marker='*',c='black',zorder=5);ax.scatter(*xy[4],s=50,facecolors='none',edgecolors=ORANGE,zorder=6)
    ax.set_title(f'{name}：{len(f["routes"])} 辆车');ax.set_xlabel('投影横坐标（km）');ax.set_aspect('equal',adjustable='box')
axes[0].set_ylabel('投影纵坐标（km）');fig.tight_layout();finish(fig,'19_routes','比利时周一实例的实际车队路线','route_example.json；route_instance.json；seed=65001')

# 20 成本分解
fig,ax=plt.subplots(figsize=(7.2,3.2));r=p7.iloc[0];vals=[-r.quality_loss_U,-r.distance_cost_U,-r.refrigeration_U,r.U];labels=['品质价值贡献','距离费用贡献','制冷费用贡献','净增益']
start=0
for i,v in enumerate(vals):
    if i==3:bottom=0
    else:bottom=start if v>=0 else start+v
    ax.bar(i,abs(v),bottom=bottom,color=BLUE if v>=0 else ORANGE,width=.6)
    ax.text(i,(bottom+abs(v))+(4 if v>=0 else 3),f'{v:+.2f}',ha='center',fontsize=10)
    if i<3:start+=v
ax.set_xticks(range(4),labels);ax.set_ylabel('对净效益增量的贡献（U）');ax.axhline(0,c=GRAY,lw=.6);ax.set_ylim(0,140);fig.tight_layout();finish(fig,'20_cost_decomposition','完整方法相对增强 ALNS 的经济取舍','p7_external04/summary.csv')

scen=csv('p6_extended02/summary.csv');scen=scen[scen.contrast=='ORDER_SPLIT-ALNS_NATIVE'];scnames={'base':'基准','slow_decay':'慢衰减','fast_decay':'快衰减','quality_085':'品质阈值 0.85','value_half':'货值 ×0.5','value_double':'货值 ×2','refrigeration_double':'制冷单价 ×2','distance_double':'距离单价 ×2','ambient_303':'环境温度 303 K'}
forest(scen,[scnames[x] for x in scen.scenario],'九种冷链情景的比较','21_scenarios','p6_extended02/summary.csv',height=4.2)
replan=csv('p6_extended02/replanning_summary.csv'); rp=replan[replan.scenario=='value_double']
fig,ax=plt.subplots(figsize=(7.2,2.8));ax.barh(rp.arm,rp.conditional_replanning_U,color=[BLUE,GRAY,ORANGE],height=.55)
for i,x in enumerate(rp.conditional_replanning_U):ax.text(x+5,i,f'{x:.2f}',va='center')
ax.set(xlim=(0,380),xlabel='货值翻倍后的平均重新规划收益（U）');ax.invert_yaxis();fig.tight_layout();finish(fig,'22_replanning','旧路线保持可行时重新规划的价值','p6_extended02/replanning_summary.csv；货值翻倍情景')

fw=csv('fullwall02r1/summary.csv');d=fw[fw.arm.str.startswith('f0_')]
forest(d,d.arm.tolist(),'完整控制器中的检查点差异','23_checkpoints','fullwall02r1/summary.csv',val='vs_distance_U',lo='vs_distance_U_lo',hi='vs_distance_U_hi',height=2.7)

fs=csv('p8_case_metrics.csv');agg=fs.groupby(['source','arm'])[['regret_U','hit_rate']].mean().groupby('arm').mean();choose=['distance','economy','f0_r0','f0_r1','f0_r2','random_f0_r0','random_f0_r1','random_f0_r2'];d=agg.loc[choose]
fig,ax=plt.subplots(figsize=(7.2,3.7));ax.barh(d.index,d.regret_U,color=[GRAY,GREEN,BLUE,BLUE,BLUE,ORANGE,ORANGE,ORANGE],height=.6)
for i,x in enumerate(d.regret_U):ax.text(x+.15,i,f'{x:.2f}',va='center',fontsize=9)
ax.set(xlim=(0,14.5),xlabel='平均插位遗憾（U，越小越好）');ax.invert_yaxis();fig.tight_layout();finish(fig,'24_fixed_state','共同固定状态下的局部插位遗憾','p8_case_metrics.csv；先案例、后来源等权')
agg.to_csv(HERE/'fixed_state_summary.csv',encoding='utf-8-sig')

rb=csv('rankbudget01/summary.csv');fig,axes=plt.subplots(1,2,figsize=(7.2,4),sharey=True)
for ax,budget,title in zip(axes,['wall','work'],['60 秒墙钟预算','固定重构工作量']):
    d=rb[(rb.budget==budget)&rb.arm.str.startswith('f0_')];v=d.vs_distance_U.to_numpy()
    ax.errorbar(v,np.arange(len(d)),xerr=[v-d.vs_distance_U_lo.to_numpy(),d.vs_distance_U_hi.to_numpy()-v],fmt='o',color=BLUE,capsize=2);ax.axvline(0,c=GRAY,ls='--',lw=.7);ax.set_title(title);ax.set_xlabel('相对距离排序 ΔU（U）');ax.set_yticks(range(len(d)),[s.replace('calibrated','校准').replace('raw','原始') for s in d.arm])
axes[0].invert_yaxis();fig.tight_layout();finish(fig,'25_rank_budget','原始与校准热图在两种预算下的表现','rankbudget01/summary.csv')

small=csv('sized_native01r1/small_summary.csv');fig,axes=plt.subplots(1,2,figsize=(7.2,2.8));y=np.arange(3)
axes[0].barh(y,small.optimal_hits,color=[BLUE,GRAY,ORANGE]);axes[0].set_yticks(y,small.arm);axes[0].set(xlim=(0,21),xlabel='达到精确最优的端点数 / 18')
axes[1].barh(y,small.gap_pct,color=[BLUE,GRAY,ORANGE]);axes[1].set_yticks([]);axes[1].set(xlim=(0,5.7),xlabel='平均经济损失差距 Gap_L（%）')
for ax,col in zip(axes,['optimal_hits','gap_pct']):
    ax.invert_yaxis()
    for i,v in enumerate(small[col]):ax.text(v+.12,i,f'{v:.2f}' if col=='gap_pct' else str(int(v)),va='center',fontsize=9)
fig.tight_layout();finish(fig,'26_exact','六个十客户精确子问题的结果','sized_native01r1/small_summary.csv')

scale=csv('sized_native01r1/scale_contrasts.csv');exs=csv('sized_native01r1/execution_summary.csv');fig,axes=plt.subplots(1,2,figsize=(7.2,3.3))
for ax,d,title in [(axes[0],scale[scale.N<=200],'50–200 客'),(axes[1],scale[scale.N==500],'500 客')]:
    x=np.arange(len(d));w=.35
    ax.bar(x-w/2,d.order_minus_classical_U,w,color=BLUE,label='完整方法');ax.bar(x+w/2,d.distance_minus_classical_U,w,color=ORANGE,label='距离版');ax.axhline(0,c=GRAY,lw=.6);ax.set_xticks(x,d.N.astype(str));ax.set_xlabel('客户数');ax.set_title(title)
axes[0].set_ylabel('相对增强 ALNS 的 ΔU（U）');axes[0].legend(frameon=False,fontsize=9);axes[1].ticklabel_format(axis='y',style='plain');fig.tight_layout();finish(fig,'27_scale_quality','真实规模变化下的同预算解质量','sized_native01r1/scale_contrasts.csv；两个面板纵轴不同')

d=exs[exs.arm=='ORDER_SPLIT'];fig,axes=plt.subplots(1,2,figsize=(7.2,3.1));x=np.arange(4)
axes[0].bar(x,d.forward_s,color=BLUE);axes[0].axhline(60,c=GRAY,ls='--',lw=.8);axes[0].set_xticks(x,d.N);axes[0].set(ylabel='神经前向平均时间（s）',xlabel='客户数',ylim=(0,67))
for i,v in enumerate(d.forward_s):axes[0].text(i,v+1,f'{v:.2f}',ha='center',fontsize=9)
axes[1].bar(x,d.initial_only,color=ORANGE);axes[1].set_xticks(x,d.N);axes[1].set(ylabel='仅返回初解的端点数 / 9',xlabel='客户数',ylim=(0,10))
for i,v in enumerate(d.initial_only):axes[1].text(i,v+.2,str(int(v)),ha='center',fontsize=9)
fig.tight_layout();finish(fig,'28_scale_runtime','规模增长对神经前向和有效搜索的影响','sized_native01r1/execution_summary.csv')

# 29 工程地图
fig,ax=canvas(7.2,3.6)
for x,y,w,t,c in [(.1,2.5,2.8,'冻结问题配置\npublication_model_v1.json',GRAY),(3.55,2.5,2.8,'求解核心\npool_search / repair / Split',BLUE),(7,2.5,2.8,'独立评价器\n重算时间线与目标',GREEN),(.1,.35,2.8,'原始实例与映射\n公开来源、既有变换',GRAY),(3.55,.35,2.8,'实验端点与汇总\nCSV、JSON、完成记录',BLUE),(7,.35,2.8,'论文与中文说明\n图表、正文、复现代码',GREEN)]:box(ax,x,y,w,1.05,t,c,8)
arrow(ax,(2.9,3),(3.55,3));arrow(ax,(6.35,3),(7,3));arrow(ax,(1.5,1.4),(4,2.5));arrow(ax,(8.5,2.5),(5.5,1.4));arrow(ax,(6.35,.87),(7,.87))
finish(fig,'29_project_map','项目文件与证据的对应关系','METHOD_FREEZE.md；EVIDENCE_MAP.md','工程结构示意')

(HERE/'figure_catalog.json').write_text(json.dumps(registry,ensure_ascii=False,indent=2),encoding='utf8')
print(f'FIGURES {len(registry)}')
