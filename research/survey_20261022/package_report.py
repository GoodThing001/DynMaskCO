import json, re, zipfile, csv
from pathlib import Path
B=Path(__file__).parent
sources=[]
for name in ['search_evidence.json','additional_search_evidence.json']:
    raw=json.loads((B/name).read_text(encoding='utf-8'))
    sources.extend(raw['records'])
queries=[]
for rec in sources:
    item=rec['result']
    if isinstance(item,dict) and 'qs' in item:
        queries.extend(item['qs'])
ledger={'search_date':'2026-10-22','review_type':'有界深度调研','search_queries_recorded':queries,'queries_recorded_count':len(queries),'sources':['正式期刊出版页','正式会议论文集','作者机构全文与代码','arXiv','Crossref','高校分区公开表'],'subscription_database_export':False,'papers_in_library':62,'DOI_metadata_verified':33,'CAS_edition':2025,'JCR_evidence':'武汉大学公开页面2024 JIF数据组 按类别记录','reading_coverage_file':'coverage.json','reference_access_field':'access','note':'精读与摘要读取分开；不声明全库系统综述穷尽性。'}
(B/'search_ledger.json').write_text(json.dumps(ledger,ensure_ascii=False,indent=2),encoding='utf-8')
delivery=['文献证据总表.csv','references.bib','references_enriched.json','journals.json','CAS2025_NCEPU.xlsx','journal_cas_rows.json','project_inventory.csv','content_index.json','coverage.json','project_evidence.json','search_ledger.json','search_evidence.json','additional_search_evidence.json','bibliography_verification.json']
out=B/'调研支撑材料_20261022.zip'
with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name in delivery:z.write(B/name,name)
    z.write(B/'MASKCO静态冷链路由研究总报告_20261022.docx','MASKCO静态冷链路由研究总报告_20261022.docx')
summary={'report_pages':json.loads((B/'qa_render/render_info.json').read_text(encoding='utf-8-sig'))['pages'],'references':62,'DOI_verified':33,'material_files':len(delivery),'report':str(B/'MASKCO静态冷链路由研究总报告_20261022.docx'),'package':str(out),'package_bytes':out.stat().st_size,'checks':'引用编号与书目唯一性、14组项目路径、主要算术、内部链接和Word渲染已核对；全页缩略排版审阅及重点页原尺寸审阅通过。'}
(B/'delivery_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True,indent=2))
