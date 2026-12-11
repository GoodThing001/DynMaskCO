"""Activate bounded shared preparation only for subsequently opened field lanes."""
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"round163"))
import host

ROOT=host.ROOT.parent/"round165_field/field01"


def main():
    host.transport.LOCAL=HERE
    snapshot=HERE/"prepare_transition"
    snapshot.mkdir(exist_ok=True)
    with host.connect() as client,client.open_sftp() as sftp:
        active=ROOT/"verify.py"
        with sftp.open(str(active),"r") as stream:
            original=stream.read()
        source=original.decode("utf-8")
        old="        ready = references.warm(row)"
        changed="        from warm_segments import warm\n        ready = warm(references, v2_arms, row, index)"
        identity="        trial.write_result(HERE / batch /"
        if source.count(old)!=1 or source.count(identity)!=1:
            raise ValueError("Expected the original field launcher's shared preparation and output call")
        future=source.replace(old,changed).replace(identity,'        res["shared_prepare_policy"] = "feasible_segments8"\n'+identity)
        compile(future,str(active),"exec")
        (snapshot/"verify_initial.py").write_bytes(original)
        (snapshot/"verify_segmented.py").write_text(future,encoding="utf-8")
        with sftp.file(str(ROOT/"verify_initial.py"),"wx") as stream:
            stream.write(original)
        for fname,src in (("warm_segments.py",HERE/"warm_segments.py"),("verify_staged.py",snapshot/"verify_segmented.py")):
            sftp.put(str(src),str(ROOT/fname))
        files=sftp.listdir(str(ROOT/"field01"))
        begun=sorted(int(x[5:8]) for x in files if x.startswith("block") and x.endswith(".log"))
        completed=sorted(x for x in files if x.endswith(".json.gz"))
        sftp.posix_rename(str(ROOT/"verify_staged.py"),str(active))
        stamp=datetime.now(timezone.utc).isoformat()
        record=dict(switch_utc=stamp,started_lanes_before_switch=begun,
                    unopened_lanes_before_switch=sorted(set(range(22))-set(begun)),
                    complete_endpoints_at_switch=len(completed),endpoint_names=completed,
                    unchanged="all timed constructors, search operators, method matrix, seeds and 60-second budget",
                    shared_setup="future lanes split original nearest routes into independently feasible pieces of at most eight")
        (snapshot/"transition.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
        print(stamp, "started",begun,"unopened",record["unopened_lanes_before_switch"],"completed",len(completed))


if __name__=="__main__":
    main()
