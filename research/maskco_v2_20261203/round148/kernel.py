"""Build an equivalent native acceleration from the frozen repair source."""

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
    edited.write_text(optimize(source), encoding='utf-8')
    compile_source(frozen, original, compiler)
    compile_source(edited, cached, compiler)
    return original, cached


def optimize(source):
    score = """    double value(const Route& route) {
        ++calls;"""
    specialized = """    double value(const Route& route) {
        ++calls;
        return p[0] == 1. ? score<true>(route) : score<false>(route);
    }

    template<bool UnitSpeed>
    double travel(double link) const {
        if constexpr (UnitSpeed) return link;
        return link / p[0];
    }

    template<bool UnitSpeed>
    double score(const Route& route) {"""
    heap_source = """            std::sort(slots.begin(),slots.end(),distance_order);
            const Slot* first=nullptr;
            bool protected_slot=false;
            for (const Slot& s:slots) {
                if (first && s.detour>first->detour) break;"""
    changes = {
        score:specialized,
        'prefix += link / p[0];':'prefix += travel<UnitSpeed>(link);',
        'prefix - arc(prev, 0) / p[0]':'prefix - travel<UnitSpeed>(arc(prev, 0))',
        'at + arc(prev, i) / p[0]':'at + travel<UnitSpeed>(arc(prev, i))',
        'at += arc(prev, 0) / p[0];':'at += travel<UnitSpeed>(arc(prev, 0));',
        heap_source:(HERE/'slot_heap.inc').read_text(encoding='utf-8').rstrip()
    }
    for original, replacement in changes.items():
        if source.count(original) != 1:
            raise ValueError('Frozen native acceleration requires the original source layout')
        source = source.replace(original,replacement)
    return source
