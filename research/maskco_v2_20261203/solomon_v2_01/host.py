"""Run or follow the registered Solomon V2 supplement on the existing Linux host."""
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "external_scale01"))
from remote import BASE, VENDOR, PYTHON, RESOURCE, connect, remote_python, transport
transport.LOCAL = HERE
TARGET = BASE / "_maskco_v2_20261208/solomon_v2_01"

def state(client, attempt):
    return json.loads(remote_python(client,f"""import json
from pathlib import Path
p=Path({str(TARGET)!r}); ex=p/'exit{attempt}'
logs=[f.read_text(errors='replace') for f in (p/'out').glob('*.log')]
print(json.dumps(dict(count=len(list((p/'out').glob('*.json'))),
 exit=ex.read_text().strip() if ex.exists() else None,
 errors=[s[s.rfind('Traceback'):][-850:] for s in logs if 'Traceback' in s and 'CUDA_ERROR_NO_DEVICE' not in s[s.rfind('Traceback'):]][:3])))"""))

def main():
    mode, attempt = sys.argv[1:]
    with connect() as client, client.open_sftp() as sftp:
        if mode == "inspect":
            print(state(client, attempt))
            print(remote_python(client, f"""from pathlib import Path
import psutil
p=Path({str(TARGET)!r})
for item in psutil.process_iter(['cmdline','cpu_times','status']):
 args=item.info['cmdline'] or []
 if any(a.endswith('/solomon_v2_01/trial.py') for a in args):
  print(item.pid,args[-2:],item.info['cpu_times'][:2],item.info['status'])
print({{f.name:f.read_text(errors='replace')[-220:] for f in (p/'out').glob('*.log')}})
"""))
            return
        if mode == "run":
            resources = json.loads(remote_python(client, RESOURCE))
            expected = {r["cpu"] for r in json.loads((HERE / "panel.json").read_text())}
            if not expected <= {r["cpu"] for r in resources["cores"]}:
                raise ValueError("The archived CPU IDs do not map to distinct current physical cores")
            if resources["available_ram_GiB"] < 36 or resources["free_disk_GiB"] < 2:
                raise ValueError("Insufficient free host resources")
            if attempt == "01":
                sftp.mkdir(str(TARGET))
            elif state(client, f"{int(attempt)-1:02}")["exit"] in (None, "0"):
                raise ValueError("Existing attempt has not failed")
            (HERE / f"resources{attempt}.json").write_text(json.dumps(resources, indent=2))
            for name in ("panel.json", "trial.py"):
                sftp.put(str(HERE / name), str(TARGET / name))
            cmd = ["env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu", f"PYTHONPATH={VENDOR}",
                   "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
                   PYTHON, "-B", str(TARGET / "trial.py"), "batch", attempt]
            script = TARGET / f"run{attempt}.sh"
            with sftp.file(str(script), "wx") as f:
                f.write(shlex.join(cmd) + f" > {TARGET}/driver{attempt}.log 2>&1\n"
                        f"rc=$?\necho $rc > {TARGET}/exit{attempt}\nexit $rc\n")
            transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s",
                                  "maskco_solomon_v2_" + attempt, "bash", str(script)]))
        previous = None
        while True:
            value = state(client, attempt)
            if value != previous:
                print(json.dumps(value), flush=True)
                previous = value
            if value["exit"] is not None:
                break
            time.sleep(20)
        dest = HERE / "out"
        dest.mkdir(exist_ok=True)
        for name in sftp.listdir(str(TARGET / "out")):
            if name.endswith(".json") or value["exit"] != "0":
                sftp.get(str(TARGET / "out" / name), str(dest / name))
        if value["exit"] != "0":
            raise RuntimeError("Supplement is incomplete")
        print("Returned all 27 matched V2 endpoints", flush=True)

if __name__ == "__main__":
    main()
