"""Build an exact-score memoizing variant from the frozen repair source."""

import ctypes
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
F64 = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
I32 = np.ctypeslib.ndpointer(dtype=np.int32, flags='C_CONTIGUOUS')
I64 = np.ctypeslib.ndpointer(dtype=np.int64, flags='C_CONTIGUOUS')


def load(path):
    lib = ctypes.CDLL(str(path))
    lib.route_score.argtypes = [F64, F64, F64, I32, ctypes.c_int]
    lib.route_score.restype = ctypes.c_double
    lib.repair_batch.argtypes = [F64, F64, F64, F64, I32, ctypes.c_int, I32, I32,
                                ctypes.c_uint, ctypes.c_double, ctypes.c_double,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, I64]
    lib.repair_batch.restype = None
    return lib


def compile_source(source, destination, compiler):
    flags = ['-static-libgcc', '-static-libstdc++'] if sys.platform == 'win32' else ['-fPIC']
    subprocess.run([compiler, '-O3', '-std=c++17', *flags, '-shared', str(source),
                    '-o', str(destination)], check=True)


def build(frozen, directory, compiler='g++'):
    directory.mkdir(exist_ok=False)
    suffix = '.dll' if sys.platform == 'win32' else '.so'
    original = directory / ('frozen' + suffix)
    cached = directory / ('cached' + suffix)
    edited = directory / 'cached.cpp'
    source = frozen.read_text(encoding='utf-8')
    anchor = '    double value(const Route& route) {\n        ++calls;'
    if source.count(anchor) != 1:
        raise ValueError('The strict route scoring entry differs from frozen source')
    expanded = source.replace(anchor, (HERE/'memo.inc').read_text(encoding='utf-8').rstrip())
    edited.write_text('#include <unordered_map>\n' + expanded, encoding='utf-8')
    compile_source(frozen, original, compiler)
    compile_source(edited, cached, compiler)
    return original, cached
