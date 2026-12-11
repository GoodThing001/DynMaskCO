"""Run and retrieve the thousand-customer comparison in an isolated Linux directory."""
import json
from pathlib import Path
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"external_scale01"))
from remote import BASE,VENDOR,PYTHON,RESOURCE,connect,remote_python,transport
TARGET=BASE/"_maskco_v2_20261208/round158_1000"
transport.LOCAL=HERE

def state(client,attempt):
    return json.loads(remote_python(client,f"""import json
from pathlib import Path
p=Path({str(TARGET)!r}); e=p/'exit{attempt}'
def err(f):
 s=f.read_text(errors='replace')
 if 'Traceback' not in s:return ''
 s=s[s.rfind('Traceback'):]
 return '' if 'CUDA_ERROR_NO_DEVICE' in s else s[-1000:]
print(json.dumps(dict(gate=len(list((p/'gate').glob('*.json.gz'))),paired=len(list((p/'paired').glob('*.json.gz'))),
 exit=e.read_text().strip() if e.exists() else None,errors=[(f.name,t) for f in p.glob('*/lane*_{attempt}.log') if (t:=err(f))][:2],
 driver=(p/'driver{attempt}.log').read_text()[-600:] if e.exists() else '')))"""))

def main():
    mode,attempt=sys.argv[1:]
    with connect() as client,client.open_sftp() as sftp:
        if mode=="gate":
            files=[n for n in sftp.listdir(str(TARGET/"gate")) if n.endswith(".json.gz")]
            if len(files)!=8:
                raise RuntimeError("The fixed-parent diagnostic is incomplete")
            (HERE/"gate").mkdir(exist_ok=True)
            for n in files:
                sftp.get(str(TARGET/"gate"/n),str(HERE/"gate"/n))
            return
        if mode=="run":
            res=json.loads(remote_python(client,RESOURCE))
            cpus=[r["cpu"] for r in res["cores"] if r["max_sibling_load"]<40][:16]
            cpus=cpus[:max(0,int((res["available_ram_GiB"]-6)//3))]
            if not cpus or res["free_disk_GiB"]<2:
                raise RuntimeError("Insufficient free physical-core, memory or disk resources")
            if attempt=="01":
                sftp.mkdir(str(TARGET))
                (HERE/"resources.json").write_text(json.dumps(dict(cpus=cpus,resources=res),indent=2))
            else:
                prev=state(client,f"{int(attempt)-1:02}")
                if prev["exit"] in (None,"0"):
                    raise RuntimeError("Previous job has not failed")
                cpus=json.loads((HERE/"resources.json").read_text())["cpus"]
            for name in ("PROTOCOL.md","heat.py","trace.py","trial.py"):
                sftp.put(str(HERE/name),str(TARGET/name))
            cmd=["env",f"ROUND158_ATTEMPT={attempt}","CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",f"PYTHONPATH={VENDOR}",
                 "OMP_NUM_THREADS=1","MKL_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
                 PYTHON,"-B",str(TARGET/"trial.py"),"batch",*map(str,cpus)]
            script=TARGET/f"run{attempt}.sh"
            with sftp.file(str(script),"wx") as f:
                f.write(shlex.join(cmd)+f" > {TARGET}/driver{attempt}.log 2>&1\nrc=$?\necho $rc > {TARGET}/exit{attempt}\nexit $rc\n")
            transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco_1000_heat_"+attempt,"bash",str(script)]))
            print("Physical CPUs",cpus,flush=True)
        last=None
        while True:
            s=state(client,attempt)
            if s!=last:
                print(json.dumps(s,ensure_ascii=True),flush=True)
                last=s
            if s["exit"] is not None:
                break
            time.sleep(24)
        for group in ("gate","paired"):
            local=HERE/group
            local.mkdir(exist_ok=True)
            try:
                names=sftp.listdir(str(TARGET/group))
            except FileNotFoundError:
                continue
            for name in names:
                if name.endswith(".json.gz") or (s["exit"]!="0" and name.endswith(".log")):
                    sftp.get(str(TARGET/group/name),str(local/name))
        if s["exit"]!="0":
            raise RuntimeError("Worker failure; completed records retrieved")
        print("Eight diagnostics and eighty paired endpoints returned",flush=True)

if __name__=="__main__":
    main()
