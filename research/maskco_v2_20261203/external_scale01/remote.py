"""Stage and observe the external benchmark in its own 5090 project directory."""
from pathlib import Path, PurePosixPath
import json
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round15"))
from deploy_smoke import connect,remote_python,mkdir,RESOURCE,transport,PYTHON
transport.LOCAL=HERE
BASE=PurePosixPath("/home/hzeng/project/MASKCO-Main")
TARGET=BASE/"_maskco_v2_20261208/external_scale01"
VENDOR=TARGET.parent/"round142_round157/vendor"
NDS=HERE.parents[2]/"research/paper_preparation_20261023/bottleneck_plan/maskco_cross_dataset_20261119"

def status(client,attempt):
    return json.loads(remote_python(client,f"""from pathlib import Path
import json
p=Path({str(TARGET)!r})
m=p/('smoke'+{attempt!r})
d=p/'development'
e=p/{('exit'+attempt)!r}
print(json.dumps(dict(smoke=len(list(m.glob('*.json.gz'))),completed=len(list(d.glob('*.json.gz'))),
 exit=e.read_text().strip() if e.exists() else None,
 errors=[w.read_text(errors='replace')[-1500:] for w in list(m.glob('*.log'))+list(d.glob('*.log')) if 'Traceback' in w.read_text(errors='replace')][:3],
 driver=(p/{('driver'+attempt+'.log')!r}).read_text()[-800:] if e.exists() else '')))"""))

def main():
    mode,attempt=sys.argv[1:]
    with connect() as client,client.open_sftp() as sftp:
        if mode=="run":
            if attempt=="01":
                sftp.mkdir(str(TARGET))
            elif status(client,f"{int(attempt)-1:02}")["exit"] in (None,"0"):
                raise RuntimeError("A new functional qualification requires a previous failed attempt")
            resources=json.loads(remote_python(client,RESOURCE))
            cpus=[r["cpu"] for r in resources["cores"] if r["max_sibling_load"]<40][:24]
            if len(cpus)<3 or resources["available_ram_GiB"]<len(cpus)*2.5:
                raise RuntimeError("Insufficient single-core worker resources")
            files={f:HERE/f for f in ("worker.py","campaign.py","PROTOCOL.md","panel.json")}
            files.update({str(p.relative_to(NDS)).replace(chr(92),"/"):p for p in
                          [NDS/"nds_economic.py",*(NDS/"sources/nds_vrptw100/src").glob("*.py")]})
            for name,p in files.items():
                dest=TARGET/name
                mkdir(sftp,dest.parent)
                sftp.put(str(p),str(dest))
            w=PurePosixPath("sources/nds_vrptw100/models/vrptw_100/checkpoint-2000.pt")
            if attempt=="01":
                dest=TARGET/w
                mkdir(sftp,dest.parent)
                upstream=BASE/"_weights_20261208"/NDS.relative_to(HERE.parents[2]).as_posix()/w
                sftp.stat(str(upstream))
                sftp.symlink(str(upstream),str(dest))
            (HERE/f"resources{attempt}.json").write_text(json.dumps(dict(cpus=cpus,resources=resources),indent=2))
            cmd=["env",f"PYTHONPATH={VENDOR}","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","OMP_NUM_THREADS=1",
                 "NUMBA_NUM_THREADS=1","CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",PYTHON,"-B",
                 str(TARGET/"campaign.py"),attempt,*map(str,cpus)]
            script=TARGET/f"start{attempt}.sh"
            with sftp.file(str(script),"wx") as f:
                f.write(shlex.join(cmd)+f" > {TARGET}/driver{attempt}.log 2>&1\ncode=$?\necho $code > {TARGET}/exit{attempt}\nexit $code\n")
            transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s",f"external_scale01_{attempt}","bash",str(script)]))
        old=None
        while True:
            state=status(client,attempt)
            if state!=old:
                print(json.dumps(state,ensure_ascii=True),flush=True)
                old=state
            if state["exit"] is not None:
                if state["exit"]!="0":
                    raise RuntimeError("See the worker diagnostics")
                break
            time.sleep(25)
        out=HERE/"development"
        out.mkdir(exist_ok=True)
        for name in sftp.listdir(str(TARGET/"development")):
            if name.endswith((".json.gz",".json")):
                sftp.get(str(TARGET/"development"/name),str(out/name))
        print("Returned all endpoint records",flush=True)

if __name__=="__main__":
    main()
