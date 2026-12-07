"""Verify the current ten-method source set without rewriting historical migration evidence."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import stat
import sys

SCRIPTS=next(p/'scripts' for p in Path(__file__).resolve().parents if (p/'scripts/project_paths.py').is_file())
sys.path.insert(0,str(SCRIPTS))
from project_paths import WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as EXT, configure_imports
configure_imports(('static_profit',))
from profit_core import verify_research_freeze
from acquire_additional_baselines import verify as verify_new

CC=ROOT/'CC_Compare'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full-archive',action='store_true',help='also verify the original reorganisation archive without rewriting it')
    a=p.parse_args()
    registry=read(CC/'configs/methods.json');selected=registry['selected_by_user']
    assert len(selected)==10 and len(set(selected))==10
    assert {p.name for p in CC.iterdir() if p.is_dir()}=={'data','models','scripts','configs','docs','results','checkpoints'}
    assert {p.name for p in (CC/'models').iterdir() if p.is_dir()}==set(selected)
    for method in registry['methods']:
        if method.get('native_entry'):assert (CC/method['native_entry']).is_file(),method['native_entry']
    plan=read(EXT/'results/cc_compare_organization_20261021/migration_manifest.json')
    old_count=0
    for r in plan['copied_files']:
        if r['destination'].startswith('models/'):
            path=CC/r['destination'];assert sha(path)==r['sha256'],str(path);old_count+=1
    new=verify_new()
    pins=read(CC/'configs/SOURCE_PINS.json')
    assert len(pins)==9 and set(r['method'] for r in pins)==set(selected)-{'VNS'}
    for pin in pins:
        prov=ROOT/pin['original_provenance']
        assert sha(prov)==pin['original_provenance_sha256'],str(prov)
        assert read(prov)['commit']==pin['commit']
    datasets=read(CC/'data/DATASET_MANIFEST.json')['files']
    assert len(datasets)==56 and sum(r['eligible'] for r in datasets)==47
    for r in datasets:
        assert sha(CC/'data'/r['path'])==r['sha256']
        assert sha(ROOT/r['original_frozen_path'])==r['sha256']
    for path in (CC/'scripts').glob('*.py'):ast.parse(path.read_text(encoding='utf-8'))
    for method in selected:
        for directory,dirs,files in __import__('os').walk(CC/'models'/method,followlinks=False):
            for name in dirs+files:
                path=Path(directory)/name;s=path.lstat()
                assert not (stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400),str(path)
                assert name!='.git','nested Git metadata is not part of the source snapshots'
    if a.full_archive:
        from reorganize_cc_compare_20261021 import validate_tree,LEGACY,REPORT
        validate_tree(LEGACY,read(REPORT/'legacy_inventory.json'),hashes=True)
    result=dict(status='PASS',methods=selected,method_count=10,official_source_snapshots=9,
                custom_vns_implementations=1,original_active_source_files_verified=old_count,
                new_source_assets_verified=new,source_pins_verified=len(pins),
                source_dataset_files_verified=56,eligible_cases=47,
                scientific_freeze=verify_research_freeze(),full_archive_verified=a.full_archive,
                historical_migration_manifest_modified=False,formal_tests_run=False)
    dest=CC/'results/source_acquisition_20261021/verification.json'
    dest.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))

if __name__=='__main__':main()
