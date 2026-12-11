"""Calibrate the standard Solomon distance and fleet evaluation on all 56 cases."""
import argparse
import json
from pathlib import Path
import re
import sys
from time import perf_counter

from bs4 import BeautifulSoup
import numpy as np
from exact_panel import HERE, solve
from publication_model_v1 import EXTENSION_ROOT


def refs(path):
    rates={}
    html=BeautifulSoup(path.read_text(encoding="utf-8"),"html.parser")
    for row in html.find_all("tr"):
        text=[cell.get_text(strip=True) for cell in row.find_all("td")]
        if len(text)>=3 and re.fullmatch(r"(?:rc|r|c)\d{3}[a-z]?",text[0].lower()):
            rates[text[0].lower().removesuffix("b")]=(int(text[1]),float(text[2].replace("*","")))
    if len(rates)!=56:
        raise ValueError(f"SINTEF reference contains {len(rates)} parsed cases")
    return rates


def verify(d, nodes, limit, capacity, routes):
    if len(routes)>limit or sorted(i for r in routes for i in r)!=list(range(1,len(nodes))):
        return None
    total=0.
    for seq in routes:
        if sum(nodes[i][3] for i in seq)>capacity:
            return None
        t,last=nodes[0][4],0
        for i in (*seq,0):
            leg=d[last,i]
            total+=leg
            t=max(nodes[i][4],t+leg)
            if t>nodes[i][5]+1e-7:
                return None
            t+=nodes[i][6]
            last=i
    return total


def v2_classic(nodes,d,fleet,cap,name,seconds,seed):
    from exact_panel import load_config, load
    from benchmark import run_arm
    cfg=load_config()
    cfg["routing"]["capacity_kg"]=cap
    cfg["routing"]["speed_km_per_min"]=1.
    cfg["money"]["reference_value_U_per_kg"]=0.
    cfg["money"]["refrigeration"]["cost_U_per_vehicle_min"]=0.
    row=dict(case=name,N=len(nodes)-1,K=fleet,source="Solomon-original",mother=name,config=cfg,
             nodes=nodes.tolist(),volume=[0.]*len(nodes),
             condition=dict(profile="main_Product1",minimum_quality=0.,fleet_limit=fleet))
    # The depot charges a once-per-route fee greater than every possible fleet's total distance.
    distance=d.copy()
    charge=(len(nodes)+fleet)*d.max()+1
    distance[0,1:]+=charge/2
    distance[1:,0]+=charge/2
    solved=run_arm(row,np.ascontiguousarray(d),np.ascontiguousarray(distance),
                   load(row["N"]),"V2",seed,seconds)
    best=solved["history"][-1] if solved["history"] else None
    if best:
        return best["routes"]
    return []


def run(seconds,cpu,method):
    import pyvrp
    from pyvrp.stop import MaxRuntime
    from vrplib import read_instance
    from importlib.metadata import version
    base=EXTENSION_ROOT/"data/classic_static_sources_20261020/solomon_100"
    references=refs(base/"source_page.html")
    values=[]
    with solve.on_cpu(cpu):
        for path in sorted((base/"instances/In").glob("*.txt")):
            started=perf_counter()
            raw=read_instance(path,instance_format="solomon")
            header=path.read_text().splitlines()[4].split()
            fleet,cap=map(int,header)
            nodes=np.column_stack((np.arange(len(raw["demand"])),raw["node_coord"],raw["demand"],
                                   raw["time_window"],raw["service_time"]))
            d=np.asarray(raw["edge_weight"],float)
            if method=="v2":
                trips=v2_classic(nodes,d,fleet,cap,path.stem.lower(),max(.01,seconds-(perf_counter()-started)),74441)
            else:
                scale=10_000
                dist=np.rint(scale*d).astype(np.int64)
                duration=np.ceil(scale*d-1e-10).astype(np.int64)
                m=pyvrp.Model()
                loc=[m.add_location(float(row[1]),float(row[2])) for row in nodes]
                depot=m.add_depot(loc[0],tw_early=int(nodes[0][4]*scale),tw_late=int(nodes[0][5]*scale))
                for i,row in enumerate(nodes[1:],1):
                    m.add_client(loc[i],delivery=int(row[3]),tw_early=int(row[4]*scale),tw_late=int(row[5]*scale),
                                 service_duration=int(row[6]*scale))
                penalty=int((len(nodes)+fleet)*dist.max())+1
                m.add_vehicle_type(num_available=fleet,capacity=cap,start_depot=depot,end_depot=depot,fixed_cost=penalty)
                for i,u in enumerate(loc):
                    for j,v in enumerate(loc):
                        if i!=j:
                            m.add_edge(u,v,distance=int(dist[i,j]),duration=int(duration[i,j]))
                data=m.data()
                res=pyvrp.solve(data,stop=MaxRuntime(max(.01,seconds-(perf_counter()-started))),seed=74441)
                trips=[[activity.idx+1 for activity in route if activity.is_client()] for route in res.best.routes()]
            score=verify(d,nodes,fleet,cap,trips)
            name=path.stem.lower()
            k,ref=references[name]
            values.append(dict(case=name,feasible=score is not None,vehicles=len(trips),bks_vehicles=k,
                               distance=score,bks_distance=ref,
                               same_vehicle_distance_gap_pct=(100*(score-ref)/ref
                                   if score is not None and len(trips)==k else None),
                               seconds=perf_counter()-started,routes=trips))
            print(name,len(trips),score,flush=True)
    output=HERE/("classic_v2.json" if method=="v2" else "classic_check.json")
    output.write_text(json.dumps(dict(algorithm="V2" if method=="v2" else "PyVRP",
                                 version="classical-road" if method=="v2" else version("pyvrp"),budget_s=seconds,results=values),
                                 indent=2),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds",type=float,default=3.)
    parser.add_argument("--cpu",type=int,default=6)
    parser.add_argument("--pyvrp-site",default="D:/AA_Py/A_Anaconda/envs/cc_pyvrp/Lib/site-packages")
    parser.add_argument("--method",choices=("v2","pyvrp"),default="pyvrp")
    args=parser.parse_args()
    sys.path.append(args.pyvrp_site)
    run(args.seconds,args.cpu,args.method)
