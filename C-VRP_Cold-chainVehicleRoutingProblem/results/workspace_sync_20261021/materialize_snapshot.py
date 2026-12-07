from pathlib import Path
import os,json,shutil,hashlib
r=Path.cwd();o=r/'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021';s=o/'snapshot_blobs';dest=r/'.release-20261021'
if dest.exists() and any(dest.rglob('*')):raise RuntimeError('Unexpected nonempty snapshot workspace')
plan=json.loads((o/'release_manifest.json').read_text(encoding='utf8'))
assert dest.parent.resolve()==r.resolve() and dest.name=='.release-20261021'
dest.mkdir(exist_ok=True)
for name,row in plan['deploy'].items():
 p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s/row['sha256'],p)
print(json.dumps(dict(status='MATERIALIZED_IMMUTABLE_SNAPSHOT',files=len(plan['deploy']),captured_at_utc=plan['captured_at_utc'],workspace=str(dest))))
