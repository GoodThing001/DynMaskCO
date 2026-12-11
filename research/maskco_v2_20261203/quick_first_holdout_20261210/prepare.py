"""Admit new raw thousand-customer instances under the frozen geometry projection."""
from collections import Counter
from csv import DictReader
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile


HERE=Path(__file__).resolve().parent
STUDY=HERE.parent
PAPER=STUDY.parent/"paper_preparation_20261023/bottleneck_plan"
GH=PAPER/"unified_external_20261120/new_panel/raw/homberger1000.zip"
XL=STUDY/"confirmation500_01/XLTW-Test.7z"
ORIGINAL=STUDY/"round165/data_scope/original/pb-0239.json.gz"
XL_ID=re.compile(r"XLTW[-_]Test[-_]n(\d+)",re.I)
GH_ID=re.compile(r"(?:RC|C|R)[12]_10_\d+",re.I)
N=1000


def xltw(raw):
    segments=re.split(r"(?m)^\s*([A-Z_]+_SECTION)\s*$",raw.decode("utf-8").strip())
    fields=dict(tuple(s.strip() for s in line.split(":",1)) for line in segments[0].splitlines() if ":" in line)
    sections={}
    for name,data in zip(segments[1::2],segments[2::2]):
        sections[name]={int(z[0]):list(map(float,z[1:])) for line in data.splitlines() if (z:=line.split()) and z[0].isdigit()}
    nodes=[[i-1,*sections["NODE_COORD_SECTION"][i],*sections["DEMAND_SECTION"][i],
            *sections["TIME_WINDOW_SECTION"][i],*sections["SERVICE_TIME_SECTION"][i]]
           for i in range(1,int(fields["DIMENSION"])+1)]
    return float(fields["CAPACITY"]),nodes


def homberger(raw):
    fields=[line.split() for line in raw.decode("ascii").splitlines()]
    cap=next(float(parts[1]) for parts in fields if len(parts)==2 and parts[0].isdigit())
    return cap,[list(map(float,parts)) for parts in fields if len(parts)==7 and parts[0].isdigit()]


def points(rows):
    return Counter((n[1],n[2]) for n in rows if n[0])


def recorded_ids():
    important=[
        STUDY/"external_scale01",STUDY/"round164",STUDY/"round165",STUDY/"confirmation500_01",
        STUDY/"round168_journal_development",STUDY/"all_panels_20261210",
        STUDY/"budget_validation_20261210",STUDY/"audit_20261210",
        PAPER/"unified_external_20261120/new_panel/metadata.json",
        PAPER/"supplementary_20261127/sized_native01r1",
        PAPER/"maskco_cross_dataset_20261119",
    ]
    args=["rg","--no-ignore","--ignore-case","--only-matching","--no-filename",
          "-g","*panel*.json","-g","*endpoint*.csv","-g","*by_mother.csv","-g","metadata.json",
          "-g","!*.schema.json","-g","!node_modules/**","-g","!sources/**",
          "(?:XLTW[-_]Test[-_]n[0-9]+|(?:RC|C|R)[12]_10_[0-9]+)",*(str(p) for p in important if p.exists())]
    found=subprocess.run(args,capture_output=True,text=True,encoding="utf-8")
    if found.returncode not in (0,1):
        raise RuntimeError(found.stderr)
    used_xl=set()
    used_gh=set()
    for value in found.stdout.splitlines():
        if m:=XL_ID.fullmatch(value):
            used_xl.add(int(m[1]))
        elif GH_ID.fullmatch(value):
            used_gh.add(value.upper())
    if len(used_xl)<38 or "C1_10_1" not in used_gh:
        raise ValueError(f"Prior experiment registry has {len(used_xl)} XLTW and {len(used_gh)} Homberger IDs")
    return used_xl,used_gh


def footprint(raw):
    return {str(n):points(raw[:n+1]) for n in (100,500,N,len(raw)-1) if n<len(raw)}


