"""Collect only source instances and verify the prespecified geometric separation."""
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
import zipfile

HERE=Path(__file__).resolve().parent
B=HERE.parent
OLD=B/"maskco_cross_dataset_20261119"
XTW=[251,256,261,266,270,275,280,284,289,294]
GROUPS=["C1","C2","R1","R2","RC1","RC2"]

def raw(path,url):
    if not path.exists():
        with urlopen(Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=35) as response:
            data=response.read()
        path.write_bytes(data)
    return path.read_bytes()

def gh(raw):
    lines=raw.decode("ascii").splitlines()
    cap=int(next(l.split()[1] for l in lines if len(l.split())==2 and l.split()[0].isdigit()))
    rows=[list(map(float,l.split())) for l in lines if len(l.split())==7 and l.split()[0].isdigit()]
    return cap,rows

def xtw(raw):
    text=raw.decode("utf8").strip()
    parts=re.split(r"(?m)^\s*([A-Z_]+_SECTION)\s*$",text)
    fields=dict((k.strip(),v.strip()) for line in parts[0].splitlines() if ":" in line for k,v in [line.split(":",1)])
    secs={}
    for name,data in zip(parts[1::2],parts[2::2]):
        secs[name]={int(z[0]):list(map(float,z[1:])) for line in data.splitlines() if (z:=line.split()) and z[0].isdigit()}
    nodes=[]
    for i in range(1,int(fields["DIMENSION"])+1):
        nodes.append([i-1,*secs["NODE_COORD_SECTION"][i],*secs["DEMAND_SECTION"][i],
                      *secs["TIME_WINDOW_SECTION"][i],*secs["SERVICE_TIME_SECTION"][i]])
    return fields["NAME"],float(fields["CAPACITY"]),nodes

def coordinates(nodes):
    return tuple(sorted((float(r[1]),float(r[2])) for r in nodes[:101]))

def serial(data):
    return json.dumps(data,ensure_ascii=False,indent=2).encode("utf8")

def prepare():
    sources=HERE/"validation_sources";sources.mkdir(exist_ok=True)
    inputs=HERE/"validation_inputs";inputs.mkdir(exist_ok=True)
    previous=set()
    for p in B.glob("**/originals/XTW-n*.vrp"):
        _,_,nodes=xtw(p.read_bytes())
        previous.add(coordinates(nodes))
    with zipfile.ZipFile(OLD/"sources/homberger200.zip") as archive:
        for g in GROUPS:
            for i in (1,2):
                _,nodes=gh(archive.read(f"{g}_2_{i}.TXT"))
                previous.add(coordinates(nodes))
    entries={};metadata={};urls={}
    def add(case,name,dataset,cap,rows,source_bytes,url):
        coords=coordinates(rows)
        if len(rows)<101 or [r[0] for r in rows]!=list(range(len(rows))) or coords in previous:
            raise ValueError(f"Geometry overlaps development or input is incomplete: {case}")
        scale=1440/rows[0][5];mass=20000/cap
        geo=hashlib.sha256(json.dumps(coords,separators=(",",":")).encode()).hexdigest()
        payload=dict(case=case,source_name=name,source_capacity=cap,source_horizon=rows[0][5],time_coordinate_scale=scale,demand_scale=mass,
                     source_sha256=hashlib.sha256(source_bytes).hexdigest(),selected_source_ids=list(range(1,102)) if name.startswith("XTW") else list(range(101)),
                     nodes=[[i,r[1]*scale,r[2]*scale,r[3]*mass,r[4]*scale,r[5]*scale,r[6]*scale] for i,r in enumerate(rows[:101])])
        path=inputs/(case+".json");content=serial(payload);path.write_bytes(content)
        entries[case]=dict(file="validation_inputs/"+path.name,geometry_sha256=geo,sha256=hashlib.sha256(content).hexdigest())
        metadata[case]=dict(dataset=dataset,geometry=geo)
        urls[case]=url
    for i,n in enumerate(XTW):
        url=f"https://galgos.inf.puc-rio.br/cvrplib/en/download/instance/{768+i}"
        data=raw(sources/f"XTW-n{n}.vrp",url)
        name,cap,rows=xtw(data)
        if name!=f"XTW-n{n}" or len(rows)!=n:
            raise ValueError("Source ID mismatch")
        add(f"xtw_n{n}_p100",name,"XTW-p100",cap,rows,data,url)
    for group_id,group in enumerate(GROUPS):
        for i in (1,2):
            name=f"{group}_4_{i}"
            url=f"https://galgos.inf.puc-rio.br/cvrplib/en/download/instance/{495+10*group_id+i}"
            content=raw(sources/(name+".TXT"),url)
            cap,rows=gh(content)
            if len(rows)!=401 or content.decode("ascii").split()[0].upper()!=name:raise ValueError(name)
            add("gh_"+name.lower()+"_p100",name,"GH-p100",cap,rows,content,url)
    fold_path=HERE.parents[3]/"C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json"
    fold=json.loads(fold_path.read_text())["folds"][0]
    assert fold["test"]==[f"c10{i}" for i in range(5,10)] and not set(fold["test"]) & set(fold["train"]+fold["validation"])
    for case in fold["test"]:
        metadata[case]=dict(dataset="VRPTWQ-C1",geometry=fold["test_geometry"])
    report=dict(cases=metadata,derived_instances=entries,sources=urls,
                previous_external_coordinate_sets=len(previous),status="METADATA_ONLY")
    (HERE/"heldout_sources.json").write_bytes(serial(report))
    print({d:len({v["geometry"] for v in metadata.values() if v["dataset"]==d}) for d in {x["dataset"] for x in metadata.values()}})
if __name__=="__main__":
    prepare()
