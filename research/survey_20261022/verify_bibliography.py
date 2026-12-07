import json, urllib.request, urllib.parse, concurrent.futures, re
from pathlib import Path
from difflib import SequenceMatcher

BASE=Path(__file__).parent
refs=json.loads((BASE/'references.json').read_text(encoding='utf-8'))
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def fetch(r):
    if not r['doi']: return {'id':r['id'],'status':'PRIMARY_WEB_RECORD','url':r['url']}
    try:
        req=urllib.request.Request('https://api.crossref.org/works/'+urllib.parse.quote(r['doi'],safe=''),headers={'User-Agent':'ResearchBibliography/1.0'})
        with urllib.request.urlopen(req,timeout=30) as f: obj=json.load(f)['message']
        title=obj.get('title',[''])[0]
        return {'id':r['id'],'status':'DOI_METADATA_RECEIVED','title_match':SequenceMatcher(None,norm(r['title']),norm(title)).ratio(),'metadata':obj}
    except Exception as e: return {'id':r['id'],'status':'DOI_REQUEST_FAILED','error':str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool: rows=list(pool.map(fetch,refs))
(BASE/'bibliography_verification.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'total':len(rows),'statuses':{s:sum(r['status']==s for r in rows) for s in set(r['status'] for r in rows)},'title_mismatch':[{k:v for k,v in r.items() if k!='metadata'} for r in rows if r.get('title_match',1)<.8],'failed':[r for r in rows if r['status']=='DOI_REQUEST_FAILED']},ensure_ascii=True,indent=2))
