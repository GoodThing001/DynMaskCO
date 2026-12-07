import json, csv, re, collections
from pathlib import Path
import openpyxl

B=Path(__file__).parent
refs=json.loads((B/'references.json').read_text(encoding='utf-8'))
checks={r['id']:r for r in json.loads((B/'bibliography_verification.json').read_text(encoding='utf-8'))}
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
aliases={'Transportation Research Part E':'TRANSPORTATION RESEARCH PART E-LOGISTICS AND TRANSPORTATION REVIEW','Transportation Research Part B':'TRANSPORTATION RESEARCH PART B-METHODOLOGICAL'}
wb=openpyxl.load_workbook(B/'CAS2025_NCEPU.xlsx',read_only=True,data_only=True)
sheet=wb['期刊汇总']
cas={norm(str(row[1])):{'journal':row[1],'issn':row[3],'category':row[4],'zone':str(row[5]),'top':row[6],'subcategories':row[8],'source_row':i} for i,row in enumerate(sheet.iter_rows(values_only=True),1) if i>1 and row[1]}
jcr={
 'Transportation Research Part B':('Q1 多类别','TRANSPORTATION SCIENCE TECHNOLOGY; OPERATIONS RESEARCH MANAGEMENT SCIENCE; ECONOMICS; TRANSPORTATION; ENGINEERING CIVIL','https://topj.lib.whu.edu.cn/show.asp?cat=ssci&id=4908'),
 'IEEE Transactions on Intelligent Transportation Systems':('Q1','TRANSPORTATION SCIENCE TECHNOLOGY; ENGINEERING CIVIL; ENGINEERING ELECTRICAL ELECTRONIC','https://topj.lib.whu.edu.cn/show.asp?cat=sci&id=6122'),
 'INFORMS Journal on Computing':('Q2 运筹; Q3 计算机跨学科','OPERATIONS RESEARCH MANAGEMENT SCIENCE; COMPUTER SCIENCE INTERDISCIPLINARY APPLICATIONS','https://topj.lib.whu.edu.cn/show.asp?cat=zk&id=3402'),
 'Resources, Conservation and Recycling':('Q1','ENGINEERING ENVIRONMENTAL; ENVIRONMENTAL SCIENCES','https://topj.lib.whu.edu.cn/show.asp?cat=sci&id=6956'),
 'International Journal of Production Economics':('Q1','ENGINEERING INDUSTRIAL; ENGINEERING MANUFACTURING; OPERATIONS RESEARCH MANAGEMENT SCIENCE','https://topj.lib.whu.edu.cn/show.asp?cat=zk&id=5008'),
 'Computers & Industrial Engineering':('Q1','COMPUTER SCIENCE INTERDISCIPLINARY APPLICATIONS; ENGINEERING INDUSTRIAL','https://topj.lib.whu.edu.cn/show.asp?cat=zk&id=5050'),
 'Computers & Operations Research':('Q1 运筹; Q2 工业工程及计算机跨学科','OPERATIONS RESEARCH MANAGEMENT SCIENCE; ENGINEERING INDUSTRIAL; COMPUTER SCIENCE INTERDISCIPLINARY APPLICATIONS','https://topj.lib.whu.edu.cn/show.asp?cat=zk&id=5134'),
 'European Journal of Operational Research':('Q1','OPERATIONS RESEARCH MANAGEMENT SCIENCE','https://topj.lib.whu.edu.cn/searchxk1.asp?xk=329'),
 'Transportation Research Part E':('Q1 多类别','TRANSPORTATION SCIENCE TECHNOLOGY; OPERATIONS RESEARCH MANAGEMENT SCIENCE; ECONOMICS; TRANSPORTATION; ENGINEERING CIVIL','https://topj.lib.whu.edu.cn/show.asp?cat=sci&id=12410'),
 'Expert Systems with Applications':('Q1','COMPUTER SCIENCE ARTIFICIAL INTELLIGENCE; OPERATIONS RESEARCH MANAGEMENT SCIENCE; ENGINEERING ELECTRICAL ELECTRONIC','https://topj.lib.whu.edu.cn/show.asp?cat=zk&id=3237'),
 'International Journal of Production Research':('Q1 运筹类别','OPERATIONS RESEARCH MANAGEMENT SCIENCE','https://topj.lib.whu.edu.cn/show.asp?cat=sci&id=12413')
}
venues=sorted({r['venue'] for r in refs}|{'Expert Systems with Applications','Transportation Research Part B'})
journals=[]
for venue in venues:
    c=cas.get(norm(aliases.get(venue,venue)))
    q=jcr.get(venue)
    journals.append({'venue':venue,'cas_edition':'2025' if c else '未取得可核匹配条目','cas':c,'jcr_label':q[0] if q else '未核验','jcr_category':q[1] if q else '', 'jcr_evidence_year':'页面2024 JIF数据组；不是2026最新认证' if q else '', 'jcr_source':q[2] if q else '', 'cas_source':'https://cce.ncepu.edu.cn/docs/2026-09/0e77800bf2744596a26e43c83acceed0.xlsx' if c else ''})
