# -*- coding: utf-8 -*-
"""探查远端作者资产目录结构与 provenance.json（只读，不修改任何作者文件）。"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import json, os
from pathlib import Path

def tree(p, max_depth=3, prefix=''):
    p = Path(p)
    out = []
    try:
        entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name))
    except Exception as e:
        return [prefix + '?? ' + str(e)]
    for e in entries:
        rel = e.name
        if e.is_dir():
            out.append(prefix + rel + '/')
            if prefix.count('  ') < max_depth:
                out.extend(tree(e, max_depth, prefix + '  '))
        else:
            size = e.stat().st_size
            out.append(prefix + rel + ('  [%d B]' % size))
    return out

def cat(p, limit=20000):
    p = Path(p)
    try:
        data = p.read_text(encoding='utf-8', errors='replace')[:limit]
        return data
    except Exception as e:
        return 'ERROR: %s' % e

base = '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets'
for name in ('CaDA', 'RouteFinder'):
    print('=' * 20, name, '=' * 20)
    print('\n'.join(tree(base + '/' + name)))
    prov = Path(base + '/' + name + '/provenance.json')
    if prov.exists():
        print('----- provenance.json -----')
        print(prov.read_text(encoding='utf-8', errors='replace')[:30000])
    for extra in ('README.md', 'README', 'LICENSE'):
        p = Path(base + '/' + name + '/' + extra)
        if p.exists():
            print('----- ' + extra + ' -----')
            print(p.read_text(encoding='utf-8', errors='replace')[:15000])
print('PROBE_DONE')
'''

import shlex

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
