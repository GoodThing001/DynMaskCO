"""Registered campaign and frozen data locations."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SOURCE = BASE / "fragment_reloc_20261112" / "autonomous_execution" / "dev03"
PREVIOUS = BASE / "route_ejection_prepared_20261113"
ARMS = ("OFS_C", "TAIL_LABELLED", "E0", "EJECTION", "ALNS")
KEYS = ("prep_strict", "core_strict", "post_closing_strict", "independent", "forward_attempts")
TOKEN = "APPROVE_ROUTE_REINSERTION_20261113"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))
