"""Export the existing Athens kernel source for an equivalent Linux build."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round166_athens"))
import kernel


def capture(args, *, check):
    source=next(Path(p) for p in args if str(p).endswith("athens.cpp"))
    (HERE/"athens.cpp").write_bytes(source.read_bytes())
    return SimpleNamespace(returncode=0)


if __name__=="__main__":
    with patch.object(kernel.subprocess,"run",capture):
        kernel.build()