def overlap(raw,prior):
    options=[]
    for n,x in footprint(raw).items():
        for name,y in prior.items():
            shared=(x&y).total()
            options.append((shared/min(x.total(),y.total()),name,n,shared))
    return max(options,default=(0.,"",None,0))


def projected(raw,capacity):
    scale=1440/raw[0][5]
    return [[int(i),x*scale,y*scale,20000*q/capacity,a*scale,b*scale,s*scale]
            for i,x,y,q,a,b,s in raw[:N+1]]


def singletons(nodes,template):
    speed=template["config"]["routing"]["speed_km_per_min"]
    capacity=template["config"]["routing"]["capacity_kg"]
    _,x,y,_,opening,closing,_=nodes[0]
    rate=template["economy"]["rate"]
    threshold=template["economy"]["minimum"]
    invalid=[]
    for i,xi,yi,q,a,b,s in nodes[1:]:
        travel=math.hypot(xi-x,yi-y)/speed
        departure=min(b,closing-travel-s)-travel
        started=max(a,departure+travel)
        if (q>capacity+1e-7 or departure<opening-1e-7 or started>b+1e-7 or
            started+s+travel>closing+1e-7 or 1-rate*(started+s-departure)<threshold-1e-7):
            invalid.append(i)
    return invalid


def routific(template):
    data=json.loads(gzip.decompress(ORIGINAL.read_bytes()))
    coords=[(v["lat"],v["lng"]) for v in data["locations"]]
    fleet=data["vehicles"]
    depot=coords[fleet[0]["start_location"]]
    capacity=fleet[0]["capacity"]["load"]
    assert all(coords[v["start_location"]]==coords[v["end_location"]]==depot
               and v["shift_start_time"]==0 and v["shift_end_time"] is None
               and v["capacity"]=={"load":capacity} for v in fleet)
    nodes=[[0,0.,0.,0.,0.,0.,0.]]
    speed=template["config"]["routing"]["speed_km_per_min"]
    bounds=[]
    precision=1e-7
    p0=math.radians(depot[0])
    for i,v in enumerate(data["visits"][:N],1):
        lat,lon=coords[v["location"]]
        p1,dl=math.radians(lat),math.radians(lon-depot[1])
        dp=p1-p0
        radius=6371.0088*2*math.asin(math.sqrt(math.sin(dp/2)**2+math.cos(p0)*math.cos(p1)*math.sin(dl/2)**2))
        bearing=math.atan2(math.sin(dl)*math.cos(p1),math.cos(p0)*math.sin(p1)-math.sin(p0)*math.cos(p1)*math.cos(dl))
        w,=v["time_windows"]
        stop=[i,radius*math.sin(bearing),radius*math.cos(bearing),20000*v["demand"]["load"]/capacity,
              w["start"]/60,w["end"]/60,v["duration"]/60]
        nodes.append(stop)
        bounds.append(stop[5]+stop[6]+radius/speed)
    nodes[0][5]=max(bounds)+precision
    invalid=singletons(nodes,template)
    metadata=dict(mother=data["name"],source="Routific derived return bound",raw_visits=len(data["visits"]),
                  raw_depot_end=None,derived_depot_end=nodes[0][5],original_vehicle_count=len(fleet),
                  exact_singleton_conflicts=invalid)
    return nodes,metadata


