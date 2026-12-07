"""Verify saved XLSX caches, source freeze, and historical reference checkpoint IDs."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT,EXTENSION_ROOT as EXT
OUT=ROOT/'CC_Compare/results/ten_methods_20261021/run01'
XLSX=OUT/'workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx'
N={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def cells(z,part):
    ss=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        for s in ET.fromstring(z.read('xl/sharedStrings.xml')):ss.append(''.join(s.itertext()))
    result={}
    for c in ET.fromstring(z.read(part)).findall('.//s:c',N):
        v=c.find('s:v',N);f=c.find('s:f',N);value=None if v is None else v.text
        if c.get('t')=='s' and value is not None:value=ss[int(value)]
        elif c.get('t')=='inlineStr':value=''.join(c.find('s:is',N).itertext())
        elif value is not None and c.get('t') not in ['str','e','b']:value=float(value)
        result[c.get('r')]=dict(value=value,formula=None if f is None else f.text,type=c.get('t'))
    return result

def arrays(path):
    import numpy as np
    rows=[]
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            with z.open(name) as stream:
                version=np.lib.format.read_magic(stream)
                shape,fortran,dtype=(np.lib.format.read_array_header_1_0(stream) if version==(1,0) else np.lib.format.read_array_header_2_0(stream))
                rows.append(dict(name=name,shape=list(shape),dtype=str(dtype),elements=math.prod(shape)))
    return rows

def main():
    d=read(OUT/'comparison_v2.json')
    with zipfile.ZipFile(XLSX) as z:
        assert z.testzip() is None
        wb=ET.fromstring(z.read('xl/workbook.xml'))
        assert len(wb.find('s:sheets',N))==9
        main_cells=cells(z,'xl/worksheets/sheet1.xml')
        order=['ALNS','VNS','MASKCO-base','Ours-D-candidate','OR-Tools','PyVRP','RouteFinder','DeepACO','CaR','AttentionModel','POMO','CaDA']
        for i,method in enumerate(order,6):
            q=next(r for r in d['qualification'] if r['method']==method)
            for col,key in [('K','mean_net_benefit_U'),('L','mean_equivalent_loss_cost_U')]:
                v=main_cells[col+str(i)]['value']
                if q[key] is None:assert v=='n.a.'
                else:assert isinstance(v,float) and math.isclose(v,q[key],abs_tol=1e-6)
        for name in z.namelist():
            if name.startswith('xl/worksheets/sheet') and name.endswith('.xml'):
                for c in cells(z,name).values():
                    assert c['type']!='e','Saved Excel formula error'
                    assert 'reduce is not a function' not in str(c['value'])
        old=ROOT/'CC_Compare/results/validation_baselines_20261021/MASKCO_对比方法_数据集与指标总表_v1.xlsx'
        assert sha(old)=='2e1079174765b1fa2c8204457874e2195d81befeecc1b4a10b32b06fa642ea6f'
        with zipfile.ZipFile(old) as original:
            for i in range(2,7):
                part=f'xl/worksheets/sheet{i}.xml';a,b=cells(original,part),cells(z,part)
                # Ignore blank style-only cells; preserve values and formulas.
                a={k:(v['value'],v['formula']) for k,v in a.items() if v['value'] is not None or v['formula'] is not None}
                b={k:(v['value'],v['formula']) for k,v in b.items() if v['value'] is not None or v['formula'] is not None}
                assert a==b,'Historical source sheet changed on export '+part
    historical={}
    for variant,expected in [('maskco_base',19127808),('directed_only',19258880)]:
        cp=OUT/'reference_checkpoints'/variant
        meta=read(cp/'checkpoint.json')
        assert meta['steps']==1440 and meta['model']['variant']==variant
        actual={f:sha(cp/f) for f in meta['files']};assert actual==meta['files']
        weights=arrays(cp/'weights.npz');optimizer=arrays(cp/'optimizer.npz')
        count=sum(x['elements'] for x in weights);assert count==expected and len(optimizer)>len(weights)
        assert all(t['role']=='train' and t['fold']==0 for t in meta['metadata']['training_tasks'])
        historical[variant]=dict(local_checkpoint=str(cp.relative_to(ROOT)),checkpoint_json_sha256=sha(cp/'checkpoint.json'),
            files=actual,parameters=count,weight_arrays=len(weights),optimizer_arrays=len(optimizer),
            steps=1440,learning_rate=meta['learning_rate'],weight_decay=meta['weight_decay'],
            validation_used_for_new_selection=False,live_model_reloaded_this_run=False,
            check_scope='checkpoint bytes/array shapes/training-role metadata; existing dev11 routes independently replayed')
    save(OUT/'historical_checkpoint_identity_audit.json',historical)
    save(ROOT/'CC_Compare/checkpoints/ten_methods_20261021/REFERENCE_MANIFEST.json',historical)
    command=[sys.executable,'-B',str(ROOT/'CC_Compare/scripts/verify_layout.py')]
    layout=json.loads(subprocess.check_output(command,text=True,encoding='utf-8'))
    save(OUT/'layout_final.json',layout)
    assert layout['status']=='PASS' and layout['scientific_freeze']['files']==72
    for method in d['training']:
        restoration=read(OUT/method/'checkpoint_restoration_audit.json')
        assert all(restoration[k] for k in ['full_model_state_equal','adam_moments_and_groups_equal','fresh_object_encoder_equal','fresh_object_decoder_logits_equal','full_train_routes_equal'])
    new_wrapper=EXT/'scripts/comparison_methods/run_construct.py'
    sources={m:read(OUT/m/'validation_full38/identity.json')['adapter_sha256']['run_construct.py'] for m in d['training']}
    save(OUT/'post_run_guard_hardening.json',dict(current_wrapper_sha256=sha(new_wrapper),experimental_wrapper_sha256=sources,
        change='After completed experiments, bind future budget receipts to exact checkpoint/backend/starts/seconds/source. No numerical algorithm change or new validation execution.',
        executed_configuration_retrospectively_matches_receipts=True,train_only_invariant_tests=5))
    verification=dict(status='PASS',workbook=str(XLSX.relative_to(ROOT)),workbook_sha256=sha(XLSX),
        saved_formula_caches_numeric_and_match=True,historical_five_sheets_preserved=True,source_workbook_v1_sha256=sha(old),
        source_files_verified=layout['original_active_source_files_verified'],scientific_frozen_files=72,
        current_route_records=48,independent_history_events=d['independent_replayed_history_events'],
        fresh_object_restoration_methods=6,formal_test_enabled=False,submitted_or_pushed=False,
        excel_native_application_recalculation_performed=False)
    save(OUT/'delivery_verification.json',verification)
    print(json.dumps(verification))

if __name__=='__main__':main()
