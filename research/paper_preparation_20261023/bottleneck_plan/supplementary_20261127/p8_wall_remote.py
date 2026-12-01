"""Launch and recover the registered P8 equal-time checkpoint panel."""
import json
import shlex
import sys

from p8_remote import TARGET, ENV, SOURCES, HERE
from probe_remote import PROBE, connect, remote_exec, remote_python
from host_access import PYTHON

FOLDER = TARGET + "/wall01"
SESSION = "maskco_p8_wall_20261127"


def launch(client, sftp):
    fixed = json.loads((HERE / "p8_fixed_state.json").read_text())
    blocks = []
    for source in SOURCES:
        cases = sorted(fixed["groups"][source])
        blocks.extend(dict(source=source, case=cases[i], seed=67127)
                      for i in (0, len(cases)//2, len(cases)-1))
    resources = json.loads(remote_python(client, PROBE))
    fixed_cores = set(json.loads((HERE / "assigned_cores.json").read_text()).values())
    cores = [core for core in resources["eligible_cores"] if core not in fixed_cores][:len(blocks)]
    if len(cores) < len(blocks) or resources["ram_gib"] < 24:
        raise RuntimeError("Nine free cores and 24 GiB available RAM required for this panel")
    folder = HERE / "wall01"
    folder.mkdir()
    for block, core in zip(blocks, cores):
        block["core"] = core
    (folder / "wall_panel.json").write_text(json.dumps(blocks, indent=2), encoding="utf8")
    sftp.mkdir(FOLDER)
    sftp.put(str(HERE/"p8_wall.py"), FOLDER+"/p8_wall.py")
    sftp.put(str(folder/"wall_panel.json"), FOLDER+"/wall_panel.json")
    job = ["#!/bin/bash", f"cd {FOLDER} || exit 1",
           f"{PYTHON} -B p8_wall.py stage > stage.log 2>&1",
           "stage_exit=$?", "echo $stage_exit > stage.exit", "test $stage_exit -eq 0 || exit $stage_exit"]
    for index, core in enumerate(cores):
        job.append(f"(timeout 1500s taskset -c {core} env {ENV} {PYTHON} -B p8_wall.py {index} "
                   f"> {index}.log 2>&1; echo $? > {index}.exit) &")
    job.append("wait")
    with sftp.open(FOLDER+"/job.sh","w") as stream:
        stream.write("\n".join(job)+"\n")
    remote_exec(client, f"tmux new-session -d -s {SESSION} {shlex.quote('bash '+FOLDER+'/job.sh')}")
    print(json.dumps(dict(directory=FOLDER,tmux=SESSION,blocks=blocks), indent=2))


def recover(sftp):
    folder = HERE/"wall01"
    names = set(sftp.listdir(FOLDER))
    for name in sorted(names):
        if name.endswith((".json", ".exit", ".log")) and name not in ("calibrated.json", "wall_panel.json"):
            sftp.get(FOLDER+"/"+name, str(folder/name))
    codes = {p.stem:int(p.read_text()) for p in folder.glob("*.exit")}
    names = [p.name for p in folder.glob("*.json")]
    print(json.dumps(dict(wall=sum(name[0].isdigit() for name in names),
                          quota=sum(name.startswith("quota_") for name in names),
                          exit_codes=codes, expected_each=45), indent=2))


if __name__ == "__main__":
    with connect() as client, client.open_sftp() as sftp:
        if sys.argv[1] == "start":
            launch(client, sftp)
        else:
            recover(sftp)