def main():
    template=next(r for r in json.loads((STUDY/"all_panels_20261210/panel.json").read_text(encoding="utf-8"))
                  if r["case"]=="field_pb-0068_p1000")
    used_xl,used_gh=recorded_ids()
    accepted,log=[],[]
    def add(source,mother,nodes,provenance):
        data={k:template[k] for k in ("N","K","config","condition","economy")}
        data.update(case=f"quick_confirm_{mother.lower()}",group=source,source=source,mother=mother,
                    nodes=nodes,provenance=provenance)
        accepted.append(data)
    with tempfile.TemporaryDirectory(prefix="maskco_xltw_") as location:
        files=subprocess.check_output(["tar","-tf",str(XL)],text=True,encoding="utf-8").splitlines()
        if not all(re.fullmatch(r"XLTW-Test-n\d+\.vrp",f) for f in files):
            raise ValueError("Unexpected XLTW archive member")
        subprocess.run(["tar","-xf",str(XL),"-C",location],check=True)
        catalog={int(XL_ID.search(f)[1]):Path(location)/f for f in files}
        prior={}
        for i in sorted(used_xl&catalog.keys()):
            for n,coords in footprint(xltw(catalog[i].read_bytes())[1]).items():
                prior[f"XLTW-Test-n{i}/{n}"]=coords
        for lo,hi in ((1001,3000),(3000,7000),(7000,10002)):
            selected=0
            for i in sorted(k for k in catalog if lo<=k<hi and k not in used_xl):
                cap,raw=xltw(catalog[i].read_bytes())
                nodes=projected(raw,cap)
                matched=overlap(raw,prior)
                invalid=singletons(nodes,template)
                admitted=matched[0]<.10 and not invalid
                item=dict(mother=f"XLTW-Test-n{i}",source="XLTW-Test",source_stratum=f"{lo}-{hi-1}",
                          raw_visits=len(raw)-1,overlap=matched,exact_singleton_conflicts=invalid,admitted=admitted)
                log.append(item)
                if admitted:
                    add("XLTW-Test",item["mother"],nodes,item)
                    prior.update({f"XLTW-Test-n{i}/{k}":v for k,v in footprint(raw).items()})
                    selected+=1
                if selected==4:
                    break
    with ZipFile(GH) as archive:
        catalog={Path(name).stem.upper():homberger(archive.read(name)) for name in archive.namelist() if GH_ID.fullmatch(Path(name).stem)}
        previous={f"{m}/{n}":v for m in used_gh if m in catalog for n,v in footprint(catalog[m][1]).items()}
        for family in ("C1","C2","R1","R2","RC1","RC2"):
            for name in sorted((m for m in catalog if m.split("_")[0]==family and m not in used_gh),key=lambda m:int(m.rsplit("_",1)[1])):
                cap,raw=catalog[name]
                nodes=projected(raw,cap)
                matched=overlap(raw,previous)
                invalid=singletons(nodes,template)
                admitted=matched[0]<.10 and not invalid
                item=dict(mother=name,source="Homberger",source_stratum=family,raw_visits=len(raw)-1,
                          overlap=matched,exact_singleton_conflicts=invalid,admitted=admitted)
                log.append(item)
                if admitted:
                    add("Homberger",name,nodes,item)
                    previous.update({f"{name}/{k}":v for k,v in footprint(raw).items()})
                    break
    nodes,meta=routific(template)
    meta["admitted"]=not meta["exact_singleton_conflicts"]
    log.append(meta)
    if meta["admitted"]:
        add("Routific derived return bound",meta["mother"],nodes,meta)
    if not accepted:
        raise ValueError("No new thousand-customer instances passed admission")
    manifest=HERE/"routific_manifest.csv"
    latest=[]
    if manifest.exists():
        with manifest.open(encoding="utf-8-sig") as stream:
            latest=[r for r in DictReader(stream) if r["type"]=="cvrptw" and int(r["num_visits"])>=N]
    (HERE/"holdout_panel.json").write_text(json.dumps(accepted,allow_nan=False),encoding="utf-8")
    (HERE/"admission.json").write_text(json.dumps(dict(prior_xltw=sorted(used_xl),prior_homberger=sorted(used_gh),
        latest_routific_cvrptw_1000=latest,candidates=log,panel=[r["case"] for r in accepted]),ensure_ascii=False,indent=2),encoding="utf-8")
    print(Counter(r["source"] for r in accepted),[r["mother"] for r in accepted])


if __name__=="__main__":
    main()
