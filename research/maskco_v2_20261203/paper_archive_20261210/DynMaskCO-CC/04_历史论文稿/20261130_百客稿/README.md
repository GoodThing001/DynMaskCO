# 静态冷链论文整合稿

交付日期：2026-12-01。方法冻结日期：2026-11-30。

论文定位为百客静态冷链的掩码路线重构与经济分车方法。主贡献为跨车顺序搜索与经济动态规划分车组合，使用冻结 ORDER_SPLIT 和 f0_r0。核心同期四臂、增强 ALNS、原十二外部方法、冷链情景、小规模精确解、学习诊断和规模边界已整合。

## 文件

- [中文项目完整说明](</D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/project_guide_zh_20261202/README.md>)：36 页，29 幅图、38 张表，另提供可编辑 Word、PDF、Markdown 与配套图表数据。
- `MaskCO_CIE_Manuscript.pdf`：33 页英文匿名稿，包含正文、附录、参考文献、7 张图和 11 张表。
- `MaskCO_CIE_Overleaf.zip`：可直接导入的 LaTeX 工程，以 `main.tex` 为主文件，使用 pdfLaTeX。
- `Figure_data_and_code.zip`：复现数据、当前绘图和制表脚本、矢量图以及证据索引，保留 `overleaf/` 与 `reproducibility/` 同级结构。
- `overleaf/submission/graphical_abstract.pdf` 与 `highlights.txt`：图文摘要和四条 Highlights。
- `METHOD_FREEZE.md`：任务、权重、方法与后续工作范围。
- `reproducibility/EVIDENCE_MAP.md`：每组论文证据对应的数据批次。

## 论文结论

同核同期四臂中，Split 组合在学习和距离引导下分别提高 60.76、56.78 U，两项主比较的校正区间均为正。独立增强 ALNS 比较提高 40.25 U。本批完整框架学习增量为 33.92 U，主要来自 XTW；跨来源、跨检查点稳定性以及正向交互仍有明确边界。原十二外部方法结果保留原批次身份。

## 当前状态

正文编译、参考文献和交叉引用检查通过；所有页面已检查，附录图表与参考文献分开。七个新增表格由归档 CSV 生成；原 1,248 个端点的图表数值复算通过。Overleaf 压缩包在独立目录解包编译验证。

当前为可供作者审阅的匿名整合稿。作者顺序、单位、通讯信息、资助、利益冲突及其他投稿声明仍须由作者填写与审定。标题页模板不参与匿名正文编译。期刊提交当日要求及材料公开范围须在正式提交前确认。
