"""Use exactly the admitted instances and the same frozen method decisions."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
if __name__=="__main__":
    data=[r for src in ("fresh","field") for r in json.loads((HERE.parent/src/"panel.json").read_text())]
    with (HERE/"panel.json").open("x",encoding="utf-8") as f:
        json.dump(data,f,separators=(",",":"))
    print(len(data),"instance projections")
