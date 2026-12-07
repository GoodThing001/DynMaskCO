import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BASE=ROOT.parent
TOKEN='AUTHORIZE_ECONOMIC_FEEDBACK_RESUME02_20261116'

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
