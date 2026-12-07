import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BASE=ROOT.parent
TOKEN='APPROVE_ECONOMIC_TIMING_20261116'
SOURCE=BASE/'autonomous_5h_20261115/long_tail_screen'
PREVIOUS=SOURCE

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
