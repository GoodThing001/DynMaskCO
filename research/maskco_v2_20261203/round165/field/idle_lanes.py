"""Run the two remaining thousand-customer blocks as their assigned donor slots exit."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys
import time

import psutil
import verify

HERE=Path(__file__).resolve().parent
OUT=HERE/"field01"
MOVES={20:18,21:19}


def wait_moved(index):
    marker=HERE/f"relocated_{index:03}.exit"
    while not marker.is_file():
        time.sleep(5)
    if int(marker.read_text())!=0:
        raise RuntimeError(f"Relocated block {index} requires missing-endpoint recovery")
    print(f"Block {index} completed on its assigned released slot",flush=True)


def occupied(donor):
    suffix=[str(HERE/"verify.py"),"lane","field01",str(donor)]
    for proc in psutil.process_iter(["cmdline"]):
        if (proc.info["cmdline"] or [])[-4:]==suffix:
            return True
    return False


def fill_slot(job):
    index,cpu=job
    donor=MOVES[index]
    work=verify.matrix("field01")
    row,seed,pairs=work[donor]
    expected=[OUT/f"{row['case']}_{seed}_{a}_{kind}.json.gz" for a,kind in pairs]
    while not all(p.is_file() for p in expected) or occupied(donor):
        time.sleep(3)
    marker=HERE/f"relocated_{index:03}.exit"
    env=dict(os.environ,MASKCO_FIELD_RELOCATED=str(index))
    with (OUT/f"relocated{index:03}.log").open("x") as stream:
        result=subprocess.run(["taskset","-c",str(cpu),sys.executable,"-B",str(HERE/"verify.py"),
                               "lane","field01",str(index)],stdout=stream,stderr=subprocess.STDOUT,env=env)
    tmp=marker.with_suffix(".tmp")
    tmp.write_text(str(result.returncode))
    tmp.replace(marker)
    if result.returncode:
        raise RuntimeError(f"Relocated block {index} exited {result.returncode}")


if __name__=="__main__":
    with ThreadPoolExecutor(2) as workers:
        list(workers.map(fill_slot,zip((20,21),map(int,sys.argv[1:]))))
