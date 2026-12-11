"""Submit once and retrieve the final comparison from the existing RTX5090 host."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round163"))
import host

DEST = host.BASE / "_maskco_v2_20261208/final_external_20261210_attempt03"


def status(client, mode):
    return json.loads(host.remote_python(client, f"""
import json
from pathlib import Path
root=Path({str(DEST)!r})
mode={mode!r}
path=root/mode
exit=root/(mode+'.exit')
print(json.dumps(dict(cells=len(list(path.glob('*.json.gz'))),
                      exit=exit.read_text().strip() if exit.exists() else None,
                      errors=[dict(lane=f.name,tail=f.read_text(errors='replace')[-2300:])
                              for f in sorted(path.glob('lane*.log')) if 'Traceback' in f.read_text(errors='replace')][:3])))
"""))


def launch(client, sftp, mode):
    resources = json.loads(host.remote_python(client, host.RESOURCE))
    pilot = mode == "qualification"
    if not pilot and status(client, "qualification") != {"cells": 18, "exit": "0", "errors": []}:
        raise RuntimeError("Complete the six-method, three-scale qualification first")
    limit = 3 if pilot else 16
    cores = [r["cpu"] for r in resources["cores"] if r["max_sibling_load"] < 35][:
             min(limit, int((resources["available_ram_GiB"]-10)//3))]
    if len(cores) < 3 or resources["free_disk_GiB"] < 4:
        raise RuntimeError("Insufficient admitted resources")
    if pilot:
        sftp.mkdir(str(DEST))
        p = HERE.parent / "round165/or_economic/compare.py"
        for local, name in ((HERE/"run.py", "run.py"), (HERE/"panel.json", "panel.json")):
            sftp.put(str(local), str(DEST/name))
        economics = p.read_text(encoding="utf-8").replace("import solve as v2\n", "", 1).replace(
            "def evaluate(mode,cpu,folder,n=100):\n", "def evaluate(mode,cpu,folder,n=100):\n    import solve as v2\n\n", 1)
        with sftp.file(str(DEST/"economic_or.py"), "wx") as f:
            f.write(economics)
    cmd = ["timeout", "-k", "15", str(360 if pilot else 12600), "taskset", "-c", ",".join(map(str, cores)),
           "env", "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu", f"PYTHONPATH={host.VENDOR}",
           "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
           host.PYTHON, "-B", str(DEST/"run.py"), mode, *map(str, cores)]
    script = DEST/f"{mode}.sh"
    with sftp.file(str(script), "wx") as stream:
        command = shlex.join(cmd)
        stream.write(f"{command} > {DEST}/{mode}.log 2>&1\ncode=$?\necho $code > {DEST}/{mode}.exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", f"maskco_final_1210_c_{mode}",
                                                  "bash", str(script)]))
    print(f"{mode} submitted once, physical cores {cores}", flush=True)
    (HERE / f"resources_{mode}.json").write_text(json.dumps(dict(cores=cores, resources=resources), indent=2))


def snapshot(client,sftp):
    script=DEST/"snapshot.py"
    sftp.put(str(HERE/"snapshot.py"),str(script))
    print(host.transport.remote_exec(client,shlex.join([host.PYTHON,"-B",str(script),str(DEST)])),flush=True)
    sftp.get(str(DEST/"endpoints_compact.json.gz"),str(HERE/"endpoints_compact.json.gz"))


def watch(client,sftp):
    while True:
        primary=status(client,"run01")
        extra=json.loads(host.remote_python(client,f"""
from pathlib import Path
import json
x=Path({str(DEST/'legacy60')!r})
print(json.dumps(dict(cells=len(list(x.glob('*.json.gz'))),finished=(x/'finished').is_file(),
                      failed=[f.stem for f in sorted(x.glob('*.exit'))])))
"""))
        print(json.dumps(dict(primary=primary,legacy=extra)),flush=True)
        if primary["exit"] is not None and extra["finished"]:
            snapshot(client,sftp)
            return
        time.sleep(45)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("launch", "status", "collect", "snapshot", "watch"))
    p.add_argument("mode", choices=("qualification", "run01"))
    a = p.parse_args()
    with host.connect() as client, client.open_sftp() as sftp:
        if a.action == "launch":
            launch(client, sftp, a.mode)
            return
        if a.action == "snapshot":
            snapshot(client,sftp)
            return
        if a.action == "watch":
            watch(client,sftp)
            return
        state = status(client, a.mode)
        print(json.dumps(state), flush=True)
        if a.action == "collect":
            if state["exit"] is None:
                raise RuntimeError("The registered batch is still running")
            local = HERE / a.mode
            local.mkdir(exist_ok=True)
            for name in sftp.listdir(str(DEST/a.mode)):
                sftp.get(str(DEST/a.mode/name), str(local/name))
            (local/"server_state.json").write_text(json.dumps(state, indent=2))


if __name__ == "__main__":
    main()
