from pathlib import Path
import importlib.util,json
r=Path.cwd();o=r/'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021'
spec=importlib.util.spec_from_file_location('rules',r/'tools/scan_staged_secrets.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
p=json.loads((o/'git_plan.json').read_text(encoding='utf8'));findings=[];upstream=0
for n in p['add_or_update']:
 hits=m.scan_bytes((o/'snapshot_blobs'/p['add_or_update'][n]['sha256']).read_bytes())
 if not hits:continue
 if ('/comparisons/static_coldchain/upstream/' in n or n.startswith('CC_Compare/models/')) and all(k=='R3_credential_assignment' for k,v in hits):upstream+=1
 else:findings.append(dict(path=n,hits=hits))
(o/'literal_rule_preview.json').write_text(json.dumps(dict(findings=findings,upstream_source_files_with_generic_assignment_hits=upstream),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(dict(findings=findings,upstream=upstream),ensure_ascii=False))
