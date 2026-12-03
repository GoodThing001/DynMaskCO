"""Freeze the public instances, paired blocks and method identities."""
import hashlib
import json
from pathlib import Path
import random
import zipfile

HERE = Path(__file__).resolve().parent
PROJECT = next(p for p in HERE.parents if (p/"CC_Compare/configs/methods.json").is_file())
REMOTE = "/home/hzeng/project/MASKCO-Main"
DEST = REMOTE+"/_maskco_cross_dataset_20261119"
PREVIOUS = HERE.parent/"gap_diagnosis_and_validation_plan_20261118/C"
UNIFIED = HERE.parents[1]/"method_synthesis_20261118/unified_comparison"
TEN = PROJECT/"CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/recovery_r1"
RANKED = ["SLOT","NDS-Econ","CaR","DeepACO","POMO","AttentionModel","ALNS","VNS"]
ABLATIONS = ["MASK","DIST_SLOT","DIST"]
SEEDS = [1000,1001,1002]

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def save(path, data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")

def prepare():
    import sys
    sys.path.insert(0,str(PROJECT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2"))
    import budget_ledger as ledger
    bindings=read(UNIFIED/"matrix.json")["methods"]
    configs={}
    for method in RANKED[2:]:
        configs[method]={}
        for seed in SEEDS:
            root=TEN/"budget"/f"{method}_{seed}"
            config=read(root/"configuration.json")
            receipts=[p for p in root.glob("*.json") if p.name!="configuration.json" and "configuration_id" in read(p)]
            if len(receipts)!=1:raise ValueError(str(root))
            ledger.check_receipt(receipts[0],config)
            configs[method][seed]=dict(id=read(receipts[0])["configuration_id"],source=str((root/"configuration.json").relative_to(PROJECT)))
    bindings["ALNS"]["python"]=bindings["AttentionModel"]["python"]
    for m in RANKED+ABLATIONS:
        if m not in bindings:
            bindings[m]=dict(python=bindings["AttentionModel"]["python"] if m=="NDS-Econ" else "/home/hzeng/envs/MASKCO_env/bin/python")
    data=HERE/"inputs";data.mkdir(exist_ok=True)
    ext={};cases={}
    for c in ("c205","c206","c207","c208"):
        cases[c]=dict(dataset="VRPTWQ-C2",geometry="C2")
    for c,e in read(PREVIOUS/"plan.json")["derived_instances"].items():
        (data/e["file"]).write_bytes((PREVIOUS/e["file"]).read_bytes())
        ext[c]=dict(e,file="inputs/"+e["file"])
        cases[c]=dict(dataset="XTW-p100",geometry=e["geometry_sha256"])
    with zipfile.ZipFile(HERE/"sources/homberger200.zip") as z:
        for group in ("C1","C2","R1","R2","RC1","RC2"):
            for i in (1,2):
                source=f"{group}_2_{i}"
                raw=z.read(source+".TXT");head=raw.decode("ascii").splitlines()
                cap=int(next(line.split()[1] for line in head if len(line.split())==2 and line.split()[0].isdigit()))
                rows=[list(map(float,line.split())) for line in head if len(line.split())==7 and line.split()[0].isdigit()]
                if [int(r[0]) for r in rows]!=list(range(201)):raise ValueError(source)
                scale=1440/rows[0][5];mass=20000/cap
                c="gh_"+source.lower()+"_p100"
                geo=hashlib.sha256(json.dumps([r[1:3] for r in rows[:101]],separators=(",",":")).encode()).hexdigest()
                payload=dict(case=c,source_name=source,source_capacity=cap,source_horizon=rows[0][5],time_coordinate_scale=scale,demand_scale=mass,
                             source_sha256=hashlib.sha256(raw).hexdigest(),selected_source_ids=list(range(101)),
                             nodes=[[int(r[0]),r[1]*scale,r[2]*scale,r[3]*mass,r[4]*scale,r[5]*scale,r[6]*scale] for r in rows[:101]])
                path=data/(c+".json");save(path,payload)
                ext[c]=dict(file="inputs/"+path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),geometry_sha256=geo)
                cases[c]=dict(dataset="GH-p100",geometry=geo)
    rng=random.Random(2026111902)
    blocks=[]
    for c in sorted(cases):
        for s in SEEDS:
            arms=RANKED+ABLATIONS;rng.shuffle(arms)
            blocks.append(dict(case=c,seed=s,arms=arms))
    rng.shuffle(blocks)
    plan=dict(cases=cases,seeds=SEEDS,ranked=RANKED,ablations=ABLATIONS,seconds=60,max_lanes=12,
              blocks=blocks,derived_instances=ext,paths=dict(workspace=DEST),bindings={k:bindings[k] for k in RANKED+ABLATIONS},
              frozen_configurations=configs,nds_commit="ca374200f70f1954ec82348d6c4e92ad4aff3168")
    save(HERE/"matrix.json",plan)
    print(len(cases),len(blocks),len(blocks)*len(arms),{d:len({r["geometry"] for r in cases.values() if r["dataset"]==d}) for d in sorted({r["dataset"] for r in cases.values()})})

if __name__=="__main__":
    prepare()
