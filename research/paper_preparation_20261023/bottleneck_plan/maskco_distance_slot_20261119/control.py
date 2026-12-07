"""Stage, observe and recover one frozen MASKCO experiment on the research host."""
import datetime as dt
import json
from pathlib import Path
import shlex
import sys
import tarfile
import time

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"maskco_masked_reconstruction_20261118"
sys.path.insert(0,str(OLD/"run01"))
from host_access import PROJECT,PYTHON,connect,remote_python,transport
transport.LOCAL=HERE
RUN=PROJECT+"/_maskco_distance_slot_20261119"
SESSION="maskco_distance_slot_20261119"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def probe():
    with connect() as c:
        code="""from pathlib import Path
import json,os,psutil,shutil,subprocess
r=Path(%r)
p=r/'_maskco_reconstruction_balance_20261118'
samples=psutil.cpu_percent(interval=1,percpu=True)
available=sorted(os.sched_getaffinity(0))
cpu=0 if 0 in available and samples[0]<15 else min(available,key=lambda i:samples[i])
g=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True)
print(json.dumps(dict(cpu=cpu,load=samples[cpu],gpus=g.splitlines(),free_disk_GiB=shutil.disk_usage(r).free//2**30,ram_GiB=psutil.virtual_memory().available//2**30,source_files={k:(p/k).is_file() for k in ['train.py','panel.py','references.json','checkpoints.json']},run_exists=Path(%r).exists())))"""%(PROJECT,RUN)
        info=json.loads(remote_python(c,code))
    (HERE/"resources.json").write_text(json.dumps(info,indent=2),encoding="utf8")
    print(json.dumps(info))


def prepare_inputs():
    spec=read(HERE/"protocol.json");entries={};files={}
    sources=[HERE.parent/"current_state_economic_plan_20261117/B",HERE.parent/"autonomous_timewindow_throughput_20261117/C",HERE.parent/"gap_diagnosis_and_validation_plan_20261118/C"]
    panels=[spec["dev"]]+spec["confirmation_panels"]
    for src,order in zip(sources,panels):
        source_records=read(src/"plan.json")["derived_instances"]
        found=sorted(int(k.split("_")[1][1:]) for k in source_records)
        if found!=order:raise ValueError(f"Geometry list differs in {src.name}: {found}")
        for name,row in source_records.items():
            if row["geometry_sha256"] in {r["geometry_sha256"] for r in entries.values()}:
                raise ValueError("Geometry overlap between separate panels")
            path=src/row["file"]
            if not path.is_file():raise FileNotFoundError(path)
            entries[name]=row;files[row["file"]]=path
    if len(files)!=len(entries):raise ValueError("Input filename collision")
    (HERE/"inputs.json").write_text(json.dumps(dict(derived_instances=entries,paths=dict(workspace=RUN)),indent=2),encoding="utf8")
    return files


def submit():
    files=prepare_inputs()
    res=read(HERE/"resources.json");cfg=read(HERE/"protocol.json")
    if res["run_exists"] or not all(res["source_files"].values()):raise ValueError("Unexpected execution workspace")
    idx,name,free,util=[s.strip() for s in res["gpus"][0].split(",")]
    if int(free)<5120 or res["ram_GiB"]<8 or res["free_disk_GiB"]<4:raise RuntimeError("Shared resource admission")
    remain=int((dt.datetime.fromisoformat(cfg["deadline_utc"])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    if remain<600:raise TimeoutError("Deadline")
    script="\n".join(["set -u","cd "+RUN,"ulimit -c 0","unset STATIC_PROFIT_SCOPE_FILE",
        f"export CUDA_VISIBLE_DEVICES={int(idx)} JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1",
        "date -u +%FT%TZ > started.txt",f'timeout -k 5 {remain-20} taskset -c {int(res["cpu"])} {PYTHON} -B worker.py > worker.log 2>&1',
        'rc=$?','echo "$rc" > run.exit','exit "$rc"'])+"\n"
    (HERE/"job.sh").write_bytes(script.encode())
    for k in ["protocol.json","inputs.json","operators.py","worker.py","decisions.py","job.sh"]:files[k]=HERE/k
    files["base_inputs.py"]=OLD/"inference_inputs/base_inputs.py"
    files["xtw_adapter.py"]=HERE.parent/"current_state_economic_plan_20261117/B/xtw_adapter.py"
    with connect() as c:
        with c.open_sftp() as s:
            s.mkdir(RUN)
            for rel,src in files.items():s.put(str(src),RUN+"/"+rel)
        limit=shlex.quote(RUN)
        transport.remote_exec(c,"cd "+limit+" && mkdir submitted && tmux new-session -d -s "+SESSION+" bash job.sh")
    print(json.dumps(dict(status="STARTED",remote=RUN,cpu=res["cpu"],max_remaining_s=remain)))


def observe(c):
    code="""from pathlib import Path
import json
p=Path(%r);progress=p/'out/progress.jsonl';log=p/'worker.log'
lines=progress.read_text().splitlines() if progress.is_file() else []
print(json.dumps(dict(exit=(p/'run.exit').read_text().strip() if (p/'run.exit').exists() else None,latest=json.loads(lines[-1]) if lines else None,tail=log.read_text()[-1500:] if (p/'run.exit').exists() and (p/'run.exit').read_text().strip()!='0' else None)))"""%RUN
    return json.loads(remote_python(c,code))


def collect(c):
    dest=HERE/"recovered";dest.mkdir(exist_ok=True)
    transport.remote_exec(c,"cd "+shlex.quote(RUN)+" && tar -czf delivery.tar.gz out started.txt run.exit worker.log")
    with c.open_sftp() as sf:sf.get(RUN+"/delivery.tar.gz",str(dest/"delivery.tar.gz"))
    with tarfile.open(dest/"delivery.tar.gz","r:gz") as tar:
        for part in tar.getmembers():
            target=(dest/part.name).resolve()
            if not target.is_relative_to(dest.resolve()) or not (part.isfile() or part.isdir()):raise ValueError("Unexpected delivery member")
        tar.extractall(dest)
    print(json.dumps(dict(exit=(dest/"run.exit").read_text().strip(),cells=len(list((dest/"out/cells").glob("*.json"))))),flush=True)


if __name__=="__main__":
    action=sys.argv[1]
    if action=="probe":probe()
    elif action=="submit":submit()
    elif action=="inputs":print(len(prepare_inputs()))
    elif action=="observe":
        with connect() as c:print(json.dumps(observe(c)))
    elif action=="follow":
        while True:
            try:
                with connect() as c:
                    state=observe(c)
                    if state["exit"] is not None:
                        collect(c)
                        break
            except (TimeoutError,OSError,EOFError) as e:print(str(e),flush=True)
            time.sleep(45)
    else:raise ValueError(action)

