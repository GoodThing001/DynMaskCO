# MASKCO 静态冷链物流项目完整说明

2026 年 12 月 2 日版。36 页中文说明，29 幅图、38 张表，涵盖研究目标、数学模型、物理经济参数、掩码重构、跨车顺序与经济分车、数据来源、实验设计、完整方法比较、核心消融、冷链情景、学习诊断、精确小规模、规模边界与复现入口。

## 阅读文件

- `MASKCO_项目完整说明_20261202.docx`：可编辑 Word，原生表格与嵌入图。
- `MASKCO_项目完整说明_20261202.pdf`：由同一 Word 文档导出的固定版式阅读版。
- `MASKCO_项目完整说明_20261202.md`：与 Word 同源生成的文本。
- `MASKCO_中文项目说明与图表包_20261202.zip`：正文、图表、绘图数据和构建程序。

## 图表与来源

`figures/` 包含 29 幅图，每幅提供 PNG、PDF 和 SVG。算法示意、参数计算曲线和实验结果图在图注中分别说明。`figure_catalog.json` 给出来源；`case_labels.csv` 对应 26 案例消融热图的简写标签。图号以正文出现顺序为准；实际路线与费用分解的文件名前缀不等于正文图号。

`data/` 保存本说明使用的 18 件归档数据与配置副本，来源见 `data/source_map.json`。这些文件用于生成已有结果的图表，不启动新实验。原始实验结果与实现仍位于既有项目目录。精确子问题证书随数据保留。

## 构建

在本目录运行：

```powershell
python -B build_figures.py
python -B build_document.py
```

绘图使用 NumPy、pandas 和 Matplotlib；Word 使用 python-docx、lxml 及本机 Office 的 MathML 转换器，数学公式为原生可编辑 Word 公式。图中中文字体为 Microsoft YaHei，正文中文为宋体、标题为黑体，拉丁文字为 Times New Roman。文档构建程序的项目来源链接以本目录位于原项目中的位置解析。

有 Microsoft Word 的 Windows 环境可导出相同版式的 PDF：

```powershell
./export_pdf.ps1 -DocumentPath ./MASKCO_项目完整说明_20261202.docx
```

PDF 页面图保存在 `review/`，属于内部版面检查材料。阅读文件与图表包不包含这些页面图。

## 研究身份

方法冻结为 MaskCO–OrderSplit（ORDER_SPLIT），主检查点 f0_r0、根种子 2000、1,440 更新。完整方法的固定外部面板优势与 Split 组合的同预算贡献是主要结论；学习的来源和检查点差异、零车辆启用费的经济口径，以及大规模前向开销构成适用边界。对应英文论文为相邻 `manuscript_cie_20261130/` 目录中的 33 页整合稿。
