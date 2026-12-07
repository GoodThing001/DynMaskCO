import json
from pathlib import Path
B=Path(__file__).parent;p=B/'report_content.json';chs=json.loads(p.read_text(encoding='utf-8'))
for c in chs:
    if c['title'].startswith('四 '):
        c['blocks'].append({'sub':'作者来源与适配可复现性'})
        c['blocks'].append({'p':'既有作者机制核对记录显示，固定作者commit的93个共有文件中87个原字节相同，6处存在既有兼容差异。当前16层与6层完整骨干也不等于作者512维、qk_norm和Muon等完整配置。后续论文应分别列出来源固定信息、已存在差异和当前扩展实现，避免将固定本地快照称为完全未修改的作者发布版本。该结论引用既有静态核对，未在本轮重新展开全部作者文件。[E05]'})
    if c['title'].startswith('九 '):
        idx=next(i for i,b in enumerate(c['blocks']) if b.get('sub')=='最小因果实验矩阵')
        c['blocks'][idx:idx]=[{'sub':'十方法清单的实际职责'},{'table':{'headers':['方法','当前可核身份','后续应解决的事项'],'rows':[
            ['ALNS','完整目标固定框架适配','充分的算子与调参证据'],
            ['VNS','项目自编随机邻域及GVNS工程分支','文献机制与强基线资格'],
            ['OR-Tools','距离目标控制','完整目标对齐前保持控制身份'],
            ['PyVRP','距离目标控制','完整品质及费用适配前保持控制身份'],
            ['Attention Model','原生网络与同目标开发适配','训练充分性 原rollout baseline身份'],
            ['POMO','原生多起点与同目标开发适配','多起点和首动作语义及训练验收'],
            ['DeepACO','原生GNN与ACO开发适配','完整有向边更新与同目标训练'],
            ['RouteFinder','多任务网络开发适配','退化解释 属性与奖励训练'],
            ['CaDA','约束提示与双注意力开发适配','掩码 多起点及单客户退化核对'],
            ['CaR','构造与改进框架的本地包装','确认联合训练与refine是否完整保留']
        ]}},{'p':'表内依据是methods.json、当前包装接口和已有开发记录，不把较新目录名称当作完成证明。六种神经方法与MASKCO基础适配、拟提出方法分开计数；十项清单不等于十项均有正式比较资格。[E11]'}]
        c['blocks'].append({'sub':'计算规模的前置估算'})
        c['blocks'].append({'p':'若未来仍采用原冻结主协议的4个核心方法、47例、10个独立重复、8个不同测试条件，则求解项为4×47×10×8=15,040；每项60秒，串行求解预算约250.67小时，不含训练、加载和缺失项处理。其中两种神经方法需要2×4折×10重复=80份独立训练模型。该数值只是原合同的算术展开，尚未成为新的运行授权或预算预留。研究问题修订后应重新冻结实际矩阵。'})
        c['blocks'].append({'p':'已失败的条件性repeat01则原计划为4折×3训练重复=12模型；47例×3搜索种子×5个臂=705求解，5臂是3份基础权重加ALNS与VNS各一次。经典结果不能为了匹配3份权重而复制成3个独立重复。两种面板的目的、预算和推断身份不同。'})
p.write_text(json.dumps(chs,ensure_ascii=False,indent=2),encoding='utf-8')
print('Final content completed')
