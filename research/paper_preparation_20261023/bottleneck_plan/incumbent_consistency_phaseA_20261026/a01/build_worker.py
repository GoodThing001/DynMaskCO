"""One isolated complete native build followed by one submission-only check."""
import datetime
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import sysconfig
import time
import traceback

OUT = Path(__file__).resolve().parent
START = time.monotonic()
os.sched_setaffinity(0, {1})
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'
os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['JAX_PLATFORMS'] = 'cpu'
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
os.environ['CMAKE_BUILD_PARALLEL_LEVEL'] = '1'
import psutil

RECORD = dict(status='RUNNING', phase='initialization', stages=[], peak_tree_RSS_bytes=0,
              build_identity='222cce7+storage_guard_v1', source_commit='222cce7',
              cpu_affinity=sorted(os.sched_getaffinity(0)), GPU=False, numeric_threads=1,
              started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              phase_B_started=False, p07_started=False, shared_environment_modified=False,
              dependency_installations=0, retries=0, route_evaluations=0, run=0,
              solve=0, presolve=0, passModel=0, setSolution=0, getSolution=0)


def persist():
    RECORD['elapsed_s'] = time.monotonic() - START
    (OUT / 'build_result.json').write_text(json.dumps(RECORD, indent=2, allow_nan=False))


def step(name, command, cap=None):
    RECORD['phase'] = name
    entry = dict(name=name, command=command, started_s=time.monotonic()-START)
    RECORD['stages'].append(entry)
    persist()
    deadline = min(START + 1800, time.monotonic() + (cap if cap else 1800))
    with (OUT / (name+'.stdout')).open('wb') as stdout, (OUT / (name+'.stderr')).open('wb') as stderr:
        child = subprocess.Popen(command, stdout=stdout, stderr=stderr, env=os.environ.copy(), start_new_session=True)
        try:
            while child.poll() is None:
                tree = [psutil.Process(os.getpid()), *psutil.Process(os.getpid()).children(recursive=True)]
                rss = 0
                for process in tree:
                    try:
                        rss += process.memory_info().rss
                        if process.cpu_affinity() != [1]:
                            raise RuntimeError('Own process left the declared CPU affinity')
                    except (psutil.NoSuchProcess, psutil.ZombieProcess):
                        pass
                RECORD['peak_tree_RSS_bytes'] = max(RECORD['peak_tree_RSS_bytes'], rss)
                if rss > 4*1024**3:
                    raise MemoryError('Own tree RSS exceeded 4 GiB')
                if time.monotonic() >= deadline:
                    raise TimeoutError(name+' reached its declared wall limit')
                persist()
                time.sleep(.5)
            entry['exit_code'] = child.returncode
            entry['elapsed_s'] = time.monotonic()-START-entry['started_s']
            if child.returncode:
                raise RuntimeError(name+' failed with exit '+str(child.returncode))
        except BaseException:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            entry['exit_code'] = child.returncode
            entry['elapsed_s'] = time.monotonic()-START-entry['started_s']
            raise
        finally:
            persist()


def main():
    import pybind11
    import shutil
    source = OUT/'source_archive/HiGHS-222cce7'
    original = (source/'src/mip/HighsMipSolverData.cpp').read_bytes()
    if original != (OUT/'HighsMipSolverData.original.cpp').read_bytes():
        raise ValueError('Fixed full source and reviewed original source differ')
    patched = OUT/'patched_source'
    shutil.copytree(source, patched)
    (patched/'src/mip/HighsMipSolverData.cpp').write_bytes((OUT/'HighsMipSolverData.patched.cpp').read_bytes())
    binding = patched/'src/highs_bindings.cpp'
    if not binding.is_file() or 'PYBIND11_MODULE(_core' not in binding.read_text():
        raise ValueError('The fixed source lacks the original _core binding entry')
    RECORD['binding_source'] = str(binding)
    RECORD['pybind11_version'] = pybind11.__version__
    RECORD['python'] = sys.version
    RECORD['original_Version_txt'] = (source/'Version.txt').read_text()
    RECORD['source_math_changes'] = ['src/mip/HighsMipSolverData.cpp: reviewed storage guard only']
    build = OUT/'native_build'
    # These are version metadata used by SciPy's Meson build for this exact source.
    os.environ.update(HIGHS_MAJOR='1', HIGHS_MINOR='8', HIGHS_PATCH='0')
    step('configure', ['cmake', '-S', str(patched), '-B', str(build), '-G', 'Ninja',
         '-DCMAKE_C_COMPILER=/usr/bin/gcc', '-DCMAKE_CXX_COMPILER=/usr/bin/g++',
         '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_SHARED_LIBS=OFF', '-DBUILD_TESTING=OFF',
         '-DZLIB=OFF', '-DCMAKE_POSITION_INDEPENDENT_CODE=ON',
         '-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF'])
    config = build/'HConfig.h'
    text = config.read_text()
    if '#define HIGHS_GITHASH "n/a"' not in text:
        raise ValueError('Unexpected generated source identity metadata')
    config.write_text(text.replace('#define HIGHS_GITHASH "n/a"', '#define HIGHS_GITHASH "222cce7"'))
    RECORD['generated_build_metadata'] = dict(base_githash='222cce7',
        artifact_identity='222cce7+storage_guard_v1', version='1.8.0',
        note='Base commit string is not evidence of an unpatched binary')
    step('native_compile', ['cmake', '--build', str(build), '--target', 'highs', '--parallel', '1'])
    library = build/'lib/libhighs.a'
    if not library.is_file():
        raise FileNotFoundError('Declared static native library was not produced')
    isolated = OUT/'isolated_binding'
    isolated.mkdir()
    extension = isolated/('_core'+sysconfig.get_config_var('EXT_SUFFIX'))
    includes = [patched/'src', build, patched/'extern', patched/'extern/pdqsort', patched/'extern/filereaderlp',
                Path(sysconfig.get_path('include')), Path(pybind11.get_include())]
    step('binding_compile', ['/usr/bin/g++', '-O3', '-DNDEBUG', '-shared', '-std=c++17', '-fPIC',
         '-fvisibility=hidden', '-fvisibility-inlines-hidden', '-pthread',
         *['-I'+str(p) for p in includes], str(binding), str(library), '-o', str(extension)])
    RECORD['full_native_build_complete'] = True
    RECORD['static_library'] = str(library)
    RECORD['extension'] = str(extension)
    RECORD['extension_bytes'] = extension.stat().st_size
    persist()
    step('submission_readback', [sys.executable, '-B', str(OUT/'readback_once.py')], cap=60)
    readback = json.loads((OUT/'readback_result.json').read_text())
    RECORD.update(passModel=readback['counts']['passModel'], setSolution=readback['counts']['setSolution'],
                  getSolution=readback['counts']['getSolution'], runtime_adoption_verified=False,
                  status='PASS_PHASE_A_NO_SOLVE', phase='complete')
    if time.monotonic()-START > 1800:
        raise TimeoutError('Complete phase A exceeded 1800 seconds')


if __name__ == '__main__':
    try:
        main()
        code = 0
    except BaseException as exc:
        RECORD.update(status='NOT_COMPLETE', error=type(exc).__name__, message=str(exc), traceback=traceback.format_exc())
        if RECORD['phase'] == 'submission_readback':
            RECORD.update(passModel=None, setSolution=None, getSolution=None)
        code = 1
    persist()
    (OUT/'run.exit').write_text(str(code)+'\n')
    raise SystemExit(code)
