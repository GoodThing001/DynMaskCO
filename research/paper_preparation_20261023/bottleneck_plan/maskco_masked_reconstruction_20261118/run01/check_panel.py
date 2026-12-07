"""Local preflight of stage gates, paired matrices and measured distance priorities."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from panel import DistanceProvider
from panel_report import paired_summary

here=Path(__file__).resolve().parent
for path in here.glob("*.py"):
    ast.parse(path.read_text(encoding="utf8"))
budget=json.loads((here/"budget.json").read_text(encoding="utf8"))
a=budget["stage_A"]
cases=a["geometries"]
seeds=a["search_seeds"]
rows=[]
for case in cases:
    for seed in seeds:
        for arm,value in (("BALANCED",25.),("BASE",0.),("DIST",20.)):
            rows.append(dict(case=case,seed=seed,arm=arm,U=value,status="AUDITED",initial_U=0.,
                             iterations=1,forward_s=0.,cpu_s=1.,requests=1,misses=1))
assert paired_summary(rows,cases,seeds,a["arms"])["pass_gate"]
for r in rows:
    if r["arm"]=="DIST":r["U"]=25.
assert not paired_summary(rows,cases,seeds,a["arms"])["pass_gate"]
try:
    paired_summary(rows[:-1],cases,seeds,a["arms"])
except ValueError:pass
else:raise AssertionError("Incomplete panel accepted")
b=[x.copy() for x in rows if x["arm"]!="DIST"]
for r in b:
    if r["arm"]=="BALANCED":r["U"]=52. if r["seed"]==seeds[0] else -1.
assert not paired_summary(b,cases,seeds,["BASE","BALANCED"])["pass_gate"]
task=SimpleNamespace(ins={"distance":[[0,8,11],[8,0,4],[11,4,0]]})
p=DistanceProvider(task)
v=p.heatmap(task,None,None,None,None)
assert v[0,1]+v[1,2]-v[0,2]==-(8+4-11)
assert set(json.loads((here/"references.json").read_text(encoding="utf8")))==set(json.loads((here/"development.json").read_text(encoding="utf8"))["derived_instances"])
print("PASS: stage A and B gates, missing-cell rejection, distance ranking, source manifest and Python syntax")

