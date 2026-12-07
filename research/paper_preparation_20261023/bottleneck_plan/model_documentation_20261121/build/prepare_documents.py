from pathlib import Path
import json,re,sys,shutil
from lxml import etree

BASE=Path(__file__).resolve().parent
OUT=BASE.parent/'output'
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(BASE.parents[1]/'model_documentation_20261120'/'build'/'vendor'))
from math_conversion import to_omml

def read(name): return (BASE/name).read_text(encoding='utf-8-sig')
def sections(text):
    pieces=re.split(r'(?m)^(## .*)$',text)
    return [(pieces[i][3:],pieces[i+1].strip()) for i in range(1,len(pieces),2)]
def strip_num(s): return re.sub(r'^(?:[一二三四五六七八九十]+、|\d+(?:\.\d+)*[.、]?\s*)','',s)
def chapter(num,title,items):
    result=[f'# {num} {title}']
    for i,(heading,content) in enumerate(items,1):
        result.append(f'## {num}.{i} {strip_num(heading)}')
        j=0
        out=[]
        for line in content.splitlines():
            if line.startswith('### '):
                j+=1;line=f'### {num}.{i}.{j} {strip_num(line[4:])}'
            out.append(line)
        result.append('\n'.join(out))
    return '\n\n'.join(result)

model=sections(read('model_mechanism.md'))
data=sections(read('data_methods_metrics.md'))
intro=sections(read('introduction.md'))
intro[1]=(intro[1][0],intro[1][1].replace('figures/figure_framework.png','figures/figure_04_framework.png'))
model[2]=(model[2][0],model[2][1]+'\n\n![图2 冷链输入与MASKCO网络结构](figures/figure_05_network.png)')
model[4]=(model[4][0],model[4][1]+'\n\n![图3 真实热图与遮蔽上下文](figures/figure_06_heatmap.png)')
model[6]=(model[6][0],model[6][1]+'\n\n![图4 固定访问顺序上的经济分车](figures/figure_08_split.png)')
data[1]=(data[1][0],data[1][1]+'\n\n![图5 历史学习与既有面板的空间布局和需求结构；新荷比配送日及RWVRP另见本章来源表](figures/figure_10_data_distribution.png)')
parts=[chapter('1','项目概览与阅读路线',intro),chapter('2','锁版主模型与数学机制',model[:8])]
parts.append(chapter('3','数据来源与比较体系',[*data[:5],data[6]]))
if (BASE/'results_interpretation.md').exists():
    results=sections(read('results_interpretation.md'))
    parts.append(chapter('4','实验结果与机制分析',results))
else: raise FileNotFoundError('results_interpretation.md')
parts.append(chapter('5','FLEET_PRICE 全车队定价扩展',sections(read('fleet_price_explanation.md'))))
scope=model[8][1]
scope=re.sub(r'\n\n本章节对数值.*?(?:\n|$)','',scope)
scope+='\n\n最新统一16法覆盖62例，其中26个单位构成三来源前瞻主比较，6例GH同母客户块另列压力测试。四项近期神经对照采用作者权重直接迁移，MASKCO使用既有冷链适配。统一的是模型就绪后60秒在线预算；编译复用的首次请求结果单独说明。三个前瞻来源热图净增量+12.11 U的95%描述区间跨零；完整方法竞争力、同规则热图增量与实际业务可推广性分别解读。原FLEET_PRICE预留32例仍封存。'
parts.append(chapter('6','模型假设与适用范围',[('业务与方法假设',scope)]))
parts.append(chapter('7','项目结构与代码阅读',sections(read('project_navigation.md'))))
parts.append(chapter('8','符号速查与完整演算',sections(read('glossary_and_reading.md'))))
parts.append(chapter('附录A','原始结果字段词典',sections('## 字段说明\n'+data[5][1])))
parts.append('# 附录B 文献与来源索引\n\n'+read('primary_references.md')+'\n\n## 实现与实验记录索引\n\n'+data[-1][1])
manual='# MASKCO 静态冷链多车配送优化\n\n完整模型与项目阅读手册\n\n2026年11月21日\n\n'+ '\n\n'.join(parts)
manual=manual.replace('；本章节不为未显式记录的优化器默认项补造参数','')
manual=manual.replace('本章节不为未显式记录的优化器默认项补造参数。','')
manual=manual.replace('现有检查点明确记载这些取值；','现有检查点明确记载这些取值。')
manual=manual.replace('](figures/','](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/model_documentation_20261120/build/figures/')
script=read('presentation_script.md')

