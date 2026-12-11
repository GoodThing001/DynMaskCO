"""Restore pinned 100-customer baselines and qualify each through its native adapter."""
import argparse
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile
from random import Random

from legacy import CLASSICAL, METHODS, TRAINED
from server import DEST, HERE, host


PROJECT = HERE.parents[2]
BOTTLE = "research/paper_preparation_20261023/bottleneck_plan"
RECENT = f"{BOTTLE}/recent5_20261120"
EXT = "C-VRP_Cold-chainVehicleRoutingProblem"
WORKSPACE = DEST / "legacy_workspace"
WEIGHTS = host.BASE / "_weights_20261208"
BENCH = host.BASE / "_maskco_v2_20261208/round142_round157/bundle"
PY_NEURAL = "/home/hzeng/envs/cc_compare/bin/python"


def stage(client, sftp):
    source_items = ("neural_methods.py", "other_methods.py", "neural_mask_oracle.py", "recent_or.py",
                    "neural_assets/CaDA", "neural_assets/RouteFinder", "sources/MVMoE", "sources/RRNCO")
    archive = subprocess.check_output(["git", "archive", "3d7afdb7", *(f"{RECENT}/{n}" for n in source_items)], cwd=PROJECT)
    bindings = json.loads((PROJECT / BOTTLE / "maskco_cross_dataset_20261119/matrix.json").read_text())["bindings"]
    bound = {}
    links = {}
    for method in TRAINED:
        local_key = f"CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/outputs/{method}/epoch50.pt"
        bound[method] = dict(bindings[method], checkpoint=str(WEIGHTS/local_key))
    for name in ("neural_assets/CaDA/policy.pt", "neural_assets/RouteFinder/policy.pt",
                 "sources/MVMoE/pretrained/mvmoe_4e_n100/epoch-5000.pt", "sources/RRNCO/checkpoints/rcvrptw/epoch_199.ckpt"):
        links[f"recent/{name}"] = str(WEIGHTS/RECENT/name)
    for name in ("MASKCO_code", "CC_Compare"):
        links[name] = str(host.BASE/name)
    links[f"{EXT}/scripts/static_profit"] = str(BENCH/EXT/"scripts/static_profit")
    sftp.mkdir(str(WORKSPACE))
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"legacy_sources.tgz"
        with tarfile.open(path,"w:gz") as target, tarfile.open(fileobj=io.BytesIO(archive)) as upstream:
            for member in upstream:
                if member.isfile() and Path(member.name).suffix in (".py", ".json", ".md"):
                    content = upstream.extractfile(member).read()
                    source = "recent/" + member.name.removeprefix(RECENT+"/")
                    item = tarfile.TarInfo(source)
                    item.size=len(content)
                    target.addfile(item,io.BytesIO(content))
            for rel in ("project_paths.py", "comparison_methods/frozen_construct.py", "comparison_methods/construct_policies.py",
                        "comparison_methods_v2/policy_v2.py", "comparison_methods_v2/environment_v2.py"):
                name=f"{EXT}/scripts/{rel}"
                target.add(PROJECT/name,arcname=name)
            candidate = PROJECT / "research/paper_preparation_20261023/method_synthesis_20261118/unified_comparison/worker.py"
            target.add(candidate,arcname="trained_native.py")
        sftp.put(str(path),str(WORKSPACE/"sources.tgz"))
    sftp.put(str(HERE/"legacy.py"),str(DEST/"legacy.py"))
    host.transport.remote_exec(client,f"cd {shlex.quote(str(WORKSPACE))} && tar -xzf sources.tgz")
    missing = json.loads(host.remote_python(client,f"""
from pathlib import Path
import json
root=Path({str(WORKSPACE)!r})
links={links!r}
bindings={bound!r}
missing=[]
for key,value in links.items():
    p=root/key
    p.parent.mkdir(parents=True,exist_ok=True)
    if not Path(value).exists():missing.append(key)
    else:p.symlink_to(value)
for key,value in bindings.items():
    if not Path(value['checkpoint']).is_file():missing.append(key+': checkpoint')
(root/'bindings.json').write_text(json.dumps(bindings))
print(json.dumps(missing))
"""))
    print("Missing assets:", missing, flush=True)


def program(core, method, entry, case, seconds, dest):
    interpreter=host.PYTHON if method in (*CLASSICAL,*TRAINED,"PyVRP_legacy") else PY_NEURAL
    return ["timeout","-k","5","150","taskset","-c",str(core),"env",
            "CUDA_VISIBLE_DEVICES=","OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1",
            "NUMBA_NUM_THREADS=1","JAX_PLATFORMS=cpu",f"PYTHONPATH={host.VENDOR}",interpreter,"-B",str(entry),
            method,case,str(seconds),str(dest)]


def launch(client,sftp,methods=METHODS,name="legacy_qualification",entry=DEST/"legacy.py"):
    r=json.loads(host.remote_python(client,host.RESOURCE))
    busy=set(json.loads((HERE/"resources_run01.json").read_text())["cores"]) if (HERE/"resources_run01.json").is_file() else set()
    cores=[x["cpu"] for x in r["cores"] if x["max_sibling_load"]<35]
    cores=[c for c in cores if c not in busy and c>=16][:6]
    if not cores:
        raise RuntimeError("No idle qualification core")
    results=DEST/name
    sftp.mkdir(str(results))
    lines=[]
    for i,method in enumerate(methods):
        argv=program(cores[i%len(cores)],method,entry,"fresh_xltw-test-n1654_p100",8,results/f"{method}.json.gz")
        lines.append(f"( {shlex.join(argv)} > {results}/{method}.log 2>&1; echo $? > {results}/{method}.exit ) &")
        if i%len(cores)==len(cores)-1:
            lines.append("wait")
    path=results/"run.sh"
    with sftp.file(str(path),"wx") as f:
        f.write("\n".join([*lines,"wait",f"touch {results}/finished"]) + "\n")
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s",f"maskco_1210_{name}","bash",str(path)]))
    print("100-customer qualification submitted",cores,flush=True)


