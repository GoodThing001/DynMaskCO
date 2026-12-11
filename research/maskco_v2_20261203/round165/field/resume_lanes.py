"""Replace only unfinished shared preparation, then compute missing original blocks on their registered cores."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil
import verify

HERE=Path(__file__).resolve().parent
OUT=HERE/"field01"
QUEUES={4:(4,12),5:(5,13),8:(8,16),9:(9,17),14:(14,),15:(15,)}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def ready_library(pid):
    return any("round165_kernel/" in line and "strict" in line and ".so" in line
               for line in Path(f"/proc/{pid}/maps").read_text().splitlines())


def paths(block):
    row,seed,pairs=block
    return [OUT/f"{row['case']}_{seed}_{a}_{kind}.json.gz" for a,kind in pairs]


def take_preparation(index,cpu,work):
    desired=[str(HERE/"verify.py"),"lane","field01",str(index)]
    match=[p for p in psutil.process_iter(["cmdline"]) if (p.info["cmdline"] or [])[-4:]==desired]
    record=dict(block=index,cpu=cpu,utc=stamp(),interrupted=False)
    if len(match)!=1:
        return dict(record,reason="original_lane_no_longer_active")
    proc=match[0]
    record.update(pid=proc.pid,age_s=time.time()-proc.create_time(),cpu_s=sum(proc.cpu_times()[:2]))
    if any(p.exists() for p in paths(work[index])) or ready_library(proc.pid):
        return dict(record,reason="scoring_already_started")
    if proc.cpu_affinity()!=[cpu] or record["age_s"]<3000:
        return dict(record,reason="outside_stalled_preparation_criteria")
    proc.suspend()
    try:
        if any(p.exists() for p in paths(work[index])) or ready_library(proc.pid):
            return dict(record,reason="scoring_started_since_observation")
        proc.kill()
        record.update(interrupted=True,reason="long_unscored_shared_preparation",
                      completed_at_stop=0,scoring_library_loaded=False)
    finally:
        if not record["interrupted"]:
            proc.resume()
    proc.wait(timeout=30)
    return record


def recover(job):
    record,work=job
    if not record["interrupted"]:
        return
    index,cpu=record["block"],record["cpu"]
    for i in QUEUES[index]:
        required=paths(work[i])
        if all(p.exists() for p in required):
            continue
        if any(p.exists() for p in required):
            raise ValueError(f"Block {i} unexpectedly contains an existing scored endpoint")
        with (OUT/f"resumed{i:03}.log").open("x") as stream:
            subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(HERE/"verify.py"),
                            "lane","field01",str(i)],stdout=stream,stderr=subprocess.STDOUT,check=True)
        if not all(p.is_file() for p in required):
            raise RuntimeError(f"Incomplete replacement block {i}")


def main():
    cores=list(map(int,sys.argv[1:]))
    work=verify.matrix("field01")
    expected=[p for block in work for p in paths(block)]
    before=sorted(p.name for p in expected if p.is_file())
    if len(cores)!=8 or len(work)!=22:
        raise ValueError("Original lane registration differs")
    records=[]
    for i in QUEUES:
        # Make each individual interruption durable before opening subsequent work.
        rec=take_preparation(i,cores[i%8],work)
        records.append(rec)
        with (HERE/"resume_preparation_events.jsonl").open("a") as stream:
            stream.write(json.dumps(rec)+"\n")
    receipt=dict(started_utc=stamp(),unchanged_completed_at_registration=before,lanes=records)
    (HERE/"resume_registration.json").write_text(json.dumps(receipt,indent=2))
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(recover,((r,work) for r in records)))
    # Other lanes and the separately assigned pair keep their own original jobs.
    while not all(p.is_file() for p in expected) or not (HERE/"relocated_driver.exit").exists() or not (HERE/"exit").exists():
        time.sleep(10)
    if int((HERE/"relocated_driver.exit").read_text())!=0 or len(list(OUT.glob("*.json.gz")))!=len(expected):
        raise RuntimeError("The combined set of archived endpoints is incomplete")
    receipt.update(completed_utc=stamp(),expected=len(expected),actual=len(list(OUT.glob("*.json.gz"))),
                   original_driver_exit=int((HERE/"exit").read_text()),
                   relocated_driver_exit=int((HERE/"relocated_driver.exit").read_text()),exit="0")
    (HERE/"completed_matrix.json").write_text(json.dumps(receipt,indent=2))


if __name__=="__main__":
    main()
