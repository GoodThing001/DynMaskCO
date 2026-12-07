"""Start or collect only the conditional, second decoder trial."""
import datetime as dt
import json
from pathlib import Path
import shlex
import sys

LOCAL=Path(__file__).resolve().parent
FIRST=LOCAL.parent/"run01"
sys.path.insert(0,str(FIRST))
from host_access import RUN,PYTHON,connect,remote_python,transport
transport.LOCAL=LOCAL
REMOTE=RUN+"/decoder_fallback"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stage(client):
    closed=read(FIRST/"campaign_close.json")
    if closed["status"]!="STOP_A_GATE" or "train1" in closed["state"]:
        raise ValueError("Fallback trigger not reached")
    plan=read(LOCAL/"plan.json")
    deadline=dt.datetime.fromisoformat(plan["ceiling"]["deadline_utc"].replace("Z","+00:00"))
    remaining=(deadline-dt.datetime.now(dt.timezone.utc)).total_seconds()
    cap=plan["ceiling"]["stage_protection_s"]
    import time
    probe="""import json,subprocess,psutil,shutil
free=subprocess.check_output(['nvidia-smi','-i','0','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True)
print(json.dumps(dict(gpu_free_MiB=int(free.strip()),ram_GiB=psutil.virtual_memory().available//2**30,disk_GiB=shutil.disk_usage(%r).free//2**30)))""" % RUN
    while remaining >= cap+30:
        resources=json.loads(remote_python(client,probe))
        with (LOCAL/"resource_admission.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),**resources))+"\n")
        if resources["gpu_free_MiB"]>=5120 and resources["ram_GiB"]>=8 and resources["disk_GiB"]>=4:
            break
        time.sleep(45)
        remaining=(deadline-dt.datetime.now(dt.timezone.utc)).total_seconds()
    else:
        raise TimeoutError("Decoder panel and recovery cannot fit in the original budget")
    cpu=read(FIRST/"resource_preflight.json")["cpu_lightest"][0]
    env="export CUDA_VISIBLE_DEVICES=0 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4 JAX_COMPILATION_CACHE_DIR="+RUN+"/cache"
    script="\n".join(["set -u","ulimit -c 0","cd "+REMOTE,"unset STATIC_PROFIT_SCOPE_FILE",env,
          "date -u +%FT%TZ > started","timeout -k 5 "+str(cap)+" taskset -c "+str(cpu)+" "+PYTHON+" -B run_midpoint.py > run.log 2>&1",
          "result=$?","echo $result > run.exit","exit $result"])+"\n"
    (LOCAL/"job.sh").write_bytes(script.encode())
    with client.open_sftp() as sf:
        sf.mkdir(REMOTE)
        for name in ("midpoint.py","run_midpoint.py","plan.json","job.sh"):
            sf.put(str(LOCAL/name),REMOTE+"/"+name)
    transport.remote_exec(client,"cd "+REMOTE+" && mkdir reserved && tmux new-session -d -s maskco_reconstruction_midpoint_20261118 bash job.sh")
    print(json.dumps(dict(start="SUBMITTED",scope="CONDITIONAL_DECODER",cap_s=cap,cpu=cpu)))


def status(client):
    code="""from pathlib import Path
import json
r=Path(%r)
p=r/"outputs"/"progress.jsonl"
end=r/"run.exit"
log=r/"run.log"
print(json.dumps(dict(start=(r/"started").read_text().strip() if (r/"started").exists() else None,
 exit=end.read_text().strip() if end.exists() else None,
 latest=json.loads(p.read_text().splitlines()[-1]) if p.exists() else None,
 log_tail=log.read_text()[-1300:] if end.exists() and end.read_text().strip()!='0' else None)))""" % REMOTE
    return json.loads(remote_python(client,code))


def recover(client,state):
    paths=json.loads(remote_python(client,"from pathlib import Path\nimport json\nr=Path("+repr(REMOTE)+")\nprint(json.dumps([str(x.relative_to(r)) for x in r.rglob('*') if x.is_file() and ('outputs' in x.parts or x.name in ('run.log','started','run.exit'))]))"))
    with client.open_sftp() as sf:
        for rel in paths:
            dest=LOCAL/"recovered"/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            sf.get(REMOTE+"/"+rel,str(dest))
    out=dict(state=state,recovered_files=len(paths),closed_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    if state["exit"]=="0":
        summary=read(LOCAL/"recovered/outputs/summary.json")
        out["status"]="PASS_DECODER_DEVELOPMENT" if summary["pass_gate"] else "STOP_DECODER_GATE"
    else:
        out["status"]="NOT_COMPLETE"
    with (LOCAL/"campaign_close.json").open("x",encoding="utf8") as stream:json.dump(out,stream,indent=2)
    print(json.dumps(out))


if __name__=="__main__":
    action=sys.argv[1]
    if action=="start":
        with connect() as c:stage(c)
    elif action=="observe":
        with connect() as c:print(json.dumps(status(c)))
    elif action=="follow":
        import time
        while True:
            try:
                with connect() as c:
                    s=status(c)
                    if s["exit"] is not None:
                        recover(c,s)
                        break
            except (OSError,EOFError,TimeoutError) as e:
                print(str(e),flush=True)
            time.sleep(45)
    else:
        raise ValueError("Expected start, observe or follow")

