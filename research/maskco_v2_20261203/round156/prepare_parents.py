"""Register both actual 200-customer stage-opening fleets per archived block."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = HERE.parent/'round155/compact_return01/formal01'
plan = json.loads((source/'plan.json').read_text(encoding='utf-8'))
parents = []
for b in plan['blocks']:
    if b['N']!=200:
        continue
    raw = json.loads((source/'blocks'/f"{b['key']}.json").read_text(encoding='utf-8'))
    mids = {arm:raw['arms'][arm]['midpoint'] for arm in ('economic','economic_first')}
    charged = max(m['opened_s'] for m in mids.values())+.8
    for arm,m in mids.items():
        parent = m['parent']
        parents.append(dict(case=b['case'], N=200, source=b['source'], seed=b['seed'],
                            parent_source=arm, key=b['key']+'_'+arm, epoch=m['epoch'],
                            charged_s=charged, seconds=60-charged,
                            routes=parent['routes'], U=parent['U']))
if len(parents)!=32:
    raise ValueError('All 32 registered 200-customer opening fleets are required')
with (HERE/'parents.json').open('x',encoding='utf-8') as stream:
    json.dump(parents,stream,separators=(',',':'),allow_nan=False)
    stream.write('\n')
