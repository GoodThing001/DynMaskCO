"""Acquire the preregistered official XTW source files once."""
import datetime as dt
import json
from pathlib import Path
import re
import time
import traceback
import urllib.request

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'tail_labelled_geometry_confirmation_20261111/source_file_review01/originals'

def main():
    start=time.perf_counter()
    original=(OLD/'xtw_official_instances.html').read_text(encoding='utf-8')
    matches=re.findall(r'<a href="([^"]+/download/instance/\d+)"[^>]*>\s*(XTW-n\d+)\s*</a>',original)
    selected=sorted({name:url for url,name in matches if 101<int(name.split('n')[-1])<201}.items(),key=lambda a:int(a[0].split('n')[-1]))[:10]
    if len(selected)!=10: raise ValueError('exactly ten preregistered sources required')
    selected=[dict(name=name,url='https://galgos.inf.puc-rio.br'+url,source_dimension=int(name.split('n')[-1])) for name,url in selected]
    with (HERE/'source_selection.json').open('x',encoding='utf-8') as f:
        json.dump(dict(rule='first ten XTW dimensions greater than101 and less than201, ascending; exclude exposed n101',selected=selected,utc=dt.datetime.now(dt.timezone.utc).isoformat()),f,indent=2)
    (HERE/'originals').mkdir(exist_ok=False)
    records=[]
    try:
        for row in selected:
            request=urllib.request.Request(row['url'],headers={'User-Agent':'MASKCO research source verification'})
            with urllib.request.urlopen(request,timeout=40) as response:
                raw=response.read(2_000_000)
            text=raw.decode('utf-8')
            if 'NODE_COORD_SECTION' not in text or row['name'] not in text:raise ValueError('official response is not the expected instance')
            (HERE/'originals'/(row['name']+'.vrp')).write_bytes(raw)
            records.append(dict(**row,bytes=len(raw)))
        for name in ('xtw_generation.pdf','xtw_terms.html'):
            (HERE/'originals'/name).write_bytes((OLD/name).read_bytes())
        status='PASS'
        error=None
    except BaseException:
        status='FAILED';error=traceback.format_exc()
        raise
    finally:
        (HERE/'source_acquisition.json').write_text(json.dumps(dict(status=status,error=error,records=records,elapsed_s=time.perf_counter()-start),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=status,sources=[r['name'] for r in records],seconds=time.perf_counter()-start)))

if __name__=='__main__':main()
