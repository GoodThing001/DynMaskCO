"""Load Windows binaries built from the archived ORDER_SPLIT sources."""
import ctypes
import os
from pathlib import Path
import subprocess
from types import ModuleType


HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent
ARCHIVE=(PROJECT/"round142/deployment01/bundle/research/maskco_v2_20261203/round142/v1")
NATIVE=HERE/"native"


def build():
    zig=PROJECT/"round33/collect_tools/zig/ziglang/zig.exe"
    NATIVE.mkdir(exist_ok=True)
    for stem in ("masked_repair","split_order"):
        path=NATIVE/f"{stem}.dll"
        if not path.exists():
            subprocess.run([str(zig),"c++","-O3","-std=c++17","-shared",str(ARCHIVE/f"{stem}.cpp"),
                            "-o",str(path)],check=True)


def configure(frozen):
    frozen.ASSETS=ARCHIVE
    if os.name!="nt":
        return
    # fcntl is required only by the archival on-demand compiler. This runner builds before workers start.
    with frozen._frozen_imports(fcntl=ModuleType("fcntl")):
        pool,block,_,_=frozen._asset_modules()
    p=ctypes.CDLL(str(NATIVE/"masked_repair.dll"))
    p.route_score.argtypes=[pool.F64,pool.F64,pool.F64,pool.I32,ctypes.c_int]
    p.route_score.restype=ctypes.c_double
    p.repair_batch.argtypes=[pool.F64,pool.F64,pool.F64,pool.F64,pool.I32,ctypes.c_int,pool.I32,pool.I32,
                             ctypes.c_uint,ctypes.c_double,ctypes.c_double,ctypes.c_int,ctypes.c_int,ctypes.c_int,pool.I64]
    p.repair_batch.restype=None
    fn=ctypes.CDLL(str(NATIVE/"split_order.dll")).split_order
    fn.argtypes=[block.F64,block.F64,block.F64,block.I32,ctypes.c_int,block.I32,block.I64]
    fn.restype=ctypes.c_double
    pool.library=lambda:p
    block.library=lambda:fn


if __name__=="__main__":
    build()
