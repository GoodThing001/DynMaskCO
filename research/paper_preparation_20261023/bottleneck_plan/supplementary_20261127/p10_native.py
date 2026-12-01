"""Test sized copies of the C++ repair kernel on admitted XTW projections."""
import ctypes
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
STUDY=ROOT/"_maskco_cross_dataset_20261119"
F64=np.ctypeslib.ndpointer(dtype=np.float64,flags="C_CONTIGUOUS")
I32=np.ctypeslib.ndpointer(dtype=np.int32,flags="C_CONTIGUOUS")


def compile_library(source,filename):
    binary=HERE/f"{filename}.so"
    subprocess.run(["g++","-std=c++17","-O3","-fPIC","-shared",str(source),"-o",str(binary)],check=True)
    lib=ctypes.CDLL(str(binary))
    lib.route_score.argtypes=[F64,F64,F64,I32,ctypes.c_int]
    lib.route_score.restype=ctypes.c_double
    lib.repair_fixed.argtypes=[F64,F64,F64,F64,I32,ctypes.c_int,I32,I32]
    lib.repair_fixed.restype=None
    return lib


def unpack(buffer):
    routes=[[]]
    for customer in buffer:
        if customer < 0:
            return routes
        if customer==0:
            routes.append([])
        else:
            routes[-1].append(int(customer))
    raise ValueError("Missing repair output terminator")


def main():
    sys.path.insert(0,str(STUDY))
    import compare
    _,core,_,_=compare.setup("SLOT")

    original=HERE.parent/"wall01/masked_repair.cpp"
    code=original.read_text()
    if code.count("constexpr int customers = 100;")!=1 or len(re.findall(r"\b101\b",code))!=7:
        raise ValueError("Unexpected locked native kernel dimensions")
    reference=compile_library(original,"repair_locked")
    config=core.load_config()
    entries=json.loads((HERE/"p10_nested_xtw.json").read_text())
    matrices={}
    for n in (50,100,200,500):
        source=HERE/f"repair_{n}.cpp"
        sized=code.replace("constexpr int customers = 100;",f"constexpr int customers = {n};")
        source.write_text(re.sub(r"\b101\b","(customers + 1)",sized),encoding="utf8")
        matrices[n]=compile_library(source,f"repair_{n}")
    nominal=core.PublicationModel(dict(nodes=None,distance=None),config,"main_Product1",.8)
    params=np.array([config["routing"]["speed_km_per_min"],nominal.rate,nominal.minimum,nominal.price,
                     config["money"]["distance_U_per_km"],nominal.cold,config["routing"]["capacity_kg"]])
    with (HERE/"p10_kernel_results.jsonl").open("x",encoding="utf8") as stream:
        for index,row in enumerate(entries):
            n=row["customer_count"]
            if row["unserviceable_customers"]:
                raise ValueError("Only admitted cases are available")
            nodes=np.ascontiguousarray(row["nodes"],dtype=np.float64)
            distance=np.asarray([[math.dist(a[1:3],b[1:3]) for b in row["nodes"]] for a in row["nodes"]])
            heat=np.ascontiguousarray(-distance)
            parent=np.full(2*n+1,-1,dtype=np.int32)
            parent[:2*n-1:2]=np.arange(1,n+1)
            parent[1:2*n-1:2]=0
            mask=np.random.default_rng([67501,index]).choice(np.arange(1,n+1),10,replace=False).astype(np.int32)
            output=parent.copy()
            lib=matrices[n]
            started=perf_counter()
            lib.repair_fixed(nodes,distance,params,heat,mask,len(mask),parent,output)
            elapsed=perf_counter()-started
            if n==100:
                old=parent.copy()
                reference.repair_fixed(nodes,distance,params,heat,mask,len(mask),parent,old)
                if not np.array_equal(output,old):
                    raise ValueError("100-customer repair differs from locked kernel")
            routes=unpack(output)
            selected=sorted(c for route in routes for c in route)
            if selected!=list(range(1,n+1)) or any(not route for route in routes):
                raise ValueError("Repair output has incomplete mandatory coverage")
            max_error=0.
            for route in routes:
                ids=[0,*route]
                subset=[[j,*row["nodes"][i][1:]] for j,i in enumerate(ids)]
                ins=dict(nodes=subset,distance=distance[np.ix_(ids,ids)])
                model=core.PublicationModel(ins,config,"main_Product1",.8)
                score=model.route(tuple(range(1,len(ids))))
                native=lib.route_score(nodes,distance,params,np.asarray(route,dtype=np.int32),len(route))
                if not score.feasible or not math.isclose(native,score.net_benefit,abs_tol=1e-6,rel_tol=0):
                    raise ValueError("Repair output violates strict cold-chain route semantics")
                max_error=max(max_error,abs(native-score.net_benefit))
            result=dict(parent=row["parent"],N=n,repair_s=elapsed,routes=len(routes),max_error_U=max_error,
                        parity_checked=n==100,audited=True)
            print(json.dumps(result,allow_nan=False),file=stream,flush=True)
            print(json.dumps(result,allow_nan=False),flush=True)


if __name__=="__main__":
    main()
