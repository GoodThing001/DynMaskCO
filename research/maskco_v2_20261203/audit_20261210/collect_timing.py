"""Read timing milestones from the original 60-second receipts."""
from pathlib import Path
import json
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round163"))
import host

REMOTE = r"""
import gzip
import json
from pathlib import Path

root = Path('/home/hzeng/project/MASKCO-Main/_maskco_v2_20261208')
folder = root / location
checkpoints = (0.1, 0.5, 1, 5, 10, 30, 60)
output = []
for case in cases:
    for arm in ('MASKCO_V2', 'ALNS_cached'):
        path = folder / (case + '_' + arm + '.json.gz')
        with gzip.open(path, 'rt', encoding='utf-8') as src:
            r = json.load(src)
        history = r['history']
        eligible = [h for h in history if h['elapsed_s'] <= 60]
        first, last = (eligible[0], eligible[-1]) if eligible else ({}, {})
        markers = [next((h['U'] for h in reversed(eligible) if h['elapsed_s'] <= t), None)
                   for t in checkpoints]
        output.append(dict(case=case,arm=arm,status=r['status'],seed=r['seed'],budget_s=r['budget_s'],
            first_s=first.get('elapsed_s'),first_U=first.get('U'),first_origin=first.get('origin'),
            last_s=last.get('elapsed_s'),last_U=last.get('U'),last_origin=last.get('origin'),
            termination_s=r['wall_s'],points=markers,events=len(eligible),
            switches=sum(1 for a,b in zip(eligible,eligible[1:]) if a.get('origin')!=b.get('origin')),
            construct_s=r.get('construct_s'),construct_stats=r.get('construct_stats'),
            opening_selected=r.get('opening_selected', r.get('start_selected')),
            raw_receipt=location+'/'+path.name))
print(json.dumps(output,allow_nan=False))
"""


def main():
    source = HERE.parent / "all_panels_20261210/panel.json"
    rows = json.loads(source.read_text(encoding="utf-8"))
    geo = [r["case"] for r in rows if not r["case"].startswith("road_")]
    road = [r["case"] for r in rows if r["case"].startswith("road_")]
    received = []
    with host.connect() as client:
        for cases, location in ((geo, "final_external_20261210_attempt03/run01"), (road, "all_panels_20261210/road60")):
            for i in range(0,len(cases),16):
                selection=f"location={location!r}\ncases={cases[i:i+16]!r}\n"
                received.extend(json.loads(host.remote_python(client,selection+REMOTE)))
    expected={(r["case"],m) for r in rows for m in ("MASKCO_V2","ALNS_cached")}
    if len(received)!=len(expected) or {(r["case"],r["arm"]) for r in received}!=expected:
        raise ValueError("Incomplete timing history extraction")
    (HERE/"timing_checkpoints.json").write_text(json.dumps(received,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"{len(received)} full histories read")


if __name__=="__main__":
    main()
