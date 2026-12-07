import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
TOKEN="APPROVE_PAIRED_ROUTE_REPAIR_20261115"
def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

SOURCE=BASE/"route_reinsertion_prepared_20261113/dev"
PREVIOUS=BASE/"route_ejection_prepared_20261113"
