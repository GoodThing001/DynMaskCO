import os, csv, json, ast, re, subprocess
from pathlib import Path
from collections import Counter

ROOT=Path(r'\\?\D:\PyCharm_\MASKCO-Main')
OUT=Path(__file__).parent
SKIP={'.git','.idea','__pycache__','.pytest_cache','node_modules','.venv','venv'}
TEXT={'.py','.md','.txt','.json','.yaml','.yml','.toml','.bib','.rst','.tex','.csv','.sh','.ps1'}
rows=[]; summaries=[]; counts=Counter(); cats=Counter()
listing=subprocess.run(['rg','--files','--hidden','--no-ignore','-g','!.git/**','-g','!**/__pycache__/**','-g','!**/.git/**','-g','!**/node_modules/**'],cwd=str(ROOT),capture_output=True,text=True,encoding='utf-8',check=True).stdout.splitlines()
print('Census paths: '+str(len(listing)),flush=True)
for rel0 in listing:
        p=ROOT/rel0; rel=p.relative_to(ROOT).as_posix(); name=p.name
        if rel.startswith('research/survey_20261022/'):
            continue
        parts=p.relative_to(ROOT).parts
        low=rel.lower()
        if any(s in low for s in ['credential','private/','.env','secret','id_rsa','known_hosts']):
            cat='restricted_metadata_only'
        elif any(s in low for s in ['/models/','/upstream/','/maskco_code/']) or parts[0]=='MASKCO_code':
            cat='third_party'
        elif any(s in low for s in ['/archive/','research/review_','/research/','/workspace/','/snapshot']) or parts[0].startswith('.') or parts[0]=='research':
            cat='historical'
        elif p.suffix.lower() not in TEXT:
            cat='binary_or_data'
        elif '/results/' in low or parts[0]=='results':
            cat='results'
        else:
            cat='active_text'
        try: size=p.stat().st_size
        except OSError: size=-1
        counts[p.suffix.lower()]+=1; cats[cat]+=1
        mode='inventory_only'
        item={'path':rel,'category':cat,'bytes':size,'reading':'inventory_only'}
        # Read active first-party text; only small result summaries, never raw trajectories or weights.
        selected=cat=='active_text' or (cat=='results' and (name in {'RESULTS.md','README.md','report_summary.json','conclusion.json','status.json','summary.json','comparison_v2.json'} or name.endswith('_audit.json')) and size<250000)
        if selected and size<1500000:
            try:
                content=p.read_text(encoding='utf-8-sig')
                item['reading']='content_indexed'
                s={'path':rel,'chars':len(content),'lines':len(content.splitlines())}
                if p.suffix=='.py':
                    tree=ast.parse(content)
                    s['definitions']=[{'name':n.name,'line':n.lineno,'end':n.end_lineno,'doc':ast.get_docstring(n)} for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
                    s['imports']=[ast.get_source_segment(content,n) for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))]
                elif p.suffix in {'.md','.rst','.txt'}:
                    s['headings']=[x for x in content.splitlines() if x.startswith('#')]
                    s['opening']='\n'.join([x for x in content.splitlines() if x.strip()][:12])
                elif p.suffix=='.json':
                    obj=json.loads(content); s['top_keys']=list(obj)[:60] if isinstance(obj,dict) else f'list {len(obj)}'
                summaries.append(s)
            except Exception as e:
                item['reading']='read_error'; item['error']=type(e).__name__
        rows.append(item)
with (OUT/'project_inventory.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['path','category','bytes','reading','error']);w.writeheader();w.writerows(rows)
(OUT/'content_index.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
stats={'files':len(rows),'categories':dict(cats),'reading':dict(Counter(r['reading'] for r in rows)),'extensions':dict(counts.most_common(25))}
(OUT/'coverage.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(stats,ensure_ascii=False,indent=2))
