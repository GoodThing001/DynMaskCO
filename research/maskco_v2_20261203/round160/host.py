"""Launch or observe the separate cached-repair development batch."""
from pathlib import Path
import json
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"external_scale01"))
from remote import BASE,VENDOR,PYTHON,RESOURCE,connect,remote_python,transport
transport.LOCAL=HERE
TARGET=BASE/"_maskco_v2_20261208/round160_1000"
DEADLINE=1796809039

def state(client,attempt):
    return json.loads(remote_python(client,f"""from pathlib import Path
import json
p=Path({str(TARGET)!r}); e=p/'exit{attempt}'
errors=[]
for log in p.glob('*/lane*_{attempt}.log'):
 tail=log.read_text(errors='replace').split('Traceback (most recent call last):')[-1]
 if 'Error:' in tail and 'CUDA_ERROR_NO_DEVICE' not in tail:
  errors.append((log.name,tail[-850:]))
print(json.dumps(dict(gate=len(list((p/'gate').glob('*.json.gz'))),cells=len(list((p/'paired').glob('*.json.gz'))), exit=e.read_text().strip() if e.exists() else None,
 errors=errors[:3],driver=(p/'driver{attempt}.log').read_text()[-1000:] if e.exists() else '')))"""))

def main():
    mode,attempt=sys.argv[1:3]
    with connect() as client,client.open_sftp() as sftp:
        if mode=="run":
            seconds=int(DEADLINE-time.time())
            if seconds<600:
                raise RuntimeError("Too little time for a full paired batch before the four-hour cutoff")
            res=json.loads(remote_python(client,RESOURCE))
            cpus=[r["cpu"] for r in res["cores"] if r["max_sibling_load"]<40][:16]
            cpus=cpus[:max(0,int((res["available_ram_GiB"]-6)//3))]
            if not cpus or res["free_disk_GiB"]<2:
                raise RuntimeError("Insufficient physical cores, memory or disk")
            if attempt=="01":
                sftp.mkdir(str(TARGET))
                (HERE/"resources.json").write_text(json.dumps(dict(cpus=cpus,resources=res),indent=2))
            else:
                old=state(client,f"{int(attempt)-1:02}")
                if old["exit"] in (None,"0"):
                    raise RuntimeError("Previous job has not failed")
                cpus=json.loads((HERE/"resources.json").read_text())["cpus"]
            for name in ("PROTOCOL.md","trial.py","regret.cpp"):
                sftp.put(str(HERE/name),str(TARGET/name))
            cmd=["timeout","-k","10",str(seconds-30),"env",f"ROUND160_ATTEMPT={attempt}","CUDA_VISIBLE_DEVICES=",
                 "JAX_PLATFORMS=cpu",f"PYTHONPATH={VENDOR}","MKL_NUM_THREADS=1","OMP_NUM_THREADS=1",
                 "OPENBLAS_NUM_THREADS=1","NUMBA_NUM_THREADS=1",PYTHON,"-B",str(TARGET/"trial.py"),"batch",*map(str,cpus)]
            script=TARGET/f"run{attempt}.sh"
            with sftp.file(str(script),"wx") as f:
                f.write(shlex.join(cmd)+f" > {TARGET}/driver{attempt}.log 2>&1\nrc=$?\necho $rc > {TARGET}/exit{attempt}\nexit $rc\n")
            transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco_cached_"+attempt,"bash",str(script)]))
            print("Physical CPUs",cpus,flush=True)
        old=None
        while True:
            record=state(client,attempt)
            if record!=old:
                print(json.dumps(record,ensure_ascii=True),flush=True)
                old=record
            if record["exit"] is not None:
                break
            time.sleep(24)
        (HERE/f"exit{attempt}.json").write_text(json.dumps(record))
        for folder in ("gate","paired"):
            local=HERE/folder
            local.mkdir(exist_ok=True)
            try:
                names=sftp.listdir(str(TARGET/folder))
            except FileNotFoundError:
                continue
            for n in names:
                if n.endswith(".json.gz") or (record["exit"]!="0" and n.endswith(f"_{attempt}.log")):
                    sftp.get(str(TARGET/folder/n),str(local/n))
        if record["exit"]!="0":
            raise RuntimeError("Incomplete development comparison")

if __name__=="__main__":
    main()
