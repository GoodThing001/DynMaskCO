"""Build a portable pilot from the admitted development bundle and tested kernels."""

import argparse
import ast
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
V2 = HERE.parent


def definitions(path, names):
    source = path.read_text(encoding='utf-8')
    lines = source.splitlines()
    chosen = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            chosen[node.name] = '\n'.join(lines[start-1:node.end_lineno])
    return '\n\n\n'.join(chosen[name] for name in names)


def build(output):
    source = V2/'round22/bundle03'
    bundle = json.loads((source/'bundle.json').read_text(encoding='utf-8'))
    if bundle['confirmation_days_used'] != 0 or not all(bundle['frozen_sources_equal_archived_and_matched_linux'].values()):
        raise ValueError('Expected already admitted development inputs and frozen solver source')
    output.mkdir(parents=True, exist_ok=False)
    names = ('development_inputs.json', 'exported_task.py', 'v1_v2_matched.py', 'v1_then_economics.py')
    for name in names:
        shutil.copyfile(source/name, output/name)
    for folder in ('frozen_solver', 'v2'):
        shutil.copytree(source/folder, output/folder)
    for name in ('pilot.py', 'pilot_chain.py'):
        shutil.copyfile(HERE/name, output/name)
    header = ('import numpy as np\nfrom numba import njit\nfrom time import perf_counter\n'
              'from jit_alns import EPS as STRICT_EPS, JitOptions, _route_value\n\nEPS = 1e-6\n')
    frontier = definitions(V2/'round55/tail_frontier.py', ('tail_scores','pack','fast_frontier','proposals'))
    frontier = frontier.replace('core.JitOptions(task)', 'JitOptions(task)')
    tail = definitions(V2/'round50/online_tail.py', ('tail',))
    exact = definitions(V2/'round47/sized_split.py', ('evaluate',))
    (output/'tail_kernel.py').write_text('\n\n'.join([header,frontier,tail,exact])+'\n', encoding='utf-8')
    cpp = (V2/'round47/size01/sized_split.cpp').read_text(encoding='utf-8')
    (output/'sized_split.cpp').write_text(cpp.replace('__declspec(dllexport) ', ''), encoding='utf-8')
    (output/'bundle.json').write_text(json.dumps(dict(
        source='round22/bundle03', confirmation_days_used=0, frozen=bundle,
        tail_kernel_sources=['round47/sized_split.py','round50/online_tail.py','round55/tail_frontier.py']),
        indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
