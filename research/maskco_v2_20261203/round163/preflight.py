"""Inspect resources and prior read-only dependencies on the existing Linux host."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "external_scale01"))
from remote import BASE, PYTHON, RESOURCE, VENDOR, connect, remote_python


if __name__ == "__main__":
    with connect() as client:
        info = json.loads(remote_python(client, RESOURCE))
        print(json.dumps(info))
        home = BASE / "_maskco_v2_20261208"
        paths = [VENDOR, PYTHON, home / "round160_1000/cached.so",
                 home / "round159_1000/granular.so", home / "external_scale01/worker.py",
                 home / "external_scale01/panel.json"]
        print(remote_python(client, f"""
from pathlib import Path
import json
print(json.dumps({{p: Path(p).exists() for p in {list(map(str, paths))!r}}}))
"""))
