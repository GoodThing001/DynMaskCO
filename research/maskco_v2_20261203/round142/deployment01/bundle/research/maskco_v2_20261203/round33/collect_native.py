"""Run the frozen first-reconstruction trace on a single admitted CPU."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
F64 = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
I32 = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
I64 = np.ctypeslib.ndpointer(dtype=np.int64, flags="C_CONTIGUOUS")


def instrument(source):
    hook, export = [(HERE / f"collect_native_{part}.inc").read_text() for part in ("hook", "export")]
    signature = "Solution reconstruct(Economy& e"
    regret = "            insert_customer(e,rebuilt,values,pending[winner],chosen);"
    greedy = "    } else for (int i:mask) insert_customer(e,rebuilt,values,i,choose_slot(e,heat,rebuilt,values,i,false).best);"
    step = "        ++iterations;"
    for anchor in (signature, regret, greedy, step, "    return rebuilt;"):
        if source.count(anchor) != 1:
            raise ValueError(f"Frozen instrumentation location is ambiguous: {anchor}")
    source = "#include <iomanip>\n#include <sstream>\n#include <string>\n" + source
    source = source.replace(signature, hook + "\n" + signature)
    source = source.replace(regret, "            collect_step(e,rebuilt,values,mask,pending,pending[winner],chosen,heat,true);\n" + regret)
    source = source.replace(greedy, """    } else {
        for (size_t index = 0; index < mask.size(); ++index) {
            int i = mask[index];
            auto choice = choose_slot(e,heat,rebuilt,values,i,false);
            if (collect_trace) {
                Route pending(mask.begin() + index, mask.end());
                collect_step(e,rebuilt,values,mask,pending,i,choice.best,heat,false);
            }
            insert_customer(e,rebuilt,values,i,choice.best);
        }
    }""")
    source = source.replace("    return rebuilt;", "    if (collect_trace) collect_trace->reconstructed = rebuilt;\n    return rebuilt;")
    source = source.replace(step, step + "\n        if (collect_trace && collect_trace->complete) break;")
    return source + "\n" + export


def compile_library(source, output, compiler):
    command = [compiler, "-static-libgcc", "-static-libstdc++", "-static"] if sys.platform == "win32" else [compiler, "-fPIC"]
    subprocess.run([*command, "-std=c++17", "-O3", "-shared", str(source), "-o", str(output)],
                   check=True)
    library = ctypes.CDLL(str(output))
    library.repair_batch.argtypes = [F64, F64, F64, F64, I32, ctypes.c_int, I32, I32, ctypes.c_uint,
                                    ctypes.c_double, ctypes.c_double, ctypes.c_int, ctypes.c_int, ctypes.c_int, I64]
    library.repair_batch.restype = None
    return library


def pack(routes):
    buffer = np.full(201, -1, np.int32)
    sequence = [node for index, route in enumerate(routes) for node in ((0, *route) if index else route)]
    buffer[:len(sequence)] = sequence
    return buffer


def unpack(buffer):
    routes = [[]]
    for value in buffer:
        if value < 0:
            return routes
        if value == 0:
            routes.append([])
        else:
            routes[-1].append(int(value))
    raise ValueError("Incomplete native route buffer")


def main(cpu, output, frozen, compiler):
    process = psutil.Process()
    process.cpu_affinity([cpu])
    if process.cpu_affinity() != [cpu]:
        raise ValueError("Expected single admitted core")

    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    inputs = json.loads((output / "inputs.json").read_text(encoding="utf-8"))
    build = output / "native_build"
    build.mkdir(exist_ok=True)
    suffix = ".dll" if sys.platform == "win32" else ".so"
    product = build / "collect_instrumented.cpp"
    product.write_text(instrument(frozen.read_text(encoding="utf-8")), encoding="utf-8")
    started = perf_counter()
    original = compile_library(frozen, build / ("original" + suffix), compiler)
    kernel = compile_library(product, build / ("instrumented" + suffix), compiler)
    compile_seconds = perf_counter() - started
    kernel.collect_repair.argtypes = [F64, F64, F64, F64, I32, I32, ctypes.c_uint, ctypes.c_int,
                                     I32, I32, I32, I32, I64]
    kernel.collect_repair.restype = ctypes.c_char_p
    kernel.route_score.argtypes = [F64, F64, F64, I32, ctypes.c_int]
    kernel.route_score.restype = ctypes.c_double
    arrays = {case: tuple(np.ascontiguousarray(item[key], dtype=np.float64) for key in ("nodes", "distance", "params"))
              for case, item in inputs.items()}
    negative = {case: np.ascontiguousarray(-args[1]) for case, args in arrays.items()}
    traces = []
    started = perf_counter()
    for pool_id, pool in manifest["pools"].items():
        args, heat = arrays[pool["case"]], negative[pool["case"]]
        group = np.asarray(pool["customers"], dtype=np.int32)
        initial = pack(pool["parent_routes"])
        focal_indices = np.asarray(pool["regret_focal_indices"], dtype=np.int32)
        for mode, label in enumerate(("greedy", "regret")):
            current, best, rebuilt = (np.full(201, -1, np.int32) for _ in range(3))
            stats = np.zeros(3, dtype=np.int64)
            contexts = json.loads(kernel.collect_repair(*args, heat, group, initial, pool["repair_seed"], mode,
                                                        focal_indices, current, best, rebuilt, stats))
            if len(contexts) != 3:
                raise ValueError(f"Did not observe a complete reconstruction for {pool_id}/{label}")
            if len(traces) < 2:
                plain, plain_best = initial.copy(), initial.copy()
                plain_stats = np.zeros(3, dtype=np.int64)
                original.repair_batch(*args, heat, group, len(group), plain, plain_best, pool["repair_seed"],
                                    20., 1.5, 0, mode, int(stats[0]), plain_stats)
                if unpack(plain) != unpack(current) or unpack(plain_best) != unpack(best) or not np.array_equal(stats, plain_stats):
                    raise ValueError("Native trace changed repair behavior")
            routes = unpack(rebuilt)
            value = sum(kernel.route_score(*args, np.asarray(route, np.int32), len(route)) for route in routes)
            traces.append({"pool_id": pool_id, "mode": label, "draws": int(stats[0]), "native_route_calls": int(stats[2]),
                           "contexts": contexts, "reconstructed_routes": routes, "reconstructed_U": value})
    result = {"cpu": cpu, "platform": sys.platform, "compiler": str(compiler), "original_kernel_parity_checks": 2,
              "compile_s": compile_seconds, "trace_s": perf_counter() - started, "trajectories": traces}
    (output / "native.json").write_text(json.dumps(result, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Collected {len(traces)} native reconstructions on CPU {cpu}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--source", type=Path, default=HERE / "masked_repair.cpp")
    parser.add_argument("--compiler", default="g++")
    options = parser.parse_args()
    main(options.cpu, options.output.resolve(), options.source.resolve(), options.compiler)
