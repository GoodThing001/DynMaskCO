"""Specialize the existing strict route and repair operators for Athens volume and road km."""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from data import HERE, PREVIOUS
sys.path.insert(0,str(PREVIOUS))
import solve

LIB = HERE / ("athens.dll" if os.name=="nt" else "athens.so")


def build():
    road=solve.road_method
    replace=solve.trial.replace
    base=solve.SOURCES[0].read_text(encoding="utf-8")
    base=replace(base,[
        ("constexpr int customers = 100;", "int customers = 0;"),
        ("std::array<bool,101> hidden{};", "std::vector<bool> hidden(customers+1);"),
        ("101","(customers + 1)"),
        ("double mass = 0, distance", "const double* volumes = dist + 2*(customers+1)*(customers+1);\n        double volume = 0, mass = 0, distance"),
        ("mass += node(i, 3);", "mass += node(i, 3);\n            volume += volumes[i];"),
        ("if (mass > p[6] + eps) return bad;", "if (mass > p[6] + eps || volume > volumes[0] + eps) return bad;")])
    base=road.baseline.road_economy(base)
    regret=replace(solve.SOURCES[2].read_text(encoding="utf-8"),[
        ("values.push_back(e.value(r));",
         "values.push_back(e.value(r));\n        if (!std::isfinite(values.back())) return 0;")])
    reuse=replace(solve.SOURCES[-1].read_text(encoding="utf-8"),[
        ("std::array<int, customers + 1> owner{}, index{};",
         "std::vector<int> owner(customers+1), index(customers+1);")])
    code="\n".join([base,regret,reuse,road.capped_source(regret),road.baseline.ROAD_SCORE,
                    "EXPORTED void athens_size(int n) { customers=n; }"])
    compiler=shutil.which("g++")
    if compiler:
        command=[compiler]
    else:
        command=[str(HERE.parent/"round33/collect_tools/zig/ziglang/zig.exe"),"c++"]
    with TemporaryDirectory(dir=HERE) as tmp:
        file=Path(tmp)/"athens.cpp"
        file.write_text(code,encoding="utf-8")
        flags=["-O3","-std=c++17","-shared"]+([] if os.name=="nt" else ["-fPIC"])
        subprocess.run([*command,*flags,str(file),"-o",str(LIB)],check=True)


def load(n):
    lib=solve.kernel(LIB,True,road=True)
    lib.athens_size.argtypes=[ctypes.c_int]
    lib.athens_size.restype=None
    lib.athens_size(n)
    return lib


if __name__=="__main__":
    build()
