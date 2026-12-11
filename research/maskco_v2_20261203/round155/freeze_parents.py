"""Register all archived 500-customer module opening fleets."""

import json
from pathlib import Path

from profile_graph import inputs

HERE = Path(__file__).resolve().parent
source = HERE.parent / 'round154/return01'
data = []
for r in inputs(source):
    opening = r.pop('opening')
    r.pop('graph_parent')
    data.append(dict(r, parent_routes=opening['routes'], parent_U=opening['U']))
if len(data) != 16 or len({r['key'] for r in data}) != 16:
    raise ValueError('The archive must contain all registered opening states')
with (HERE/'parents.json').open('x', encoding='utf-8') as f:
    json.dump(data, f, separators=(',', ':'))
    f.write('\n')
