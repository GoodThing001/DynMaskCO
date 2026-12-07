"""Stage the registered inputs and operate only this research run on the 5090."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import sys

from host_access import HERE, ROOT, RUN, PYTHON, SESSION, connect, remote_python, transport

EXT = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem"
ARCHIVE = EXT / "results/static_delivery"
DEV = HERE.parents[1] / "current_state_economic_plan_20261117/B"
STAGES = {"train0":("train.py 0",3200),"train1":("train.py 1",3200),
          "A":("panel.py A",4800),"B":("panel.py B",3300),"strong":("strong.py",1600)}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def put(sftp, path, remote_name=None):
    sftp.put(str(path), RUN + "/" + (remote_name or path.name))


def first_stage(client):
    budget = read(HERE/"budget.json")
    if sum(budget["allocation_seconds"].values()) != budget["wall_seconds"]:
        raise ValueError("Budget does not close")
    catalogue = read(ARCHIVE/"fixed_adapt_repeat03_20261022/checkpoint_catalog.json")["checkpoints"]
    selected = {a["id"]:a for a in catalogue if a["id"] in ("f0_r0","f0_r1")}
    (HERE/"checkpoints.json").write_text(json.dumps(selected,indent=2),encoding="utf8")
    dev = read(DEV/"plan.json")
    entries = dev["derived_instances"]
    if sorted(int(k.split("_")[1][1:]) for k in entries) != budget["stage_A"]["geometries"]:
        raise ValueError("Wrong development panel")
    (HERE/"development.json").write_text(json.dumps(dict(derived_instances=entries,paths=dict(workspace=RUN)),indent=2),encoding="utf8")
    with client.open_sftp() as sf:
        sf.mkdir(RUN)
        for name in ("budget.json","checkpoints.json","development.json","train.py"):
            put(sf,HERE/name)
        put(sf,HERE.parent/"masked_loss_batch.py")
        put(sf,ARCHIVE/"algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/teachers.json")
        put(sf,DEV/"xtw_adapter.py")
        for entry in entries.values():
            put(sf, DEV/entry["file"],entry["file"])


def start(client, stage):
    budget = read(HERE/"budget.json")
    now = dt.datetime.now(dt.timezone.utc)
    remaining = int((dt.datetime.fromisoformat(budget["deadline_utc"].replace("Z","+00:00"))-now).total_seconds())
    if remaining < 120:
        raise RuntimeError("Campaign deadline")
    name, cap = STAGES[stage]
    cpus = read(HERE/"resource_preflight.json")["cpu_lightest"]
    cores = ",".join(map(str,cpus[:4] if stage.startswith("train") else cpus[:1]))
    env = "export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4 JAX_COMPILATION_CACHE_DIR="+shlex.quote(RUN+"/cache")
    job = "\n".join(["set -u","ulimit -c 0","unset STATIC_PROFIT_SCOPE_FILE","cd "+RUN,env,
                    "date -u +%FT%TZ > "+stage+".start",
                    f"timeout -k 5 {min(cap,remaining-20)} taskset -c {cores} {PYTHON} -B {name} > {stage}.log 2>&1",
                    "result=$?","echo $result > "+stage+".exit","exit $result"])
    path = HERE/(stage+".sh")
    path.write_bytes((job+"\n").encode("utf8"))
    with client.open_sftp() as sf:
        put(sf,path)
    session = SESSION+"_"+stage
    cmd = f"cd {RUN} && test ! -e {stage}.start && test ! -e {stage}.reserved && mkdir {stage}.reserved && tmux new-session -d -s {session} bash {stage}.sh"
    transport.remote_exec(client,cmd)
    print(json.dumps(dict(stage=stage,session=session,remaining_s=remaining,cap_s=min(cap,remaining-20),cpu=cores)))


def observe(client):
    code = """from pathlib import Path
import json
r=Path(%r)
o={}
for tag in %r:
 if (r/(tag+'.start')).exists():
  log=r/(tag+'.log')
  o[tag]=dict(start=(r/(tag+'.start')).read_text().strip(),exit=(r/(tag+'.exit')).read_text().strip() if (r/(tag+'.exit')).exists() else None,tail=log.open('rb').read()[-1100:].decode(errors='replace') if log.exists() else '')
print(json.dumps(o))""" % (RUN,list(STAGES))
    print(remote_python(client,code))


def recover(client):
    destination = HERE/"recovered"
    selection = """from pathlib import Path
import json
r=Path(%r)
def evidence(p):
 parts=p.relative_to(r).parts
 if 'cache' in parts:return False
 if 'strong_runtime' in parts:return ('outputs' in parts and (p.name in {'completion.json','failure.json','receipts.jsonl'} or p.name.endswith('_receipt.json') or p.name=='terminal.json.gz')) or p.name=='plan.json'
 return (p.suffix in {'.start','.exit','.log','.jsonl'} or ('checkpoint' in parts and p.name=='checkpoint.json') or p.name in {'completion.json','summary.json','mechanism.json','hardware.json'} or 'cells' in parts)
print(json.dumps([str(p.relative_to(r)) for p in r.rglob('*') if p.is_file() and evidence(p)]))""" % RUN
    names=json.loads(remote_python(client,selection))
    with client.open_sftp() as sf:
        for name in names:
            path=destination/name
            path.parent.mkdir(parents=True,exist_ok=True)
            sf.get(RUN+"/"+name,str(path))
    print(json.dumps(dict(files=len(names))))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["init","observe","recover","start","upload"])
    parser.add_argument("names",nargs="*")
    opt=parser.parse_args()
    with connect() as c:
        if opt.action=="init":
            first_stage(c)
        elif opt.action=="start":
            start(c,opt.names[0])
        elif opt.action=="observe":
            observe(c)
        elif opt.action=="recover":
            recover(c)
        else:
            with c.open_sftp() as s:
                for name in opt.names:
                    put(s,HERE/name)

