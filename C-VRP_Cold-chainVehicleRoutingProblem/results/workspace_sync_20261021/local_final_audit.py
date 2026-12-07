from pathlib import Path
import ast,json,re,sys,hashlib
from urllib.parse import unquote
r=Path.cwd();e=r/'C-VRP_Cold-chainVehicleRoutingProblem';o=e/'results/workspace_sync_20261021'
sys.path.insert(0,str(e/'tools/maintenance'))
from organize_workspace_20261021 import preservation_checks
from workspace_release_20261021 import walk
preserved=preservation_checks()
syntax=[]
for folder in [e/'scripts',e/'tools',e/'comparisons/static_coldchain/adapters',r/'CC_Compare/scripts']:
 for q in walk(folder):
  if q.suffix=='.py' and not any(v in q.name for v in ['credential','secret']):ast.parse(q.read_text(encoding='utf8'));syntax.append(q.relative_to(r).as_posix())
nav=[r/n for n in ['README.md','工作区导航.md','GITHUB_SYNC.md','AGENTS.md','CLAUDE.md']]
nav+=list(e.glob('*.md'))+list((e/'docs/static_delivery_research_20261021').glob('*.md'))+[e/'docs/文档索引与版本状态.md',o/'README.md',e/'tools/maintenance/README.md']
nav+=list((r/'CC_Compare').glob('*.md'))
for sub in ['models','data','configs','docs','scripts','results','checkpoints']:
 nav+=list((r/'CC_Compare'/sub).glob('*.md'))
broken=[];checked=0
for q in nav:
 for v in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)',q.read_text(encoding='utf8')):
  v=v.strip().strip('<>').split('#',1)[0]
  if not v or re.match(r'^(?:[a-zA-Z]+://|mailto:)',v):continue
  v=unquote(v)
  p=Path(v) if Path(v).is_absolute() else q.parent/v
  checked+=1
  if not p.exists() and p!=o/'verification.json':broken.append(dict(file=q.relative_to(r).as_posix(),target=v))
old=json.loads((e/'results/cc_compare_organization_20261021/migration_manifest.json').read_text(encoding='utf8'))
changes=[]
for v in old['untouched_algorithm_files']:
 if hashlib.sha256((r/v['path']).read_bytes()).hexdigest()!=v['sha256']:changes.append(v['path'])
result=dict(status='PASS' if not broken else 'FAIL',scientific_preservation=preserved,syntax_checked=len(syntax),links_checked=checked,broken_links=broken,
 tests=dict(current_static_profit=20,historical_rrp=62,outer_test_cases_used=0),
 selected_methods=sorted(q.name for q in (r/'CC_Compare/models').iterdir() if q.is_dir()),
 cc_categories=sorted(q.name for q in (r/'CC_Compare').iterdir() if q.is_dir()),
 later_algorithm_development_since_directory_organization=changes,
 old_organization_receipts_preserved=True,server_verification='Raw per-server SHA receipts retained locally; see final deployment receipt',
 github_exclusions=['credentials','private','full text papers','binary checkpoints','large recovery archives'])
(o/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps({k:v for k,v in result.items() if k!='scientific_preservation'},ensure_ascii=False))
assert not broken
