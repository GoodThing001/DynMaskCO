"""Launch the fixed-time 500-customer comparison on the four diagnostic CPU slots."""
import json
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "diagnostic"))
import remote_run

host = remote_run.host
remote_run.HERE = HERE
remote_run.ROOT = host.ROOT.parent / "round165_route_online"


def launch(client,sftp,name, *, directory=HERE, required=host.ROOT/"candidate01/strict500.so", session="route_online"):
    data = json.loads(host.remote_python(client,host.RESOURCE))
    eligible = {r["cpu"] for r in data["cores"] if r["max_sibling_load"]<40}
    cores = [c for c in (17,18,19,20,23,25,26,28) if c in eligible][:4]
    if len(cores)<4 or data["available_ram_GiB"]<8 or data["free_disk_GiB"]<2:
        raise RuntimeError("The four registered slots are currently busy")
    target = remote_run.ROOT / name
    sftp.stat(str(required))
    host.mkdir(sftp,remote_run.ROOT)
    sftp.mkdir(str(target))
    for filename in ("run.py","PROTOCOL.md"):
        sftp.put(str(directory / filename),str(target / filename))
    (directory / f"resources_{name}.json").write_text(json.dumps(dict(cores=cores,resources=data),indent=2))
    cmd = ["timeout","-k","10","2700","env","CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",f"PYTHONPATH={host.VENDOR}",
           "OMP_NUM_THREADS=1","MKL_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
           host.PYTHON,"-B",str(target / "run.py"),name,*map(str,cores)]
    script = target / "run.sh"
    with sftp.file(str(script),"wx") as stream:
        stream.write(shlex.join(cmd)+f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s",f"maskco165_{session}_{name}",
                                                 "bash",str(script)]))
    print("Started",session,"60 second comparison on",cores,flush=True)


remote_run.submit = launch
if __name__=="__main__":
    remote_run.main()
