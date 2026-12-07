"""Hash only explicit delivery trees; never traverse environments or junctions."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT,EXTENSION_ROOT as EXT
OUT=ROOT/'CC_Compare/results/ten_methods_20261021/run01'

def main():
    files=[p for p in OUT.iterdir() if p.is_file() and p.name!='DELIVERY_SHA256.json']
    for name in ['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR','ALNS','VNS','dependency_locks','budget']:
        files.extend(p for p in (OUT/name).rglob('*') if p.is_file())
    files.append(OUT/'workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx')
    files.extend([OUT/'workbook/build.mjs',OUT/'workbook/workbook_verification.json',OUT/'workbook/formula_errors.ndjson'])
    files.extend((EXT/'scripts/comparison_methods').glob('*.py'))
    files.extend([EXT/'scripts/tests/test_ten_method_environment.py',ROOT/'CC_Compare/scripts/run_constructive.py',
        ROOT/'CC_Compare/configs/ten_method_development_v1.json',ROOT/'CC_Compare/configs/methods.json',
        ROOT/'CC_Compare/configs/SOURCE_PINS.json',ROOT/'CC_Compare/docs/十方法复现_开发验证_v2.md'])
    for name in ['ten_methods_remote.py','launch_ten_validation.py','audit_ten_methods.py','verify_ten_checkpoints.py',
        'verify_ten_delivery.py','seal_ten_methods.py','write_ten_method_report.py','manifest_ten_delivery.py']:
        files.append(EXT/'tools'/name)
    files.extend((ROOT/'CC_Compare/checkpoints/ten_methods_20261021').glob('*.json'))
    manifest={}
    for p in sorted(set(files)):
        assert not p.is_symlink() and p.is_relative_to(ROOT)
        manifest[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    data=dict(files=manifest,number_of_files=len(manifest),
        large_historical_reference_checkpoints='hashes separately verified in historical_checkpoint_identity_audit.json',
        excluded='virtual environments, node_modules junction, author-source copies, render previews',
        formal_test_enabled=False,submitted_or_pushed=False)
    (OUT/'DELIVERY_SHA256.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(files=len(manifest),manifest_sha256=hashlib.sha256((OUT/'DELIVERY_SHA256.json').read_bytes()).hexdigest())))

if __name__=='__main__':main()
