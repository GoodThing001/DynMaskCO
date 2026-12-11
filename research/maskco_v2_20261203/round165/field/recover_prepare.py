"""Submit, observe and return the missing field endpoints after original shared preparations stop."""
import json
from pathlib import Path
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"round163"))
import host

ROOT=host.ROOT.parent/"round165_field/field01"


def launch(client,sftp):
    cores=json.loads((HERE/"resources_field01.json").read_text())["cores"]
    remote=ROOT/"resume_lanes.py"
    with sftp.file(str(remote),"wx") as stream:
        stream.write((HERE/"resume_lanes.py").read_bytes())
    command=["timeout","-k","10","5400","taskset","-c",",".join(map(str,cores)),"env","CUDA_VISIBLE_DEVICES=",
             "JAX_PLATFORMS=cpu",f"PYTHONPATH={host.VENDOR}","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1",
             "OMP_NUM_THREADS=1","NUMBA_NUM_THREADS=1",host.PYTHON,"-B",str(remote),*map(str,cores)]
    script=ROOT/"run_resume.sh"
    with sftp.file(str(script),"wx") as stream:
        stream.write(shlex.join(command)+f" > {ROOT}/resume_driver.log 2>&1\ncode=$?\necho $code > {ROOT}/resume.exit\nexit $code\n")
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s","maskco165_field_missing","bash",str(script)]))
    print("Started missing-block recovery on original physical cores",cores)


def collect(sftp,state):
    folder=HERE/"field01"
    folder.mkdir(exist_ok=True)
    for f in sftp.listdir(str(ROOT/"field01")):
        local=folder/f
        if (f.endswith(".log") or (f.endswith(".json.gz") and not local.exists())):
            sftp.get(str(ROOT/"field01"/f),str(local))
    for f in ("resume_driver.log","resume_registration.json","resume_preparation_events.jsonl","resume.exit","relocated_driver.log","relocated_driver.exit"):
        try:
            sftp.get(str(ROOT/f),str(folder/f))
        except FileNotFoundError:
            pass
    if state["resume_exit"]!="0":
        raise RuntimeError(state["log"])
    sftp.get(str(ROOT/"completed_matrix.json"),str(folder/"completed_matrix.json"))
    matrix=json.loads((folder/"completed_matrix.json").read_text())
    original=folder/"receipt.json"
    saved=folder/"original_receipt.json"
    if original.exists() and not saved.exists():
        saved.write_bytes(original.read_bytes())
    if sum(1 for _ in folder.glob("*.json.gz"))!=matrix["expected"] or matrix["actual"]!=matrix["expected"]:
        raise ValueError("Returned matrix differs from the combined completion record")
    original.write_text(json.dumps(dict(exit=matrix["exit"],cells=matrix["actual"],exists=True,errors=[],
        original_driver_exit=matrix["original_driver_exit"],relocated_driver_exit=matrix["relocated_driver_exit"],
        recovery_driver_exit=state["resume_exit"],original_receipt="original_receipt.json",
        completion_record="completed_matrix.json"),indent=2))


def main():
    host.transport.LOCAL=HERE
    with host.connect() as client,client.open_sftp() as sftp:
        if sys.argv[1]=="launch":
            launch(client,sftp)
            return
        old=None
        while True:
            state=json.loads(host.remote_python(client,f"""
from pathlib import Path
import json
p=Path({str(ROOT)!r})
q=p/'resume.exit'
print(json.dumps(dict(cells=len(list((p/'field01').glob('*.json.gz'))),
                      resume_exit=q.read_text().strip() if q.exists() else None,
                      log=(p/'resume_driver.log').read_text()[-2000:] if q.exists() else '')))
"""))
            if state!=old:
                print(json.dumps(state),flush=True)
                old=state
            if state["resume_exit"] is not None:
                collect(sftp,state)
                return
            time.sleep(30)


if __name__=="__main__":
    main()