byvenue={r['venue']:r for r in journals}
for r in refs:
    chk=checks[r['id']]
    if chk['status']=='DOI_METADATA_RECEIVED':
        m=chk['metadata']; r['authors']=' and '.join(a.get('family','')+', '+a.get('given','') for a in m.get('author',[])) or r['authors']
        r['verified_title']=m.get('title',[''])[0]
        r['volume']=m.get('volume','');r['issue']=m.get('issue','');r['pages']=m.get('page',m.get('article-number',''))
        r['metadata_verification']='Crossref DOI与题名核对通过'
        r['crossref_updates']=m.get('update-to',[])
    else:
        r['verified_title']=r['title'];r['metadata_verification']='正式出版页或作者版本人工核对；访问层级见access'
    j=byvenue[r['venue']]
    r['CAS2025']=('大类'+j['cas']['category']+j['cas']['zone']+'区') if j['cas'] else '不适用或未核验'
    r['JCR']=j['jcr_label'];r['JCR_category']=j['jcr_category'];r['ranking_source']=j['cas_source'] or j['jcr_source']
(B/'references_enriched.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2),encoding='utf-8')
(B/'journals.json').write_text(json.dumps(journals,ensure_ascii=False,indent=2),encoding='utf-8')
fields=['id','year','venue','CAS2025','JCR','JCR_category','title','authors','doi','url','theme','access','method','project_use','limitation','metadata_verification','ranking_source']
with (B/'文献证据总表.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(refs)
bib=[]
for r in refs:
    typ='misc' if r['id']=='R41' else 'inproceedings' if r['venue'] in {'ICLR','ICML','NeurIPS','ECAI','CPAIOR'} else 'article'
    fields0={'title':'{'+r['verified_title']+'}','author':r['authors'],'year':r['year'],'journal' if typ=='article' else 'booktitle':r['venue'],'doi':r['doi'],'url':r['url'],'volume':r.get('volume',''),'number':r.get('issue',''),'pages':r.get('pages','')}
    bib.append('@'+typ+'{'+r['id']+',\n'+',\n'.join('  '+k+' = {'+str(v).replace('&',r'\&')+'}' for k,v in fields0.items() if v)+'\n}')
(B/'references.bib').write_text('\n\n'.join(bib)+'\n',encoding='utf-8')
print(json.dumps({'papers':len(refs),'doi_verified':sum(bool(r['doi']) for r in refs),'venues':len(journals),'CAS_matched':sum(bool(j['cas']) for j in journals),'incomplete_authors':[r['id'] for r in refs if not r['authors']],'updates':[(r['id'],r.get('crossref_updates')) for r in refs if r.get('crossref_updates')]},ensure_ascii=True,indent=2))
