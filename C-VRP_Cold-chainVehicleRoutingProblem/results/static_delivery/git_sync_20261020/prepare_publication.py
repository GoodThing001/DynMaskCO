import collections
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[4]
os.chdir(ROOT)
E = 'C-VRP_Cold-chainVehicleRoutingProblem/'
WORK = ROOT / E / 'results/static_delivery/git_sync_20261020'
FOLLOW = ROOT / E / 'results/static_delivery/followup_20261020'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def readj(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def writej(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def gitpaths(*args):
    return [x.decode('utf-8') for x in subprocess.check_output(['git', *args, '-z']).split(b'\0') if x]

def safe(path):
    p = ROOT / path
    assert p.is_relative_to(ROOT), path
    for parent in [p, *p.parents]:
        if parent == ROOT:
            break
        assert not (parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT), str(parent)

old_audit = readj(FOLLOW / 'documentation_audit.json')
old_manifest = readj(FOLLOW / 'delivery_manifest.json')
for name in ['documentation_audit.json', 'delivery_manifest.json', 'verification_final.json']:
    backup = WORK / ('before_final_publication_' + name)
    if not backup.exists():
        backup.write_bytes((FOLLOW / name).read_bytes())

docs = {x['file']: x for x in old_audit['files']}
extra = list((ROOT / E / 'docs/static_delivery_research_20261020').glob('*.md'))
extra += [ROOT / E / 'comparisons/static_coldchain/方法适用性.md', ROOT / E / 'data/classic_static_sources_20261020/README.md']
index = ROOT / E / 'docs/文档索引与版本状态.md'
for p in extra:
    text = p.read_text(encoding='utf-8')
    if '文档索引与版本状态.md' not in text:
        link = os.path.relpath(index, p.parent).replace('\\', '/')
        first, rest = text.split('\n', 1)
        p.write_text(first + '\n\n文档版本：[全项目文档索引](' + link + ')。\n' + rest, encoding='utf-8')
    key = p.relative_to(ROOT).as_posix()
    docs[key] = {'file': key, 'category': 'subsequent_research_and_preliminary_baselines', 'before_sha256': None, 'changed_from_snapshot': None}

sync = ROOT / E / 'docs/static_delivery_followup_20261020/文档同步核验.md'
text = sync.read_text(encoding='utf-8').replace('31份', str(len(docs)) + '份')
text = text.replace('番茄/鱼品质、多温舱pilot及无来源固定车辆费未启用。', '番茄/鱼品质尚未接入RRP，多温舱pilot及无来源固定车辆费未启用。')
if '新增研究的独立范围' not in text:
    text += '\n## 新增研究的独立范围\n\n统一发布纳入后续文献与经典数据研究：20条证据、7仓库8版本、原Solomon和作者VRPTWQ各56份原始实例、12条经典路线结果、独立9项检查与30条品质参考计算。研究主张及货币化缺项见[证据包](../static_delivery_research_20261020/README.md)。这部分不属于原68项RRP验收，也不构成净利润、神经模型训练或方法收益结论。历史接口失败另保留。发布核对没有改写原始数据或实验数值。\n'
sync.write_text(text, encoding='utf-8')

links = []
broken = []
for key, record in sorted(docs.items()):
    p = ROOT / key
    text = p.read_text(encoding='utf-8')
    record['sha256'] = sha(p)
    record['has_version_index_link'] = p == index or '文档索引与版本状态.md' in text
    assert record['has_version_index_link'], key
    prose = re.sub(r'```[\s\S]*?```', '', text)
    prose = re.sub(r'`[^`\n]+`', '', prose)
    for match in re.finditer(r'(?<!!)\[[^\]\n]*\]\(([^)\n]+)\)', prose):
        target = match.group(1).strip().strip('<>')
        if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', target) or target.startswith('#'):
            continue
        target = unquote(target.split('#')[0])
        q = (p.parent / target).resolve()
        item = {'document': key, 'target': target, 'resolved': q.relative_to(ROOT).as_posix() if q.is_relative_to(ROOT) else str(q)}
        links.append(item)
        if not q.exists():
            broken.append(item)
assert not broken, broken
old_audit.update(markdown_documents_checked=len(docs), local_links_checked=len(links), broken_local_links=[], files=[docs[x] for x in sorted(docs)], all_documents_link_version_index=True,
    supplementary_research={'evidence_entries': 20, 'source_repositories': 7, 'source_snapshots': 8, 'classic_routing_results': 12, 'separate_tests': 9, 'quality_calculations': 30, 'net_profit_computed': False},
    publication_local_link_targets=links)
writej(FOLLOW / 'documentation_audit.json', old_audit)
v = readj(FOLLOW / 'verification_final.json')
v.update(documentation_files_checked=len(docs), documentation_local_links_checked=len(links), documentation_broken_local_links=0,
    supplementary_research_verification=E+'docs/static_delivery_research_20261020/verification.json', supplementary_research_tests_separate_from_RRP=9)
writej(FOLLOW / 'verification_final.json', v)
files = set(old_manifest['files']) | set(docs)
files |= {E+'docs/static_delivery_research_20261020/verification.json', E+'data/classic_static_sources_20261020/DATASET_AUDIT.json', E+'comparisons/static_coldchain/SOURCE_PINS.json', E+'comparisons/static_coldchain/RUNTIME_VERSIONS.json', E+'configs/static_delivery/product_evidence_v1.json'}
files |= {p.relative_to(ROOT).as_posix() for p in (ROOT/E/'tools').glob('*.py')}
old_manifest.update(documentation_files_checked=len(docs), documentation_local_links_checked=len(links), supplementary_tests_separate_from_RRP=9,
    files={f: sha(ROOT/f) for f in sorted(files)})
writej(FOLLOW / 'delivery_manifest.json', old_manifest)

tracked = set(gitpaths('ls-files'))
missing = sorted(f for f in tracked if not (ROOT / f).exists())
sensitive = sorted(f for f in tracked if f.startswith('research/') and (ROOT/f).is_file())
assert len(sensitive) == 6
staged = gitpaths('diff', '--cached', '--name-only')
assert not staged, staged[:10]
modified = set(gitpaths('diff', '--name-only', '--diff-filter=M'))
untracked = set(gitpaths('ls-files', '--others', '--exclude-standard'))
roots = [E+x for x in ['docs/', 'scripts/static_delivery/', 'scripts/tests/test_static_rrp', 'configs/static_delivery/', 'data/public_sources_20261020/refrigerated_routing_rrp/', 'data/classic_static_sources_20261020/', 'comparisons/static_coldchain/', 'results/static_delivery/', 'archive/transition_20261020/', 'archive/历史工程资产/代码快照/data/', 'tools/']]
rootfiles = {'.gitattributes', '.gitignore', 'AGENTS.md', 'CLAUDE.md', 'README.md', '工作区导航.md', 'GITHUB_SYNC.md', E+'.gitignore', E+'00_项目导航.md', E+'CLAUDE.md', E+'README.md', E+'requirements.txt', E+'项目当前状态.md', E+'scripts/project_paths.py'}
allowed = lambda f: f in rootfiles or any(f.startswith(r) for r in roots)
assert all(allowed(f) for f in modified), sorted(f for f in modified if not allowed(f))
excluded = sorted(f for f in untracked if not allowed(f))
assert len(excluded) == 1 and excluded[0].endswith('synthetic_mapping.bin'), excluded
add = sorted(modified | {f for f in untracked if allowed(f)})
assert not any(f.startswith(('MASKCO_code/', 'CC_Compare/')) for f in add)
assert not any('/private/' in f or '/.runtime/' in f or '/archives/' in f or '/git_sync_20261020/' in f for f in add)
assert not any(Path(f).suffix.lower() in {'.npz', '.npy', '.exe', '.dll', '.whl', '.bin', '.pdf', '.pkl', '.pth', '.pt', '.ckpt'} for f in add)
assert all(Path(f).suffix.lower() != '.zip' or f.endswith('documentation_before_sync_20261020.zip') for f in add)
metadata = {}
for f in add:
    safe(f)
    p = ROOT / f
    assert p.is_file() and p.stat().st_size < 100*1024*1024, f
    metadata[f] = {'bytes': p.stat().st_size, 'sha256': sha(p)}

rawroot = E+'data/public_sources_20261020/refrigerated_routing_rrp/'
raw = readj(ROOT/rawroot/'download_manifest.json')
assert len(raw) == 61
for r in raw:
    key = rawroot+r['file']
    assert key in metadata or key in tracked, key
    assert sha(ROOT/key) == r['sha256'], key
for link in links:
    assert link['resolved'] in metadata or link['resolved'] in (tracked-set(missing)-set(sensitive)) or (ROOT/link['resolved']).is_dir(), link
remove = sorted(set(missing)|set(sensitive))
plan = {'head_before': subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'branch': subprocess.check_output(['git','branch','--show-current'],text=True).strip(), 'target_remote':'https://github.com/GoodThing001/DynMaskCO.git', 'target_refs':['refs/heads/main','refs/heads/codex/o0cc-cal-phys'], 'add_or_update':metadata, 'remove_from_index':remove, 'already_missing_files':len(missing), 'sensitive_research_files_kept_locally':sensitive, 'preexisting_staged_files':[], 'private_contents_read':False, 'large_local_archives_not_uploaded':True, 'author_RRP_raw_files_verified':61, 'benchmark_vendor_sources_included':True, 'excluded_original_untracked':excluded, 'documentation_files':len(docs), 'documentation_links':len(links)}
writej(WORK/'publish_plan.json', plan)
for name, paths in [('files_to_add.nul',add), ('files_to_remove.nul',remove)]:
    (WORK/name).write_bytes(b''.join(f.encode('utf-8')+b'\0' for f in paths))
print(json.dumps({'add_or_update':len(add), 'remove':len(remove), 'already_missing':len(missing), 'sensitive_local_retained':len(sensitive), 'added_bytes':sum(v['bytes'] for v in metadata.values()), 'max_file_bytes':max(v['bytes'] for v in metadata.values()), 'own_documents':len(docs), 'local_links':len(links), 'author_raw_RRP_files':len(raw), 'by_root':dict(collections.Counter('/'.join(f.split('/')[:3]) if f.startswith(E) else f.split('/')[0] for f in add))},ensure_ascii=False))
