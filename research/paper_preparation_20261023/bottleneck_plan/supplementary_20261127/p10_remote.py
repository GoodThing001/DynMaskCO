"""Launch and recover the scale-kernel qualification batch."""
import json
import shlex
import sys

from p8_remote import TARGET,HERE,ENV
from probe_remote import PROBE,connect,remote_exec,remote_python
from host_access import PYTHON

FOLDER=TARGET+"/p10_kernel01"
SESSION="maskco_p10_kernel_20261127"


def start(client,sftp):
    info=json.loads(remote_python(client,PROBE))
    core=next(c for c in info["eligible_cores"] if c>=28)
    sftp.mkdir(FOLDER)
    for name in ("p10_native.py","p10_nested_xtw.json"):
        sftp.put(str(HERE/name),FOLDER+"/"+name)
    cmd=f"cd {FOLDER} && (timeout 180s taskset -c {core} env {ENV} {PYTHON} -B p10_native.py > kernel.log 2>&1; echo $? > kernel.exit)"
    remote_exec(client,f"tmux new-session -d -s {SESSION} {shlex.quote(cmd)}")
    print(json.dumps(dict(session=SESSION,core=core,planned=12)))


def recover(sftp):
    out=HERE/"p10_kernel01"
    out.mkdir(exist_ok=True)
    for name in set(sftp.listdir(FOLDER))&{"kernel.log","kernel.exit","p10_kernel_results.jsonl"}:
        sftp.get(FOLDER+"/"+name,str(out/name))
    for name in ("kernel.exit","kernel.log"):
        if (out/name).exists():
            print((out/name).read_text(encoding="utf8"))


if __name__=="__main__":
    with connect() as client,client.open_sftp() as sftp:
        if sys.argv[1]=="start":
            start(client,sftp)
        else:
            recover(sftp)
