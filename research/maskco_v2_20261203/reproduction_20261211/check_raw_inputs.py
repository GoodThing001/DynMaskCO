"""Check the frozen panel against the original input archives."""
import argparse
from collections import Counter
from contextlib import closing
import gzip
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

import numpy as np
from openpyxl import load_workbook


def xltw(raw, mother, n):
    member = raw / "xltw" / (mother + ".vrp")
    extract = member.read_bytes() if member.exists() else subprocess.check_output(
        ["tar", "-xOf", str(raw / "XLTW-Test.7z"), mother + ".vrp"]
    )
    sections = re.split(r"(?m)^\s*([A-Z_]+_SECTION)\s*$", extract.decode("utf-8").strip())
    header = dict(tuple(map(str.strip, s.split(":", 1))) for s in sections[0].splitlines() if ":" in s)
    tables = {
        name: {int(v[0]): [float(x) for x in v[1:]] for line in content.splitlines()
               if (v := line.split()) and v[0].isdigit()}
        for name, content in zip(sections[1::2], sections[2::2])
    }
    nodes = [[j - 1, *tables["NODE_COORD_SECTION"][j], *tables["DEMAND_SECTION"][j],
              *tables["TIME_WINDOW_SECTION"][j], *tables["SERVICE_TIME_SECTION"][j]]
             for j in range(1, n + 2)]
    scale = 1440 / nodes[0][5]
    capacity = float(header["CAPACITY"])
    return [[i, x * scale, y * scale, 20000 * d / capacity, a * scale, b * scale, s * scale]
            for i, x, y, d, a, b, s in nodes]


def projection(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    delta = lon2 - lon1
    east = math.cos(lat2) * math.sin(delta)
    north = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(delta)
    dot = math.sin(lat1) * math.sin(lat2) + math.cos(lat1) * math.cos(lat2) * math.cos(delta)
    radius = 6371.0 * math.atan2(math.hypot(east, north), dot)
    bearing = math.atan2(east, north)
    return radius * math.sin(bearing), radius * math.cos(bearing)


def routific(raw, mother):
    with gzip.open(raw / "routific" / (mother + ".json.gz"), "rt", encoding="utf-8") as stream:
        data = json.load(stream)
    first = data["vehicles"][0]
    hub = data["locations"][first["start_location"]]
    key = next(iter(first["capacity"]))
    start, end = first["shift_start_time"], first["shift_end_time"]
    origin = math.floor(start / 86400) * 86400
    nodes = [[0, 0, 0, 0, (start - origin) / 60, (end - origin) / 60, 0]]
    for i, visit in enumerate(data["visits"], 1):
        site = data["locations"][visit["location"]]
        x, y = projection((hub["lat"], hub["lng"]), (site["lat"], site["lng"]))
        window = next(iter(visit["time_windows"]), {})
        a = start if window.get("start") is None else window["start"]
        b = end if window.get("end") is None else window["end"]
        nodes.append([i, x, y, 20000 * visit["demand"][key] / first["capacity"][key],
                      (a - origin) / 60, (b - origin) / 60, visit["duration"] / 60])
    return data, nodes


def workbook(archive, name, sheet=None):
    with closing(load_workbook(BytesIO(archive.read(name)), read_only=True, data_only=True)) as reader:
        page = reader[sheet] if sheet else reader.active
        return list(page.values)


def athens(archive, day):
    orders = workbook(archive, "orders/orders.xlsx", f"Day {day}")
    headers = {k: i for i, k in enumerate(orders[0])}
    nodes = [[0, None, None, 0.0, 0.0, 480.0, 0.0]]
    volume = [0.0]
    for r in orders[1:]:
        if r[headers["NODE_ID"]] is None:
            continue
        v = {k: r[i] for k, i in headers.items()}
        nodes.append([int(v["NODE_ID"]), None, None, float(v["WEIGHT"]), float(v["EAT"]),
                      float(v["LAT"]), float(v["SERVICE_TIME"])])
        volume.append(float(v["VOLUME"]))
    matrices = {}
    for kind, key in (("distance_matrix", "km"), ("time_matrix_mostlikely", "minutes")):
        m = workbook(archive, f"time_and_distance_matrices/day_{day}/{kind}_{day}.xlsx")
        cols = {int(v): i for i, v in enumerate(m[0]) if i and v is not None}
        rows = {int(r[0]): r for r in m[1:] if r[0] is not None}
        keys = [n[0] for n in nodes]
        matrices[key] = [[rows[i][cols[j]] for j in keys] for i in keys]
    return nodes, volume, matrices


def audit(bundle, raw):
    experiment = json.loads((bundle / "bundle.json").read_text(encoding="utf-8"))["experiment_root"]
    inputs = bundle / "frozen_project" / experiment / "all_panels_20261210"
    cases = json.loads((inputs / "panel.json").read_text(encoding="utf-8"))
    cached = {}
    counts = Counter()
    with np.load(inputs / "roads.npz") as roads, ZipFile(raw / "athens_15310106.zip") as original_athens:
        for row in cases:
            group, mother, code, n = (row[k] for k in ("group", "mother", "case", "N"))
            if group.startswith("XLTW"):
                mapped = xltw(raw, mother, n)
            elif group == "Solomon":
                mapped = [list(map(float, line.split())) for line in
                          (raw / "solomon" / (code + ".txt")).read_text(encoding="utf-8").splitlines() if line.strip()]
            elif group.startswith("Routific"):
                if mother not in cached:
                    cached[mother] = routific(raw, mother)
                source, all_nodes = cached[mother]
                mapped = all_nodes[:n + 1]
                if code.startswith("road_"):
                    positions = [v["location"] for v in source["visits"][:n]]
                    vehicle = source["vehicles"][0]
                    travel = np.asarray(source["distances"], dtype=float) / 60
                    computed = travel[np.ix_([vehicle["start_location"], *positions], [vehicle["end_location"], *positions])]
                    np.fill_diagonal(computed, 0.0)
                    np.testing.assert_allclose(roads[code + "_minutes"], computed, atol=1e-10, rtol=0)
                    if len(source["vehicles"]) != row["K"]:
                        raise ValueError(code)
            else:
                mapped, volume, values = athens(original_athens, int(code.rsplit("_", 1)[1]))
                np.testing.assert_allclose(row["volume"], volume, atol=1e-10, rtol=0)
                for key, matrix in values.items():
                    np.testing.assert_allclose(roads[code + "_" + key], matrix, atol=1e-10, rtol=0)
            np.testing.assert_allclose(np.asarray(row["nodes"], float), np.asarray(mapped, float),
                                       atol=1e-9, rtol=0, err_msg=code)
            counts[group] += 1
    print(json.dumps(dict(total=sum(counts.values()), panels=counts), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    audit(args.bundle, args.raw)
