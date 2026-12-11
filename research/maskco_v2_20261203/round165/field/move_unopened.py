"""Assign two unopened whole blocks to the two earliest released cores of the same job."""
from datetime import datetime,timezone
import json
from pathlib import Path
import shlex
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"round163"))
import host

ROOT=host.ROOT.parent/"round165_field/field01"


def main():
    host.transport.LOCAL=HERE
    cpus=json.loads((HERE/"resources_field01.json").read_text())["cores"][2:4]
    snap=HERE/"prepare_transition"
    with host.connect() as client,client.open_sftp() as sftp:
        listing=set(sftp.listdir(str(ROOT/"field01")))
        if any(f"block{n:03}.log" in listing for n in (20,21)):
            raise ValueError("A planned block is already running")
        active=ROOT/"verify.py"
        before=sftp.open(str(active)).read().decode("utf-8")
        prior="        lane(sys.argv[2], int(sys.argv[3]))"
        if before.count(prior)!=1 or "feasible_segments8" not in before:
            raise ValueError("Expected the bounded-preparation solver's lane entry")
        after=before.replace(prior,'        i = int(sys.argv[3])\n'
                                  '        if i in (20,21) and os.getenv("MASKCO_FIELD_RELOCATED") != str(i):\n'
                                  '            from idle_lanes import wait_moved\n'
                                  '            wait_moved(i)\n'
                                  '        else:\n'
                                  '            lane(sys.argv[2], i)')
        compile(after,str(active),"exec")
        (snap/"verify_relocated.py").write_text(after,encoding="utf-8")
        sftp.put(str(snap/"verify_relocated.py"),str(ROOT/"verify_relocated_staged.py"))
        sftp.put(str(HERE/"idle_lanes.py"),str(ROOT/"idle_lanes.py"))
        sftp.posix_rename(str(ROOT/"verify_relocated_staged.py"),str(active))
        cmd=["timeout","-k","10","5400","taskset","-c",",".join(map(str,cpus)),
             "env","CUDA_VISIBLE_DEVICES=","JAX_PLATFORMS=cpu",f"PYTHONPATH={host.VENDOR}",
             "OPENBLAS_NUM_THREADS=1","OMP_NUM_THREADS=1","NUMBA_NUM_THREADS=1","MKL_NUM_THREADS=1",
             host.PYTHON,"-B",str(ROOT/"idle_lanes.py"),*map(str,cpus)]
        script=ROOT/"run_relocated.sh"
        with sftp.file(str(script),"wx") as stream:
            stream.write(shlex.join(cmd)+f" > {ROOT}/relocated_driver.log 2>&1\ncode=$?\necho $code > {ROOT}/relocated_driver.exit\nexit $code\n")
        host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco165_field_idle_slots",
                                                     "bash",str(script)]))
        record=dict(utc=datetime.now(timezone.utc).isoformat(),moved=[dict(block=20+o,after_block=18+o,cpu=cpu)
                      for o,cpu in enumerate(cpus)],completed_at_registration=sum(n.endswith(".json.gz") for n in listing))
        (snap/"lane_assignment.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
        print(record)


if __name__=="__main__":
    main()
