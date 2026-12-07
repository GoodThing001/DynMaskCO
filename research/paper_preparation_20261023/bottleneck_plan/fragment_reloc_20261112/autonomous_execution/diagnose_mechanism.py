"""Read-only mechanism diagnosis of a closed stage from recovered terminals.

Explains WHY the fragment mechanism accepted nothing: for the H2 candidate arm it
separates the failure modes recorded by fragment_reloc.polish (no feasible cover,
residual infeasible, pair truncation, time cut) and reports them per geometry.
No server access, no new loads, no writes into the recovered tree.
"""
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(file):
    return json.loads(Path(file).read_text(encoding="utf-8-sig"))


def counts_of(t):
    frag = (t.get("tail") or {}).get("fragment_reloc") or {}
    return Counter(frag.get("counts") or {})


def accepts_of(t):
    tail = t.get("tail") or {}
    return [h for h in (tail.get("history") or []) if "dual" in h]


def main(stage):
    directory = HERE / stage
    plan = read(directory / "plan.json")
    out = directory / "recovered" / "outputs"
    per = defaultdict(Counter)
    accept_rows = []
    missing = 0
    for cell in plan["cells"]:
        if cell["arm"] not in ("TAIL_CANDIDATE", "TAIL_ABLATION"):
            continue
        folder = out / "cells" / cell["id"]
        terminal = folder / "terminal.json.gz"
        if not terminal.is_file():
            missing += 1
            continue
        with gzip.open(terminal, "rt", encoding="utf-8") as stream:
            t = json.load(stream)
        key = (cell["geometry"], cell["arm"])
        per[key].update(counts_of(t))
        per[key]["cells"] += 1
        for h in accepts_of(t):
            accept_rows.append(dict(cell=cell["id"], geometry=cell["geometry"], arm=cell["arm"],
                                    dual=bool(h.get("dual")), gain_U=h.get("gain_U"),
                                    fragment_length=h.get("fragment_length"),
                                    retained=bool(h.get("retained_source")),
                                    changed_receivers=h.get("changed_receivers")))

    keys = sorted({k for c in per.values() for k in c if k != "cells"})
    geoms = sorted({g for g, _ in per})
    print(f"stage={stage} geometries={len(geoms)} missing_terminals={missing}")
    print("counter_keys=" + ",".join(keys))
    for arm in ("TAIL_CANDIDATE", "TAIL_ABLATION"):
        print(f"\n## {arm}")
        header = ["geometry", "cells"] + keys
        print(",".join(header))
        total = Counter()
        for geometry in geoms:
            c = per[(geometry, arm)]
            if not c:
                continue
            total.update(c)
            print(",".join([geometry, str(c.get("cells", 0))] + [str(c.get(k, 0)) for k in keys]))
        print(",".join(["TOTAL", str(total.get("cells", 0))] + [str(total.get(k, 0)) for k in keys]))

    print(f"\n## accepts ({len(accept_rows)})")
    for row in accept_rows:
        print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "dev03"))
