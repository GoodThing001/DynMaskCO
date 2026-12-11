"""Build the Linux payload from original sources and registered development data."""

import argparse
import json
from pathlib import Path
from shutil import copyfile
import tarfile

from v1_prepare import stage as stage_frozen_v1

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V2 = HERE.parent.relative_to(ROOT)
ENTRY = HERE.relative_to(ROOT)
EXT = Path('C-VRP_Cold-chainVehicleRoutingProblem')


def stage(output):
    output.mkdir(exist_ok=False)
    bundle = output / 'bundle'
    bundle.mkdir()
    manifest = V2 / 'data/vrppdl_manifest.json'
    data = json.loads((ROOT / manifest).read_text(encoding='utf-8'))
    days = [row['raw_file'] for row in data['cases'] if row['role'] == 'development']
    if len(days) != 10:
        raise ValueError('Expected ten registered development dates')
    files = set(map(Path, days))
    files.update(Path(p) for p in (HERE / 'v2_python_dependencies.txt').read_text(encoding='utf-8-sig').splitlines() if p)
    files.update(ENTRY / name for name in ('runner.py', 'v2_arms.py', 'v2_python_dependencies.txt'))
    files.update((manifest, V2 / 'round47/size01/sized_split.cpp',
                  EXT / 'configs/static_delivery/publication_model_v1.json', EXT / 'tools/preflight_publication_model_v1.py'))
    for path in sorted(files):
        target = bundle / path
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / path, target)
    stage_frozen_v1(bundle)
    with tarfile.open(output / 'bundle.tar.gz', 'x:gz', compresslevel=1) as archive:
        for child in sorted(bundle.iterdir()):
            archive.add(child, arcname=child.name)
    print(f'Staged {sum(p.is_file() for p in bundle.rglob("*"))} files with ten development sources.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    stage(parser.parse_args().output.resolve())
