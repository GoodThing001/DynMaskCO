"""Retain original compressed source bytes for the eligible single-depot candidates."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from routific import HERE, COMMIT, read


def fetch(entry):
    member = entry["member"]
    path = HERE / "original" / member.split("/")[-1]
    if not path.exists():
        raw = read(member)
        gzip.decompress(raw)
        path.write_bytes(raw)
    raw = path.read_bytes()
    data = json.loads(gzip.decompress(raw))
    vehicles, visits = data["vehicles"], data["visits"]
    shifts = Counter((v.get("shift_start_time"),v.get("shift_end_time")) for v in vehicles)
    loads = Counter(json.dumps(v.get("demand"),sort_keys=True) for v in visits)
    record = dict(name=data["name"], member=member, sha256=sha256(raw).hexdigest(), shifts=list(map(list,shifts)),
        loads=loads.most_common(5), load_kinds=len(loads), bounded_windows=sum(bool(v["time_windows"]) for v in visits),
        service_range=[min(v["duration"] for v in visits),max(v["duration"] for v in visits)])
    print(data["name"],record["shifts"][:3],record["loads"][:2],record["bounded_windows"],flush=True)
    return record


if __name__ == "__main__":
    (HERE / "original").mkdir(exist_ok=True)
    entries = [r for r in json.loads((HERE / "routific.json").read_text())["cases"] if r["common_closed_depot"]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(fetch,entries))
    (HERE / "source_files.json").write_text(json.dumps(dict(commit=COMMIT,cases=rows),indent=2))
