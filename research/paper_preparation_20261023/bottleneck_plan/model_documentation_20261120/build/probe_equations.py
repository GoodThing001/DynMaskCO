from pathlib import Path
import re,sys,json
from lxml import etree
p=Path(__file__).resolve().parent
sys.path.insert(0,str(p/'vendor'))
from math_conversion import to_omml
a={};errors=[]
for f in p.glob('*.md'):
 for m in re.finditer(r'\\\((.*?)\\\)|\\\[(.*?)\\\]',f.read_text(encoding='utf-8-sig'),re.S):
  latex=(m[1] or m[2]).strip()
  try:
   a[latex]=to_omml(latex,m[2] is not None)
  except Exception as e:errors.append({'source':f.name,'formula':latex,'error':str(e)})
(p/'equations_probe.json').write_text(json.dumps(a,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'count':len(a),'errors':errors},ensure_ascii=False,indent=2))
