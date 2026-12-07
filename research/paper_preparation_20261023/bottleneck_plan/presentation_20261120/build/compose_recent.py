from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

b=Path(__file__).resolve().parent
ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
template=Path(r'C:\Users\mmc\OneDrive\桌面\FAD_FMN\汇报\汇报模板.pptx')
with ZipFile(template) as zin, ZipFile(b/'template_preserved.pptx','w') as zout:
    for e in zin.infolist():
        data=zin.read(e.filename)
        if e.filename in ['ppt/slides/slide1.xml','ppt/slides/slide2.xml','ppt/slides/slide3.xml']:
            root=ET.fromstring(data); tree=root.find('p:cSld/p:spTree',ns)
            for child in list(tree):
                if child.tag.rsplit('}',1)[-1] in ('nvGrpSpPr','grpSpPr'): continue
                txt=''.join(child.itertext())
                cnv=child.find('.//p:cNvPr',ns)
                name=cnv.get('name','') if cnv is not None else ''
                keep=('深蓝页边框' in name or name=='标题框')
                if e.filename.endswith('slide1.xml'):
                    keep=child.find('.//a:t',ns) is None and child.tag.endswith('}sp')
                if not keep: tree.remove(child)
            data=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        zout.writestr(e,data)

s=(b/'build_academic_deck.mjs').read_text(encoding='utf-8')
for name in ['academic_frameworks','academic_details','academic_results','paper_visuals']:
    s=s.replace("'./"+name+".mjs'","'./"+name+"_blue.mjs'")
