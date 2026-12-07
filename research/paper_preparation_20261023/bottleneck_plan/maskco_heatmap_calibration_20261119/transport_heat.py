"""Transfer the named experiment phase, observe its existing job, and recover records."""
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
DEST=PROJECT+"/_maskco_heatmap_calibration_20261119"

def action(op,phase):
    if not phase.isalnum():raise ValueError(phase)
    while True:
        with connect() as c,c.open_sftp() as s:
            if op=="submit":
                try:s.stat(DEST)
                except FileNotFoundError:s.mkdir(DEST)
                stage=DEST+"/"+phase
                s.mkdir(stage)
                manifest=json.loads((HERE/(phase+".json")).read_text(encoding="utf8"))
                with tarfile.open(HERE/(phase+"_inputs.tar.gz"),"w:gz") as archive:
                    for name in manifest["files"]:
                        archive.add(HERE/manifest.get("file_sources",{}).get(name,name),arcname=name)
                    archive.add(HERE/(phase+".json"),arcname="phase.json")
                s.put(str(HERE/(phase+"_inputs.tar.gz")),stage+"/inputs.tar.gz")
                job="cd "+stage+" && "+PYTHON+" -B runner.py > controller.log 2>&1"
                transport.remote_exec(c,"cd "+stage+" && tar -xzf inputs.tar.gz && tmux new-session -d -s maskco_heat_"+phase+" "+shlex.quote(job))
                print("SUBMITTED",phase);return
            with s.open(DEST+"/"+phase+"/status.json") as f:state=json.load(f)
            if op=="status":
                print(json.dumps(state));return
            if state.get("end"):
                folder=HERE/"results"/phase;folder.mkdir(parents=True,exist_ok=True)
                transport.remote_exec(c,"cd "+DEST+"/"+phase+" && tar -czf output.tar.gz out status.json controller.log")
                file=folder/"output.tar.gz";s.get(DEST+"/"+phase+"/output.tar.gz",str(file))
                with tarfile.open(file) as archive:
                    for entry in archive:
                        dest=(folder/entry.name).resolve()
                        if not dest.is_relative_to(folder.resolve()):raise ValueError(entry.name)
                        if entry.isdir():dest.mkdir(parents=True,exist_ok=True)
                        elif entry.isfile():dest.write_bytes(archive.extractfile(entry).read())
                print(json.dumps(state));return
        time.sleep(40)

if __name__=="__main__":action(*sys.argv[1:])
