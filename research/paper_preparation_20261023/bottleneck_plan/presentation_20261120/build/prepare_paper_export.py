from pathlib import Path

b=Path(__file__).resolve().parent
embed=(b/'embed_visual_chart_data.py').read_text(encoding='utf-8')
embed=embed.replace('candidate_visual','candidate_paper').replace('chart_data_visual','chart_data_paper')
(b/'embed_paper_chart_data.py').write_text(embed,encoding='utf-8')
finalize=(b/'finalize_visual.mjs').read_text(encoding='utf-8')
finalize=finalize.replace('candidate_visual','candidate_paper').replace('slide_manifest_visual','slide_manifest_paper').replace('final_visual.validation','final_paper.validation')
finalize=finalize.replace('MASKCO_静态冷链研究完整汇报_图解版_20261120.pptx','MASKCO_静态冷链多车配送优化_模型与实验汇报_20261120.pptx')
(b/'finalize_paper.mjs').write_text(finalize,encoding='utf-8')
print('paper export scripts ready')