s=s.replace("import fs from 'node:fs/promises';","import fs from 'node:fs/promises';\nimport {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from './recent5_visuals.mjs';")
s=s.replace("const REF='C:/Users/mmc/OneDrive/桌面/FAD_FMN/汇报/汇报模板.pptx';","const REF=DIR+'/build/template_preserved.pptx';")
s=s.replace('P.slides.delete([0,1,2]);','const coverCopy=P.slides.getItem(0).copy();\nconst bodyCopy=P.slides.getItem(1).copy();\nP.slides.delete([0,1,2]);')
start=s.index('const C=');end=s.index('const chartOwners',start)
s=s[:start]+"const C={navy:'#293E52',blue:'#1C649A',cyan:'#90B8D5',teal:'#477FA8',orange:'#8CAFC9',red:'#293E52',ink:'#263645',gray:'#687887',light:'#F3F6F8',pale:'#E7F0F6',line:'#CFDCE6',white:'#FFFFFF'};\nconst FONT='华文楷体', NUM='Times New Roman';\n"+s[end:]
s=s.replace("const refText=", "const recent=BASE+'/recent5_20261120/results/benchmark01/RESULTS.md';\nconst recentData=JSON.parse(await fs.readFile(BASE+'/recent5_20261120/results/benchmark01/recent_summary.json','utf8'));\nconst recentSources=JSON.parse(await fs.readFile(DIR+'/build/recent5_sources.json','utf8'));\nconst refText=")
start=s.index('function add(');end=s.index('function note(',start)
s=s[:start]+'''function add(title,conclusion='',sources=[],small=''){
 const s=P.slides.addCopy(bodyCopy);
 text(s,title.replaceAll('｜','：'),42,30,1170,42,32,C.navy,true);
 const n=P.slides.items.length;
 if(conclusion)text(s,conclusion,60,642,1155,37,23,C.navy,false);
 if(small)text(s,small,65,607,1140,28,17,C.gray);
 text(s,String(n).padStart(2,'0'),1175,678,50,18,14,C.navy,false,'right',NUM);
 s.speakerNotes.text=sources.map(x=>'来源：'+x).join('\\n');
 slideList.push({number:n,title,sources});return s;
}
'''+s[end:]
s=s.replace("t.borders.assign({fill:C.white,width:0,style:'solid'});", "t.borders.assign({fill:'#BACBD8',width:0.6,style:'solid'});")
s=s.replace("shape(s,x,y,w,1.5,C.navy);shape(s,x,y+h/rows.length,w,1,C.navy);shape(s,x,y+h,w,1.5,C.navy);",'')
s=s.replace("cell.fill=highlight.includes(r)?C.pale:C.white;", "cell.fill=r===0?C.navy:highlight.includes(r)?'#D5E5F0':r%2===0?'#EDF2F6':C.white;")
s=s.replace("color:r===0?C.navy:C.ink", "color:r===0?C.white:C.ink")
start=s.index('// Model report cover.');end=s.index('// 3. Task.',start)
s=s[:start]+'''// Report cover using the supplied master and frame.
{
 const a=P.slides.addCopy(coverCopy);
 text(a,'基于 MASKCO 掩码重构与经济分车的',85,195,1110,85,47,C.navy,true,'center');
 text(a,'静态冷链多车配送优化',85,285,1110,85,57,C.navy,true,'center');
 text(a,'模型设计与实验结果',150,432,980,48,32,C.navy,false,'center');
 text(a,'2026年11月20日',150,530,980,42,27,C.navy,false,'center');
 a.speakerNotes.text='主方法：锁版ORDER_SPLIT。'+recent;
 slideList.push({number:1,title:'基于MASKCO掩码重构与经济分车的静态冷链多车配送优化'});
}
'''+s[end:]
start=s.index(" s.images.add({blob:new Uint8Array(await fs.readFile(ROOT+'/MASKCO_code/overview.jpg'))")
end=s.index(' table(s,',start)
s=s[:start]+''' const stages=[['完整教师解','路由邻接 Y'],['遮蔽组合结构','残缺解 + MASK'],['掩码生成模型','Transformer'],['恢复与搜索','邻接预测 → 候选解']];
 const boxes=stages.map((v,i)=>{
  const x=78+i*300;
  const a=shape(s,x,164,263,143,i===2?C.pale:C.light,C.blue,'roundRect');
  text(s,v[0],x+10,180,243,42,29,C.navy,true,'center');
  text(s,v[1],x+10,237,243,43,24,C.blue,false,'center');return a;
 });
 for(let i=0;i<3;i++){const a=s.shapes.connect(boxes[i],boxes[i+1],{kind:'straight',line:{fill:C.blue,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});a.bringToFront();}
 text(s,'训练：从残缺结构恢复教师邻接     ·     推理：反复遮蔽与重构，搜索更优解',80,352,1120,45,27,C.navy,false,'center');
'''+s[end:]
s=s.replace('图为作者原始框架','机制示意依据作者论文重绘')
s=s.replace('红色菱形为仓库','深蓝菱形为仓库')
start=s.index('// 10. Protocol.');end=s.index('// 11. Comparator architecture.',start)
s=s[:start]+'''// Evaluation protocol.
{
 const a=add('实验协议｜近期六法与历史十三法分别报告','各批次均从共同初解出发，使用严格冷链评价器复算终点',[recent,main]);
 table(a,[['实验批次','案例与种子','方法数','终点 / 路线复算'],
 ['近期对比：主面板','27例 × 3种子','6','486 个终点'],
 ['近期对比：含低重叠','30个不同案例 × 3种子','6','540 / 12,239'],
 ['历史主面板','27例 × 3种子','13','1,053 / 30,899']],65,119,1140,244,[310,350,130,350],24,[2]);
 const b1=shape(a,75,417,324,117,C.pale,C.blue,'roundRect');
 const b2=shape(a,478,417,324,117,C.pale,C.blue,'roundRect');
 const b3=shape(a,881,417,324,117,C.pale,C.blue,'roundRect');
 text(a,'共同输入与初解',90,436,294,65,28,C.navy,true,'center');
 text(a,'单物理核 · 在线60秒',493,436,294,65,27,C.navy,true,'center');
 text(a,'独立复算 · 几何汇总',896,436,294,65,27,C.navy,true,'center');
 for(const [x,y] of [[b1,b2],[b2,b3]]){const e=a.shapes.connect(x,y,{kind:'straight',line:{fill:C.blue,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});e.bringToFront();}
 text(a,'主面板与低重叠面板共享 7 个 XTW 案例；合计按不同案例去重。',75,570,1120,38,23,C.gray);
 note(a,'27主例+低重叠新增3例=30不同案例。主面板486终点；低重叠180终点与主面板共享126，去重总计540。原始结果按种子平均、来源内几何等权，再三来源等权。');
}
{
 const a=add('计算口径｜模型就绪后的在线搜索为共同预算','60 秒包括在线神经前向与搜索；准备计时、离线权重来源分别列示',[recent]);
 drawCostProtocol(a,ctx);
}
'''+s[end:]
s=s.replace("'对比方法｜不同搜索机制接入同一冷链任务'", "'历史对照｜不同搜索机制接入同一冷链任务'")
s=s.replace("'七项外部参比与六项内部方法共同组成完整 13 项阵容'", "'历史批次包含七项外部参比与六项内部方法，用于机制与同目标强基线比较'")
start=s.index('// 12. Matched neural attribution.')
new='''// Concurrent recent baselines.
{
 const a=add('近期主结果｜六法在三来源的净效益对比','锁版 MASKCO 在三个来源均列第 1；PyVRP-HGS 为本轮最接近的对照',[recent,DIR+'/build/recent5_sources.json']);
 const keys=['PDPCDPG-D100','XTW-p100','GH-p100'];
 const vals=m=>keys.map(k=>recentData.panels[k].scores[m].toFixed(2));
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','丹麦 / U','XTW / U','GH / U'],
 ['MASKCO（本文）','—','—',...vals('ORDER_SPLIT')],
 ...recentSources.methods.map(m=>[m.method,m.venue_short+' ('+m.publication_year+')',m.grade_display,...vals(m.method==='PyVRP-HGS'?'PyVRP':m.method)])],65,126,1140,350,[205,245,180,170,170,170],21,[1]);
 text(a,'会议：CCF 2026第七版；期刊：中科院2025大类。IJOC为计算机科学3区*。',70,513,1120,35,22,C.gray);
 text(a,'*依据公开逐刊分区页；官方分区原表未直核。TMLR分区尚未核实。',70,560,1120,34,21,C.gray);
 note(a,JSON.stringify(recentSources));
}
{
 const a=add('近期主结果｜五项近期方法的分来源配对差','三来源各自均优于五项近期对照，差值使用同批终点计算',[recent]);
 drawRecentDelta(a,ctx);
}
{
 const a=add('近期主结果｜来源等权差值与几何整簇区间','相对 PyVRP-HGS：+2,661.58 U；主面板 17/20 个几何获胜',[recent]);
 drawRecentCI(a,ctx);
}
{
 const a=add('扩展汇总｜近期六法与历史参比的十八法名次','三个主来源为第 1/18，低重叠 XTW 为第 2/18；这是分批汇总名次',[recent,main,low]);
 drawExtendedRank(a,ctx);
}
{
 const a=add('低重叠复核｜同期六法领先，分批汇总位列第二','低重叠十例上，相对同期 PyVRP 高 2,057.24 U；6/10 个几何获胜',[recent,low]);
 const p=Object.values(recentData.panels)[3];
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','低重叠净效益 / U','同期名次'],
 ['MASKCO（本文）','—','—',p.scores.ORDER_SPLIT.toFixed(2),'1'],
 ...recentSources.methods.map(m=>{const k=m.method==='PyVRP-HGS'?'PyVRP':m.method;return [m.method,m.venue_short+' ('+m.publication_year+')',m.grade_display,p.scores[k].toFixed(2),String(p.ranks_recent[k])];})],65,120,1140,350,[205,275,200,260,100],21,[1]);
 text(a,'相对历史同规则距离版：−11.29 U（跨批）。历史同期热图消融：+3.42 U。',72,515,1120,39,24,C.navy);
 text(a,'低重叠面板：7 个复用案例 + 3 个替换案例；每例至多 8/100 个历史客户位置。',72,563,1120,39,22,C.gray);
 note(a,'跨批差值不能替代历史同期热图消融。名次与均值来自recent_summary.json。期刊会议等级口径同近期主结果表。');
}
'''
s=s[:start]+new+s[start:]
s=s.replace("'主结果：发表载体、等级与三来源净效益'", "'历史同期十三法：发表载体、等级与三来源净效益'")
s=s.replace("'主结果｜13 项方法在三来源的排名热力图'", "'历史同期十三法｜三来源排名热力图'")
s=s.replace("'分来源结果｜'+label", "'历史同期结果｜'+label")
s=s.replace("'稳健性｜低重叠 XTW 仍排名第一，热图增量缩小'", "'历史同期消融｜低重叠 XTW 的热图增量缩小'")
s=s.replace("'低重叠复核保留完整方法的排名优势，热图增量为 +3.42 U'", "'历史十三法中完整方法列第 1；同期热图增量为 +3.42 U'")
s=s.replace("'稳健性｜热图的配对增量随来源与搜索种子变化'", "'历史同期消融｜热图增量随来源与搜索种子变化'")
start=s.index('// Evidence scope.');end=s.index('// Method bibliography.',start)
s=s[:start]+'''// Interpretation of the evaluated implementations.
{
 const a=add('结果讨论｜完整方法性能与神经信息贡献分开解释','近期对比回答冷链实现的整体性能，历史同规则消融回答热图的独立增量',[recent,main,low]);
 table(a,[['维度','结果与解释'],
 ['完整方法','近期六法三来源均第1；相对PyVRP +2,661.58 U，17/20几何获胜'],
 ['热图贡献','历史同期：丹麦 −0.95 U，XTW +29.35 U，GH +30.22 U'],
 ['低重叠','同期六法第1；十八法分批汇总第2；历史同期热图 +3.42 U'],
 ['权重条件','MASKCO使用冷链适配权重；近期四个神经对照用作者公开权重直接迁移'],
 ['PyVRP接入','内层使用品质损失下界代理；候选以完整非线性冷链净效益回评'],
 ['计算条件','同物理核、模型就绪后60秒；搜索前准备与离线训练不计入在线预算']],65,117,1140,441,[180,960],23);
 text(a,'结果对应已测数据映射、检查点和实现。热图增量采用同期配对消融，分批名次单列。',70,583,1120,30,21,C.gray);
}
{
 const a=add('研究结论｜掩码重构与经济分车提升静态冷链配送净效益','冻结预测模型参与重插与跨车顺序搜索，经济分车按严格冷链净效益选择车队',[recent,main,low]);
 stat(a,'3 / 3','主来源同期六法第 1',75,121,340,C.navy);
 stat(a,'+2,661.58 U','对近期最强对照 PyVRP',470,121,340,C.blue);
 stat(a,'17 / 20','主面板胜出几何',865,121,340,C.navy);
 table(a,[['研究问题','实验结论'],
 ['方法整体性能','近期五项对照均被超过；跨来源等权差值的描述区间均为正'],
 ['学习信息作用','真实热图随残缺路线变化，约61%–72%普通重插时段选用神经排序'],
 ['结构与定价协同','候选顺序搜索与品质—里程—制冷联合分车共同优化车队净效益'],
 ['适用范围','热图增量随来源变化；低重叠复核中同规则收益较小']],65,356,1140,248,[250,890],25);
}
// Recent baseline bibliography.
{
 const a=add('参考文献｜近期五项对比方法','正式论文版本与年份对应本轮实验登记；分区与会议等级注明目录年份',[DIR+'/build/recent5_sources.json']);
 table(a,[['方法','作者与正式题名','发表载体'],...recentSources.methods.map(m=>[m.method,m.short_citation+'. '+m.title,m.venue_short+', '+m.publication_year])],65,118,1140,470,[180,700,260],21);
 note(a,JSON.stringify(recentSources));
}
'''+s[end:]
s=s.replace('render_academic','render_recent_v2').replace('slide_manifest_academic','slide_manifest_recent').replace('candidate_academic.pptx','candidate_recent_v2.pptx')
(b/'build_recent_deck.mjs').write_text(s,encoding='utf-8')
for old,new in [('embed_academic_chart_data.py','embed_recent_chart_data.py'),('finalize_academic.mjs','finalize_recent.mjs'),('prepare_academic_package.py','prepare_recent_package.py')]:
    t=(b/old).read_text(encoding='utf-8').replace('academic','recent').replace('candidate_recent','candidate_recent_v2').replace('chart_data_recent_ready','chart_data_recent_v2_ready').replace('final_recent_ready','final_recent_v2_ready').replace('MASKCO_静态冷链多车配送优化_学术汇报_20261120.pptx','MASKCO_静态冷链模型汇报_蓝色原模板_20261120.pptx').replace('Prepared 35-slide','Prepared updated')
    (b/new).write_text(t,encoding='utf-8')
print('Preserved template and created updated builder')
