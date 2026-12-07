"""Disabled unique execution entry for FRAGMENT_RELOC_20261112.

Before authorization this module refuses every action with ``PENDING_APPROVAL``
and never touches transport or connection code. After the user approves the
budget, the transport binding (submit-once / observe-existing / recover-existing
for the 5090 Linux chain) is implemented during the activation-preparation
window, exactly as the previous DEPOT_COVER dispatch did. Until then this is the
only entry and it is disabled.
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKEN = "APPROVE_FRAGMENT_RELOC_20261112"
WALL_S = 85560
INITIAL_PREP = 3600
PHASES = ("dev01", "dev02", "confirm")


def authorization():
    path = HERE / "authorization.json"
    if not path.is_file():
        raise PermissionError("PENDING_APPROVAL")
    record = json.loads(path.read_text(encoding="utf-8-sig"))
    if (record.get("token") != TOKEN or record.get("status") != "AUTHORIZED"
            or record.get("wall_s") != WALL_S
            or record.get("preapproval_debit_s", 0) > INITIAL_PREP):
        raise PermissionError("Authorization and locked budget differ")
    return record


def run(action, phase):
    # The authorization gate precedes any transport or connection code.
    authorization()
    raise NotImplementedError(
        "Transport binding is implemented during activation preparation after "
        "the user approves FRAGMENT_RELOC_20261112.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("submit-once", "observe-existing", "recover-existing"))
    parser.add_argument("--phase", required=True, choices=PHASES)
    args = parser.parse_args()
    try:
        result = run(args.action, args.phase)
    except PermissionError as error:
        print(error)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
