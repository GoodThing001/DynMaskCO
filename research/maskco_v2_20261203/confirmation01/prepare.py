"""Freeze the candidate and prepare only the registered confirmation input overlay."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import tarfile

from runner import core, entries, frozen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
START = HERE.parent / 'round142'
DEPLOYED_SOURCE = START / 'deployment01/bundle'
OVERLAID = ('runner.py', 'v1_native.py', 'v2_arms.py')


def freeze():
    former = core.read(START / 'linux_formal_final01.json')['after']
    if former['formal']['status'] != 'PASS' or former['formal']['endpoints'] != 90 or former['batch_exit'] != 0:
        raise ValueError('Candidate requires the complete audited round142 matrix')
    register = core.read(HERE.parent / 'data/vrppdl_manifest.json')
    days = {r['case']: r for r in register['cases'] if r['role'] == 'confirmation'}
    if len(days) != 18:
        raise ValueError('Expected the pre-registered 18-day confirmation list')
    files = {p.relative_to(DEPLOYED_SOURCE).as_posix(): p for p in DEPLOYED_SOURCE.rglob('*') if p.is_file()}
    files.update({(START / name).relative_to(ROOT).as_posix(): START / name for name in OVERLAID})
    lock = dict(frozen_utc=datetime.now(timezone.utc).isoformat(), status='LOCKED_BEFORE_CONFIRMATION_INPUT_OPEN',
                candidate='round142 late two-layer V2, unchanged', confirmation_entries=days,
                seeds=[72941, 72942, 72943], arm_order_seed=72944, bootstrap_seed=72945,
                budget_s=60, expected_blocks=54, expected_endpoints=162,
                base_files={key: sha256(path.read_bytes()).hexdigest() for key, path in sorted(files.items())},
                confirmation_code={name:sha256((HERE / name).read_bytes()).hexdigest()
                                   for name in ('PROTOCOL.md', 'runner.py')})
    core.write(HERE / 'LOCK.json', lock)


def overlay(destination):
    lock = frozen()
    paths = []
    for row in entries().values():
        raw = ROOT / row['raw_file']
        if sha256(raw.read_bytes()).hexdigest() != row['raw_sha256']:
            raise ValueError(f'Confirmation source identity differs for {row["case"]}')
        paths.append(raw)
    for name, expected in lock['confirmation_code'].items():
        path = HERE / name
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Confirmation protocol or runner changed: {name}')
        paths.append(path)
    paths.append(HERE / 'LOCK.json')
    with tarfile.open(destination, 'x:gz', compresslevel=1) as archive:
        for path in paths:
            archive.add(path, arcname=path.relative_to(ROOT).as_posix())
    print(f'Prepared the unchanged overlay for {len(entries())} frozen confirmation dates.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('freeze', 'overlay'))
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    if args.mode == 'freeze':
        freeze()
    else:
        overlay(args.archive)