# Avoid ambiguity between distance and departure symbols across source chapters.
manual=manual.replace('qᵢ=1−k(T)(Cᵢ−Dᵣ)，其中 Cᵢ 为服务完成时刻、Dᵣ 为所属车辆出库时刻','qᵢ=1−κ(T)(Cᵢ−tᵣ⁰)，其中 Cᵢ 为服务完成时刻、tᵣ⁰ 为所属车辆出库时刻')
replacements={
 'U=ΣᵢmᵢPqᵢ−c_dΣᵣDᵣ−c_fΣᵣτᵣ':r'\(U=\sum_i m_ipq_i-c_d\sum_r D_r-c_f\sum_r\tau_r\)',
 'V₀=PΣᵢmᵢ':r'\(V_0=p\sum_i m_i\)',
 'L_q=ΣᵢmᵢP(1−qᵢ)':r'\(L_q=\sum_i m_ip(1-q_i)\)',
 'L=V₀−U=L_q+C_d+C_f':r'\(L=V_0-U=L_q+C_d+C_f\)',
 'ΔU=U_MASKCO−U_对照':r'\(\Delta U=U_{\mathrm{MASKCO}}-U_{\text{对照}}\)',
 '100×(U_MASKCO−U_ALNS)/U_ALNS':r'\(100\times(U_{\mathrm{MASKCO}}-U_{\mathrm{ALNS}})/U_{\mathrm{ALNS}}\)',
 'Uₘ,c,s':r'\(U_{m,c,s}\)',
 'ΣmPq':r'\(\sum_i m_ipq_i\)',
 '参考货值P=5/3 U/kg，里程费率c_d=1 U/km，制冷费率c_f=0.0972 U/(车·min)':r'参考货值 \(p=5/3\) U/kg，里程费率 \(c_d=1\) U/km，制冷费率 \(c_f=0.0972\) U/(车·min)',
 'P来自有文献依据':'p来自有文献依据',
}
for before,after in replacements.items():manual=manual.replace(before,after)
manual=manual.replace(r'\(U_{\mathrm{new}},U_{\mathrm{current}},U_{\mathrm{best}}\)',r'\(U_{\mathrm{new}}\)<br>\(U_{\mathrm{current}}\)<br>\(U_{\mathrm{best}}\)')
manual=manual.replace('| ORDER_SPLIT−DIST | ORDER_SPLIT−DIST_SLOT | ORDER_SPLIT−HYBRID | ORDER_SPLIT_D−HYBRID_D |','| ORDER_SPLIT<br>− DIST | ORDER_SPLIT<br>− DIST_SLOT | ORDER_SPLIT<br>− HYBRID | ORDER_SPLIT_D<br>− HYBRID_D |')
manual=re.sub(r'\\\((.*?)\\\)',lambda m:r'\('+m[1].replace('|',r'\vert ')+r'\)',manual,flags=re.S)
names={'manual':'MASKCO_完整模型与项目手册_20261121','script':'MASKCO_20页PPT逐页汇报稿_20261121'}
for kind,text in [('manual',manual),('script',script)]:
    (OUT/(names[kind]+'.md')).write_text(text,encoding='utf-8')

formulas={}
errors=[]
for text in [manual,script]:
    for match in re.finditer(r'\\\((.*?)\\\)|\\\[(.*?)\\\]',text,re.S):
        latex=(match[1] or match[2]).strip()
        if latex in formulas: continue
        try:
            formulas[latex]=to_omml(latex,match[2] is not None)
        except Exception as e: errors.append({'formula':latex,'error':str(e)})
(BASE/'equations.json').write_text(json.dumps(formulas,ensure_ascii=False),encoding='utf-8')
(BASE/'formula_conversion.json').write_text(json.dumps({'count':len(formulas),'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
(BASE/'document_manifest.json').write_text(json.dumps({k:{'md':str(OUT/(v+'.md')),'docx':str(OUT/(v+'.docx'))} for k,v in names.items()},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'formulas':len(formulas),'errors':errors,'characters':{'manual':len(manual),'script':len(script)}},ensure_ascii=False))
if errors: raise RuntimeError('Formula conversion incomplete')
