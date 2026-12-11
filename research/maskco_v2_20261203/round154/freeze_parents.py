"""Select the complete archived 500-customer economic-first parent set."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = HERE.parent / 'round153/return04/formal01'
blocks = json.loads((source / 'plan.json').read_text(encoding='utf-8'))['blocks']
parents = []
for b in blocks:
    if b['N'] != 500:
        continue
    raw = json.loads((source / 'blocks' / f"{b['key']}.json").read_text(encoding='utf-8'))
    parent = raw['arms']['economic_first']['midpoint']['parent']
    parents.append({k: b[k] for k in ('case', 'source', 'N', 'seed', 'key')} |
                   dict(parent_routes=parent['routes'], parent_U=parent['U']))
if len(parents) != 16:
    raise ValueError('The complete 500-customer archive is required')
with (HERE / 'parents.json').open('x', encoding='utf-8') as out:
    json.dump(parents, out, separators=(',', ':'), allow_nan=False)
    out.write('\n')
