"""Select three balanced archive strata using only prior provenance and feasibility."""
import json
from pathlib import Path
from random import Random
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fresh"))
from admit import IDS, V2, footprints, prepare_inputs, supplementary


def main():
    registry = prepare_inputs.history()
    prior = supplementary.load(V2 / "external_scale01/panel.json")
    archived = supplementary.load(V2 / "confirmation500_01/ADMISSION.json")["chosen"]
    reserved = {r["mother"]+".vrp" for r in prior if r["source"]=="XLTW"}
    reserved.update(r["member"] for r in archived)
    reserved.update(f"XLTW-Test-n{i}.vrp" for i in (*IDS, *supplementary.XLTW_IDS))
    for member in sorted(reserved):
        for k, coords in footprints(supplementary.xltw_read(member)[2]).items():
            registry[f"{member}#{k}"] = coords
    names = subprocess.check_output(["tar","-tf",str(supplementary.XTW_ARCHIVE)],encoding="utf-8").splitlines()
    names = sorted((int(m[1]),m[0]) for name in names if (m:=re.fullmatch(r"XLTW-Test-n(\d+)\.vrp",name)))
    rng = Random(74100)
    rows, order, decisions = [], {}, []
    for lo,hi in ((3000,4999),(5000,6999),(7000,10001)):
        label = f"XLTW{lo}-{hi}"
        members = [name for dim,name in names if lo<=dim<=hi and name not in reserved]
        rng.shuffle(members)
        order[label] = members
        accepted = 0
        for member in members:
            name, cap, raw = supplementary.xltw_read(member)
            if [r[0] for r in raw]!=list(range(len(raw))):
                raise ValueError(member)
            shapes = footprints(raw)
            matches = {k:prepare_inputs.overlap(shape,registry) for k,shape in shapes.items()}
            largest = max(v["fraction"] for v in matches.values())
            decision = dict(source=label,mother=name,maximum_overlap=largest,matches=matches)
            decisions.append(decision)
            if largest >= .1:
                decision["status"] = "excluded_coordinate_overlap"
                continue
            scale = 1440/raw[0][5]
            nodes = [[i,x*scale,y*scale,20000*d/cap,a*scale,b*scale,s*scale] for i,x,y,d,a,b,s in raw[:501]]
            try:
                row = supplementary.projection(label,name,nodes,supplementary.load_config(),
                       dict(member=member,role="extended_500_confirmation",raw_customers=len(raw)-1))
            except ValueError as error:
                if "Infeasible mandatory singleton" not in str(error):
                    raise
                decision.update(status="excluded_singleton", detail=str(error))
                continue
            row["case"] = f"extended_{name.lower()}_p500"
            rows.append(row)
            decision["status"] = "admitted"
            registry.update({f"{member}#{k}":v for k,v in shapes.items()})
            accepted += 1
            if accepted == 10:
                break
        print(label,accepted,flush=True)
        if accepted!=10:
            raise ValueError(f"Insufficient admitted mothers in {label}")
    (HERE/"panel.json").write_text(json.dumps(rows,allow_nan=False),encoding="utf-8")
    (HERE/"admission.json").write_text(json.dumps(dict(order=order,decisions=decisions),indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
