"""Bring back actual recovery proof and independently replay the fixed before panel."""
import hashlib
import json
from pathlib import Path
import sys
import static_rrp_remote as ssh
from comparison_stage3_remote import LOCAL,remote,METHODS,write,sha
def main():
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json');r=remote(s);f=c.open_sftp();verified={}
    try:
        for m in METHODS:
            for name in ['parent_loaded.json','next_update_resume.json','identity.json','sealed_plan.json','freeze_before.json','train_panel_before.json']:
                with f.file(r+'/outputs/'+m+'/'+name,'rb') as x:data=x.read()
                target=LOCAL/'preflight'/m/name;target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as x:x.write(data)
                verified[m+'/'+name]=hashlib.sha256(data).hexdigest()
            proof=json.loads((LOCAL/'preflight'/m/'next_update_resume.json').read_text(encoding='utf-8'));assert proof['passed'] and proof['probe_updates_discarded'] and proof['formal_cursor_after_probe']==proof['checkpoint_cursor']
    finally:f.close();c.close()
    write(LOCAL/'preflight_download_manifest.json',dict(files=verified))
    sys.path.insert(0,str(ssh.EXT/'scripts'))
    from project_paths import configure_imports
    configure_imports(('static_profit',))
    from experiment_scope import Scope,restricted_scope
    from profit_core import ProfitTask,verify_research_freeze
    count=0
    with restricted_scope(Scope('stage3-local-preflight-replay',frozenset([(0,'train','r101')]),frozenset(['infer']))):
        for m in METHODS:
            data=json.loads((LOCAL/'preflight'/m/'train_panel_before.json').read_text(encoding='utf-8'))
            for record in data['records']:
                item=record['item'];assert item['case']=='r101';task=ProfitTask('r101',fold=0,role='train',**item['condition'])
                pairs=[(record['initial_routes'],record['initial_score'])]
                for kind in ['greedy','sampled']:pairs.extend(zip(record[kind+'_routes'],record[kind+'_scores']))
                for routes,score in pairs:
                    actual=task.evaluate(routes,audit=True)
                    for key in ['net_benefit_U','equivalent_loss_cost_U','minimum_quality','distance_km','used_vehicles']:assert abs(actual[key]-score[key])<=1e-7,(m,key)
                    count+=1
    result=dict(all_four_real_next_updates_exact=True,probe_updates_not_counted=True,independent_train_solutions_replayed=count,freeze=verify_research_freeze(),formal_test_enabled=False)
    write(LOCAL/'preflight_independent_replay.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='freeze'}))
if __name__=='__main__':main()