def collect(client,sftp,name):
    r=DEST/name
    state=json.loads(host.remote_python(client,f"""
from pathlib import Path
import json
p=Path({str(r)!r})
print(json.dumps(dict(finished=(p/'finished').is_file(), outcomes={{f.stem:f.read_text().strip() for f in p.glob('*.exit')}})))
"""))
    print(state,flush=True)
    if state["finished"]:
        dest=HERE/name
        dest.mkdir(exist_ok=True)
        for name in sftp.listdir(str(r)):
            if name.endswith((".log",".exit",".json.gz")):
                sftp.get(str(r/name),str(dest/name))


def recover_missing(client,sftp):
    restored = WORKSPACE/"restored"
    sftp.mkdir(str(restored))
    with tempfile.TemporaryDirectory() as d:
        archive=Path(d)/"additional_sources.tgz"
        with tarfile.open(archive,"w:gz") as bundle:
            for method in ("POMO","AttentionModel"):
                name=f"CC_Compare/models/{method}"
                for path in (PROJECT/name).rglob("*.py"):
                    bundle.add(path,arcname=path.relative_to(PROJECT).as_posix(),recursive=False)
        sftp.put(str(archive),str(restored/"additional_sources.tgz"))
    host.transport.remote_exec(client,f"cd {shlex.quote(str(restored))} && tar -xzf additional_sources.tgz")
    entry=DEST/"legacy_recovered.py"
    sftp.put(str(HERE/"legacy.py"),str(entry))
    launch(client,sftp,(*CLASSICAL,"POMO","AttentionModel"),"legacy_qualification02",entry)


def launch_full(client,sftp):
    results = DEST/"legacy60"
    status = json.loads(host.remote_python(client,f"""
from pathlib import Path
import json
p=Path({str(DEST)!r})
a=p/'legacy_qualification'; b=p/'legacy_qualification02'
passed={{f.stem for d in (a,b) for f in d.glob('*.exit') if f.read_text().strip()=='0'}}
print(json.dumps(dict(done=all((d/'finished').exists() for d in (a,b)),passed=sorted(passed))))
"""))
    if not status["done"] or set(status["passed"])!=set(METHODS):
        raise RuntimeError(f"Historical baseline qualification is incomplete: {status}")
    primary_cores=set(json.loads((HERE/"resources_run01.json").read_text())["cores"])
    resource=json.loads(host.remote_python(client,host.RESOURCE))
    candidates=[x["cpu"] for x in resource["cores"] if x["cpu"] not in primary_cores and x["max_sibling_load"]<35]
    cores=candidates[:min(20,int((resource["available_ram_GiB"]-10)//3))]
    if len(cores)<3 or resource["free_disk_GiB"]<4:
        raise RuntimeError("Insufficient capacity on physical cores outside the primary job")
    cases=[r["case"] for r in json.loads((HERE/"panel.json").read_text(encoding="utf-8")) if r["N"]==100]
    Random(74701).shuffle(cases)
    entry=DEST/"legacy_final.py"
    sftp.put(str(HERE/"legacy.py"),str(entry))
    sftp.mkdir(str(results))
    master=[]
    for i,core in enumerate(cores):
        lane=results/f"lane{i}.sh"
        rows=[]
        for case in cases[i::len(cores)]:
            names=list(METHODS)
            Random(74701+sum((j+1)*ord(c) for j,c in enumerate(case))).shuffle(names)
            for method in names:
                key=f"{case}_{method}"
                argv=program(core,method,entry,case,60,results/f"{key}.json.gz")
                rows.append(f"{shlex.join(argv)} > {results}/{key}.log 2>&1\ncode=$?\nif [ $code -ne 0 ]; then echo $code > {results}/{key}.exit; fi")
        with sftp.file(str(lane),"wx") as f:
            f.write("\n".join(rows)+"\n")
        master.append(f"timeout -k 15 12600 bash {lane} > {results}/lane{i}.log 2>&1 &")
    script=results/"run.sh"
    with sftp.file(str(script),"wx") as f:
        f.write("\n".join([*master,"wait",f"touch {results}/finished"])+"\n")
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco_1210_legacy60","bash",str(script)]))
    receipt=dict(cases=len(cases),methods=len(METHODS),expected=len(cases)*len(METHODS),cores=cores)
    (HERE/"resources_legacy60.json").write_text(json.dumps(receipt,indent=2))
    print(receipt,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("recover-and-qualify","recover-missing","launch-full","collect","collect02","collect-full"))
    a=p.parse_args()
    with host.connect() as c,c.open_sftp() as s:
        if a.action=="recover-and-qualify":
            stage(c,s)
            launch(c,s)
        elif a.action=="recover-missing":
            recover_missing(c,s)
        elif a.action=="launch-full":
            launch_full(c,s)
        else:
            collect(c,s,{"collect02":"legacy_qualification02","collect-full":"legacy60"}.get(a.action,"legacy_qualification"))
