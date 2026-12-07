"""Verify preregistered public source fields and geometry without scoring routes."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py").is_file())
OLD = HERE.parent / "tail_labelled_xtw_multigeometry_20261111"
ORIGINAL = HERE.parent / "tail_labelled_geometry_confirmation_20261111/source_file_review01/originals"
SOURCES = (153, 157, 162, 167, 172, 176, 181, 186, 190, 195)


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def signature(rows):
    distances = sorted(math.dist(a[1:3], b[1:3]) ** 2
                       for i, a in enumerate(rows) for b in rows[i+1:])
    return [d / distances[-1] for d in distances]


def main():
    sys.path.insert(0, str(OLD))
    from xtw_adapter import mapped_source

    index = (ORIGINAL / "xtw_official_instances.html").read_text(encoding="utf-8")
    urls = {int(n): "https://galgos.inf.puc-rio.br" + path for path, n in
            re.findall(r'<a href="([^"]+/download/instance/\d+)"[^>]*>\s*XTW-n(\d+)\s*</a>', index)}
    sealed = HERE / "confirmation_inputs"
    sealed.mkdir()
    selection = {n: urls[n] for n in SOURCES}
    save(sealed / "selection.json", selection)

    def acquire(n):
        file = sealed / f"XTW-n{n}.vrp"
        with urlopen(Request(selection[n], headers={"User-Agent": "Academic research verification"}), timeout=30) as response:
            raw = response.read(2_000_000)
        file.write_bytes(raw)
        projection = mapped_source(file)
        if projection["source_dimension"] != n:
            raise ValueError("Source differs from predeclared dimension")
        save(sealed / (projection["case"] + ".json"), projection)
        return projection

    with ThreadPoolExecutor(max_workers=4) as executor:
        projections = list(executor.map(acquire, SOURCES))
    prior = HERE.parent / "xtw_n101_tail_labelled_case_20261111/attempt02/derived_instance.json"
    families = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/data/classic_static_sources_20261020/VRPTWQ_Solomon/instances/vrptwq_instances"
    references = {p.stem: json.loads(p.read_text(encoding="utf-8"))["nodes"]
                  for p in [prior, *sorted(OLD.glob("xtw_n*_p100.json"))]}
    if len(references) != 11:
        raise ValueError("Expected eleven exposed XTW geometries")
    for name in ("c101", "c201", "r101", "rc101"):
        references[name] = [list(map(float, line.split())) for line in
                            (families / f"{name}.txt").read_text().splitlines() if line.strip()]
    fingerprints = {name: signature(rows) for name, rows in references.items()}
    rows = []
    for data in projections:
        case = data["case"]
        target = signature(data["nodes"])
        nearest = min((max(abs(x-y) for x, y in zip(target, other, strict=True)), name)
                      for name, other in fingerprints.items())
        if nearest[0] <= 1e-9:
            raise ValueError(f"{case} duplicates {nearest[1]} or is indistinguishable")
        fingerprints[case] = target
        rows.append(dict(case=case, dimension=data["source_dimension"], Q=data["source_capacity"],
                         H=data["source_horizon"], nearest_spectrum=nearest,
                         source_sha256=data["source_sha256"]))
    save(sealed / "admission_static.json", dict(status="STATIC_PASS", fields_and_space=rows,
         research_terms="https://galgos.inf.puc-rio.br/cvrplib/en/register/terms",
         pretraining_overlap="UNKNOWN", independent_route_evaluations=0,
         real_feasibility="PENDING_APPROVED_CONFIRMATION_WORKER"))
    print(json.dumps(dict(status="STATIC_PASS", cases=[r["case"] for r in rows])))


if __name__ == "__main__":
    main()
