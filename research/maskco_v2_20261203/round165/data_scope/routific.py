"""Check single-depot, capacity and time-field compatibility on published large cases."""
import csv
import gzip
import json
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
COMMIT = "ab0f89e0b24c00d5888379c8bdf81e4626b3bf6c"
BASE = f"https://raw.githubusercontent.com/routific/route-quality-benchmark/{COMMIT}/datasets/public-benchmark/"


def read(name):
    with urlopen(BASE + name, timeout=90) as response:
        return response.read()


def main():
    manifest = list(csv.DictReader(read("manifest.csv").decode().splitlines()))
    out = []
    for m in manifest:
        if m["type"] != "cvrptw" or int(m["num_visits"]) < 500:
            continue
        member = f"cvrptw/{m['name']}.json.gz"
        b = json.loads(gzip.decompress(read(member)))
        fleet, stops = b["vehicles"], b["visits"]
        def coords(k):
            i = k
            return None if i is None else (b["locations"][i]["lat"], b["locations"][i]["lng"])
        starts = {coords(v["start_location"]) for v in fleet}
        ends = {coords(v["end_location"]) for v in fleet}
        caps = {json.dumps(v.get("capacity"),sort_keys=True) for v in fleet}
        out.append(dict(member=member, visits=len(stops), vehicles=len(fleet), start_coordinates=len(starts),
                        end_coordinates=len(ends), common_closed_depot=(None not in starts and len(starts)==1 and starts==ends),
                        unique_capacities=len(caps), example_capacity=sorted(caps)[:2],
                        multiple_windows=sum(len(v.get("time_windows") or [])>1 for v in stops),
                        missing_demands=sum(v.get("demand") is None for v in stops)))
    (HERE / "routific.json").write_text(json.dumps(dict(commit=COMMIT, cases=out),indent=2))
    print([(r["member"],r["visits"],r["common_closed_depot"],r["unique_capacities"]) for r in out])


if __name__ == "__main__":
    main()
