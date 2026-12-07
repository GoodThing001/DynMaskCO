"""Time identical CPU input construction after the registered solver releases its CPU."""
import datetime as dt
import json
from pathlib import Path
import shlex
import sys

HERE=Path(__file__).resolve().parent
FIRST=HERE.parent/"run01"
sys.path.insert(0,str(FIRST))
from host_access import PYTHON,RUN,connect,transport
transport.LOCAL=HERE


def main():
    if not (HERE.parent/"program_close.json").is_file():
        raise ValueError("The online study must have closed before timing the same CPU")
    output=HERE/"server_input_results.json"
    if output.exists():
        raise ValueError("Server replay already collected")
    rpc=RUN+"/inference_inputs"
    deadline=dt.datetime.fromisoformat(json.loads((FIRST/"budget.json").read_text())["deadline_utc"].replace("Z","+00:00"))
    now=lambda:dt.datetime.now(dt.timezone.utc)
    if (deadline-now()).total_seconds()<180:
        raise TimeoutError("Insufficient wall budget")
    cpu=json.loads((FIRST/"resource_preflight.json").read_text())["cpu_lightest"][0]
    with connect() as c:
        with c.open_sftp() as sf:
            sf.mkdir(rpc)
            for name in ("base_inputs.py","verify_archived_inputs.py"):
                sf.put(str(HERE/name),rpc+"/"+name)
        cmd=f"cd {shlex.quote(rpc)} && timeout 120 taskset -c {int(cpu)} env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= {PYTHON} -B verify_archived_inputs.py --server-archive"
        start=now()
        print(transport.remote_exec(c,cmd))
        with c.open_sftp() as sf:sf.get(rpc+"/server_input_results.json",str(output))
    data=json.loads(output.read_text(encoding="utf8"))
    if (data["checked_conditions"]!=2376 or not data["bitwise_equal"] or data["affinity"]!=[cpu] or data["model_forwards"]):
        raise ValueError("Frozen-CPU archive replay incomplete")
    end=now()
    (HERE/"server_replay_close.json").write_text(json.dumps(dict(status="COMPLETE",started_utc=start.isoformat(),
          closed_utc=end.isoformat(),wall_s=(end-start).total_seconds(),true_solves=0),indent=2),encoding="utf8")


if __name__=="__main__":main()

