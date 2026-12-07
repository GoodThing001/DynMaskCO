"""Stage a new study directory, submit a single named stage, or recover that stage."""
import json
from pathlib import Path
import shlex
import sys
import tarfile
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"maskco_masked_reconstruction_20261118/run01"))
from host_access import connect,PROJECT,PYTHON,transport
transport.LOCAL=HERE
DEST=PROJECT+"/_maskco_cross_dataset_20261119"

def package():
    with tarfile.open(HERE/"study_inputs.tar.gz","w:gz") as a:
        for n in ("compare.py","campaign.py","nds_economic.py","matrix.json","protocol.md","inputs","sources/nds_vrptw100"):
            a.add(HERE/n,arcname=n)

def pull(client,s,name):
    dest=HERE/"deliveries";dest.mkdir(exist_ok=True)
    target=dest/(name+".tar.gz")
    transport.remote_exec(client,"cd "+DEST+" && tar -czf "+name+".tar.gz "+name)
    s.get(DEST+"/"+name+".tar.gz",str(target))
    with tarfile.open(target) as a:
        for item in a:
            p=(dest/item.name).resolve()
            if not p.is_relative_to((dest/name).resolve()):raise ValueError("Unexpected campaign path")
            if item.isdir():p.mkdir(exist_ok=True,parents=True)
            elif item.isfile():p.write_bytes(a.extractfile(item).read())

def action(cmd,name):
    if not name.isalnum():raise ValueError(name)
    if cmd=="follow":
        while True:
            try:
                with connect() as client,client.open_sftp() as s:
                    with s.open(DEST+"/"+name+"/status.json") as f:state=json.load(f)
                    if state["end"]:
                        pull(client,s,name);print(json.dumps(state),flush=True);return
            except (OSError,EOFError) as exc:print(str(exc),flush=True)
            time.sleep(45)
    with connect() as client,client.open_sftp() as s:
        def launch(mode):
            try:s.stat(DEST+"/"+name)
            except FileNotFoundError:pass
            else:raise FileExistsError(name)
            command=shlex.join([PYTHON,"-B",DEST+"/campaign.py",mode,name])
            transport.remote_exec(client,"tmux new-session -d -s maskco_cross_"+name+" "+shlex.quote(command+" > "+DEST+"/"+name+".log 2>&1"))
            print("submitted",name)
        if cmd=="stage":
            package();s.mkdir(DEST);s.put(str(HERE/"study_inputs.tar.gz"),DEST+"/study_inputs.tar.gz")
            transport.remote_exec(client,"cd "+DEST+" && tar -xzf study_inputs.tar.gz");launch("qualify")
        elif cmd=="qualify":
            for f in ("compare.py","nds_economic.py","campaign.py"):
                s.put(str(HERE/f),DEST+"/"+f)
            launch("qualify")
        elif cmd=="start":
            s.put(str(HERE/"accepted.json"),DEST+"/accepted.json");launch("search")
        elif cmd=="status":
            with s.open(DEST+"/"+name+"/status.json") as f:print(f.read().decode())
        elif cmd=="recover":
            with s.open(DEST+"/"+name+"/status.json") as f:state=json.load(f)
            if not state["end"]:raise RuntimeError("Still running")
            pull(client,s,name);print(json.dumps(state))

if __name__=="__main__":action(*sys.argv[1:])
