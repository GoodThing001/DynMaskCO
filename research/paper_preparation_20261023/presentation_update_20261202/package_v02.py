from pathlib import Path
import json
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'versions/v02'
shutil.copy2(OUT / 'pages/deck.pdf', OUT / 'MASKCO_静态冷链完整汇报_20261203_v02.pdf')

data = OUT / 'data'
data.mkdir(exist_ok=True)
for name in ('supplementary_data.json', 'additional_content.json', 'chart_sources.json'):
    shutil.copy2(ROOT / 'build' / name, data / name)
for source in (ROOT / 'evidence/classic_source').glob('*.csv'):
    shutil.copy2(source, data / source.name)
shutil.copy2(ROOT / 'evidence/classic_source/source_map.json', data / 'source_map.json')

paper_sources = OUT / 'paper_sources'
paper_sources.mkdir(exist_ok=True)
for group in ('papers_am_cada_mvmoe', 'papers_car_rrnco_ccf'):
    target = paper_sources / group
    target.mkdir(exist_ok=True)
    for name in ('methods.json', 'figure_sources.json', 'ccf_verification.md'):
        source = ROOT / 'evidence' / group / name
        if source.exists():
            shutil.copy2(source, target / name)

source_doc = OUT / 'MASKCO_来源说明_20261203_v02.md'
text = source_doc.read_text(encoding='utf-8')
text = text.replace('## 五篇论文与 CCF\n\n# 五篇对比论文的 CCF 目录核对', '## 五篇论文与 CCF')
text = text.replace('`../papers_am_cada_mvmoe/evidence.md`', '`paper_sources/papers_am_cada_mvmoe/methods.json`')
text = text.replace('完整派生表及精确来源映射见 evidence/classic_source/source_map.json；补充实验展示表由 prepare_data.py 读取已冻结表格。',
                    '随包派生表及精确来源映射见 data/source_map.json；补充实验展示数据见 data/supplementary_data.json。原始结果路径保留在逐页备注与来源映射中。')
source_doc.write_text(text, encoding='utf-8')

readme = '''# MASKCO 静态冷链完整汇报 v02

2026 年 12 月 3 日。55 页，适用于完整项目汇报及分章节讨论。

## 文件

- `MASKCO_静态冷链完整汇报_20261203_v02.pptx`：可编辑汇报稿，每页附讲稿或来源备注。新增表格与统计图为 PowerPoint 原生对象；论文框架图保留原图。
- `MASKCO_静态冷链完整汇报_20261203_v02.pdf`：55 页阅读与投屏版。
- `MASKCO_逐页讲稿与来源_20261203_v02.md`：完整逐页讲稿及原始结果位置。
- `MASKCO_来源说明_20261203_v02.md`：实验来源、论文正式记录与 CCF 目录依据。
- `data/`：展示数据、经典任务派生表及原始结果映射。
- `paper_sources/`：五篇论文的元信息、原图页码与来源记录。

## 内容导航

| 页码 | 内容 |
|---|---|
| 1–9 | 静态冷链目标、约束、模型与搜索框架 |
| 10–20 | 原统一前瞻批次的对比、开发消融、经济分析与学习增量 |
| 21–26 | 后续证据总览、同期四臂、机制分解与增强 ALNS |
| 27–31 | 九情景重规划、固定状态诊断、检查点与预算诊断 |
| 32–34 | 小规模精确解与 50–500 客户规模测试 |
| 35–40 | 经典 CVRP、VRPTW 与 STD_NORM |
| 41–45 | Solomon 冷链、相关消融、数据来源与基线身份 |
| 46–47 | 数据来源端算法与相关冷链研究 |
| 48–52 | AM、CaDA、CaR、MVMoE、RRNCO 各一页 |
| 53–55 | 本方法差异、创新依据与适用范围 |

## 汇报组织

完整汇报按页序展开。时间较紧时，可重点使用第 1、3–4、7–8、10–12、20–23、26–28、32–33、35–42、48–55 页，其余页面用于解释机制或回答问题。

原统一前瞻批次与后续同期四臂分别介绍。冷链收益以 U 表示；CVRP 报距离 Gap；VRPTW 分开报告车辆数与距离。来源端方法的原文机制与本项目统一复评结果按各自证据呈现。标准任务学习增量、检查点波动与大规模结果集中用于说明适用范围。

当前方法为冻结的 ORDER_SPLIT、f0_r0、seed 2000、1440 更新。桌面 2026 年 11 月 21 日原稿与原论文文件保留。
'''
(OUT / 'README.md').write_text(readme, encoding='utf-8')

package = OUT / 'MASKCO_完整汇报交付包_20261203_v02.zip'
files = [p for p in OUT.iterdir() if p.is_file() and p.suffix in {'.pptx', '.pdf', '.md'}]
files += [p for directory in (data, paper_sources) for p in directory.rglob('*') if p.is_file()]
with ZipFile(package, 'w', compression=ZIP_DEFLATED) as archive:
    for source in sorted(files):
        archive.write(source, source.relative_to(OUT))
print(json.dumps({'folder': str(OUT), 'package': str(package), 'files': len(files), 'bytes': package.stat().st_size}, ensure_ascii=False))
