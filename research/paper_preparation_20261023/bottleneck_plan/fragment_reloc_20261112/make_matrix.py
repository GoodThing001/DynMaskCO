"""Generate and validate the preregistered FRAGMENT_RELOC matrices (read-only).

This reads only archived case manifests (R/RC train panel, XTW-n101, the ten
seen XTW geometries, and the ten isolated confirmation geometries) and writes
the three preregistered matrix CSVs. It performs no route evaluation, no weight
loading, no server access, no training, and no search.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OLD = BASE / "tail_labelled_xtw_multigeometry_20261111"
ONE = BASE / "xtw_n101_tail_labelled_case_20261111" / "attempt02"
TRAIN = BASE / "fixed_count_regroup_20261110" / "round13_native_online"
CONFIRM = BASE / "depot_cover_iteration_20261111" / "confirmation_inputs"

ARMS = ("OFS_C", "TAIL_LABELLED", "TAIL_FRAGMENT_DONOR", "TAIL_FRAGMENT_COVER", "ALNS")
PHASES = {
    "dev01": dict(seeds=(9200, 9201, 9202)),
    "dev02": dict(seeds=(9220, 9221, 9222)),
    "confirm": dict(seeds=(9300, 9301, 9302, 9303, 9304)),
}
COLUMNS = ("id", "case", "geometry", "role", "block_seed", "search_seed", "arm", "seconds")


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def dev_cases():
    one = read(ONE / "plan.json")["cells"][0]
    cases = {c["case"]: c for c in [*read(TRAIN / "plan.json")["cells"],
                                    one, *read(OLD / "plan.json")["cells"]]}
    cases[one["case"]] = dict(one, geometry="XTW-n101")
    return cases


def confirm_cases():
    rows = read(CONFIRM / "admission_static.json")["fields_and_space"]
    cases = {}
    for record in rows:
        case = record["case"]
        data = read(CONFIRM / (case + ".json"))
        cases[case] = dict(case=case, geometry=data["source_name"], fold=0, role="validation")
    return cases


def matrix(phase, cases):
    seeds = PHASES[phase]["seeds"]
    cells = []
    for i, case in enumerate(cases.values()):
        blocks = seeds[:1] if case["role"] == "train" else seeds
        for j, block_seed in enumerate(blocks):
            offset = (i + j) % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                row = dict(case=case["case"], geometry=case["geometry"], role=case["role"],
                           block_seed=block_seed, search_seed=block_seed * 10 + ARMS.index(arm),
                           arm=arm, seconds=60)
                row["id"] = f"FR_{row['case']}_{block_seed}_{arm}"
                cells.append(row)
    return cells


def write_matrix(phase, cells):
    with (HERE / f"matrix_{phase}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(cells)


def main():
    budget = read(HERE / "budget_request.json")
    for phase in PHASES:
        cases = confirm_cases() if phase == "confirm" else dev_cases()
        cells = matrix(phase, cases)
        expected = budget["stages"][phase]["cells"]
        assert len(cells) == expected, (phase, len(cells), expected)
        assert len({r["id"] for r in cells}) == len(cells), "duplicate cell ids"
        write_matrix(phase, cells)
        print(f"{phase}: {len(cases)} cases, {len(cells)} cells")
    # Cross-check the preregistered totals against the budget request.
    total_starts = sum(budget["stages"][p]["cells"] for p in PHASES)
    assert total_starts == budget["max_search_starts"] == 960, total_starts
    print("matrix OK; total search starts =", total_starts)


if __name__ == "__main__":
    main()
