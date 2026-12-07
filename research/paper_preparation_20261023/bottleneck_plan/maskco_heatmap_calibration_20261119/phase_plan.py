"""Allocate complete paired development and once-only locked validation matrices."""
from pathlib import Path
import json
import random
import sys
import tarfile

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"maskco_cross_dataset_20261119"
def read(path):return json.loads(path.read_text(encoding="utf8"))
def save(path,record):
    with path.open("x",encoding="utf8") as f:
        json.dump(record,f,indent=2,ensure_ascii=False,allow_nan=False)

def paired(cases,seeds,arms):
    blocks=[];rng=random.Random(26111945)
    for case in sorted(cases):
        for seed in seeds:
            order=arms.copy()
            rng.shuffle(order)
            blocks.append(dict(case=case,seed=seed,arms=order))
    rng.shuffle(blocks)
    return blocks

def development(phase,candidate):
    cases=read(OLD/"matrix.json")["cases"]
    arms=[candidate,candidate+"_D","DIST","DIST_SLOT"]
    cfg=dict(purpose="full development",seconds=60,worker="pool_search.py",block_timeout_s=390,
             files=["runner.py","masked_repair.cpp","pool_search.py"],blocks=paired(cases,[1000,1001,1002],arms))
    if candidate in ("CALIB","CHOICE","HYBRID","ANCHOR"):cfg["files"].extend(["calibration.py","calibrated.json"])
    if candidate=="ARCHIVE":cfg["files"].append("route_bank.py")
    screen={"FOCUS":"screen02","CALIB":"screen03","ARCHIVE":"screen04","CHOICE":"screen05","REGRET":"screen06","HYBRID":"screen07","BANK":"screen08","BANKREG":"screen08","ANCHOR":"screen09","PAIR":"screen10"}[candidate]
    screen_result=read(HERE/"results"/screen/"analysis.json")
    if not all(candidate in source["contrasts"] for source in screen_result["sources"].values()):
        raise ValueError("Missing paired screening evidence")
    snapshot=HERE/"development_sources"/phase
    snapshot.mkdir(parents=True)
    with tarfile.open(HERE/(screen+"_inputs.tar.gz")) as archive:
        for name in cfg["files"]:
            (snapshot/name).write_bytes(archive.extractfile(name).read())
    cfg["file_sources"]={name:str((snapshot/name).relative_to(HERE)).replace(chr(92),"/") for name in cfg["files"]}
    save(HERE/(phase+".json"),cfg)
    print(phase,len(cfg["blocks"])*len(arms),"paired endpoints")

def lock(phase,candidate):
    cfg=read(HERE/(phase+".json"))
    result=read(HERE/"results"/phase/"analysis.json")
    audit=read(HERE/"results"/phase/"independent_audit.json")
    if (cfg["purpose"]!="full development" or result["complete"]!=312 or len(cfg["blocks"])!=78 or
        audit["status"]!="PASS" or audit["endpoints"]!=312 or
        not result["passes_numerical_criteria"].get(candidate) or (HERE/"confirm01.json").exists()):
        raise ValueError("Full development has not passed for this method or validation already allocated")
    expected=read(OLD/"matrix.json")
    for b in cfg["blocks"]:
        if set(b["arms"])!={candidate,candidate+"_D","DIST","DIST_SLOT"}:raise ValueError("Distance comparison missing")
    expected_pairs={(c,s) for c in expected["cases"] for s in expected["seeds"]}
    if {(b["case"],b["seed"]) for b in cfg["blocks"]}!=expected_pairs:raise ValueError("Development panel differs")
    qualification=read(HERE/"results/qualbench01/status.json")
    if qualification["failed"] or qualification["complete"]!=11:raise ValueError("Baseline runtime qualification missing")
    data=read(HERE/"heldout_sources.json")
    folder=HERE/"lock"
    folder.mkdir()
    src_names=[f for f in cfg["files"] if f not in ("runner.py",)]
    with tarfile.open(HERE/(phase+"_inputs.tar.gz")) as archive:
        for name in src_names:
            (folder/name).write_bytes(archive.extractfile(name).read())
    manifest=dict(candidate=candidate,matched=candidate+"_D",development_phase=phase,development_decision="COMPLETE_PASS",
                  checkpoint="repeat02 f0_r0 maskco_base 1440",development=result["sources"],
                  external_role="external_test",original_role="fold0 test",seeds=[31001,31002,31003])
    save(HERE/"locked_method.json",manifest)
    arms=[candidate,candidate+"_D","DIST","DIST_SLOT","ALNS","VNS","NDS-Econ","CaR","DeepACO","POMO","AttentionModel"]
    files=["runner.py","independent.py","heldout_sources.json","heldout_admission.json","locked_method.json"]+src_names+[e["file"] for e in data["derived_instances"].values()]
    plan=dict(purpose="locked independent comparison",training_only=False,seconds=60,worker="independent.py",block_timeout_s=1500,files=files,
              file_sources={n:"lock/"+n for n in src_names},blocks=paired(data["cases"],manifest["seeds"],arms))
    save(HERE/"confirm01.json",plan)
    print("Locked",candidate,len(plan["blocks"])*len(arms),"independent endpoints")
if __name__=="__main__":
    (development if sys.argv[1]=="development" else lock)(*sys.argv[2:])
