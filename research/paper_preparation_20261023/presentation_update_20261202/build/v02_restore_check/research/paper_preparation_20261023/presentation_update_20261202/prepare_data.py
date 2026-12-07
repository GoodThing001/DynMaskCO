"""Collect published analysis tables for the presentation."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GUIDE = ROOT.parent / 'project_guide_zh_20261202'
pack = {}
for path in (GUIDE / 'data' / 'supplementary').rglob('*.csv'):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        pack[path.relative_to(GUIDE / 'data' / 'supplementary').as_posix()] = list(csv.DictReader(stream))
for name in ['fixed_state_summary.csv', 'case_labels.csv']:
    path = GUIDE / name
    if path.exists():
        with path.open(encoding='utf-8-sig', newline='') as stream:
            pack[name] = list(csv.DictReader(stream))
(ROOT / 'build').mkdir(exist_ok=True)
(ROOT / 'build' / 'supplementary_data.json').write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'{len(pack)} tables collected')
