import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
SOURCE=BASE/"fragment_reloc_20261112/autonomous_execution/dev03"
PREVIOUS=BASE/"route_ejection_prepared_20261113"
TOKEN="APPROVE_ECONOMIC_TIMING_20261116"
ARMS=("ALNS","LATE","INTERLEAVED")
KEYS=("prep_strict","core_strict","post_closing_strict","independent","forward_attempts")
def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
