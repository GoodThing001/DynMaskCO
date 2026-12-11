"""Run the fixed model comparison after the external matrix has completed."""
import json
from pathlib import Path
import shlex
import sys
import time
from remote import HERE, TARGET, VENDOR, PYTHON, connect, remote_python, transport

def main():
    mode,attempt=sys.argv[1:]
    with connect() as client,client.open_sftp() as sftp:
        if mode=="inspect":
            print(remote_python(client,f"""from pathlib import Path
import psutil, json
p=Path({str(TARGET)!r})
for q in sorted((p/'models').glob('lane*.log')):
 s=q.read_text(errors='replace')
 tail=s[s.rfind('Traceback'):] if 'Traceback' in s else s
 if 'CUDA_ERROR_NO_DEVICE' not in tail or ('_p' in tail and 'worker(cpu)' in tail):
  print(q.name,tail[-1100:])
print('endpoints',len(list((p/'models').glob('*.json.gz'))),'RAM_free_GiB',round(psutil.virtual_memory().available/2**30))
print([(r.pid,r.status(),round(r.memory_info().rss/2**20),round(sum(r.cpu_times()[:2]))) for r in psutil.process_iter() if 'models.py' in ' '.join(r.info.get('cmdline') or [])][:32])
""".replace("psutil.process_iter()","psutil.process_iter(['cmdline'])")))
            return
        if mode=="run":
            cpus=json.loads((HERE/"resources01.json").read_text())["cpus"]
            for name in ("MODEL_COMPARISON.md","models.py"):
                sftp.put(str(HERE/name),str(TARGET/name))
            cmd=["env","CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",f"PYTHONPATH={VENDOR}",
                 "OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
                 PYTHON,"-B",str(TARGET/"models.py"),"batch",*map(str,cpus)]
            script=TARGET/f"models{attempt}.sh"
            with sftp.file(str(script),"wx") as f:
                f.write(f"cd {TARGET}\nwhile [ ! -f exit01 ]; do sleep 10; done\n"
                        f"if [ \"$(cat exit01)\" != 0 ]; then echo 2 > models{attempt}.exit; exit 2; fi\n"+
                        shlex.join(cmd)+f" > models{attempt}.log 2>&1\ncode=$?\necho $code > models{attempt}.exit\nexit $code\n")
            transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s",f"external_scale_models_{attempt}","bash",str(script)]))
        prior=None
        while True:
            value=json.loads(remote_python(client,f"""import json
from pathlib import Path
p=Path({str(TARGET)!r}); o=p/'models'; e=p/{('models'+attempt+'.exit')!r}
lines=[f.read_text(errors='replace') for f in o.glob('*.log')]
print(json.dumps(dict(completed=len(list(o.glob('*.json.gz'))),exit=e.read_text().strip() if e.exists() else None,
 errors=[s[s.rfind('Traceback'):][-1400:] for s in lines if 'Traceback' in s][:2])))"""))
            if value!=prior:
                print(json.dumps(value,ensure_ascii=True),flush=True)
                prior=value
            if value["exit"] is not None:
                break
            time.sleep(30)
        out=HERE/"models"
        out.mkdir(exist_ok=True)
        for name in sftp.listdir(str(TARGET/"models")):
            if name.endswith((".json.gz",".json",".log")):
                sftp.get(str(TARGET/"models"/name),str(out/name))
        if value["exit"]!="0":
            raise RuntimeError("Incomplete model comparison; accepted cells returned")
        print("Returned 144 model endpoints",flush=True)

if __name__=="__main__":
    main()
