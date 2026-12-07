"""Write-once local launch ledger; no server actions or route execution."""
import datetime
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
O=E/'results/static_delivery/wm_mechanism_20261021'

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    receipt=O/'launch_ledger_receipt.json'
    if receipt.exists():raise ValueError('launch already recorded; never duplicate')
    started=read(O/'remote/wm01/started.json');admitted=read(O/'remote/wm01/prelaunch_admission.json')
    assert sha(O/'remote/wm01/prelaunch_admission.json')==started['prelaunch_admission_sha256']
    assert not admitted['selected_compute_apps'] and not admitted['sharing_permitted']
    assert started['gpu_identity'][2]==admitted['expected_gpu_uuid'] and len(started['cores'])==1
    assert started['timeout_s']==12600 and not started['queue_in_experiment_budget']
    localtime=datetime.datetime.fromisoformat(started['launch_recorded_utc']).astimezone(datetime.timezone(datetime.timedelta(hours=8)))
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json'
    before=O/'development_ledger_before_launch.json'
    if before.exists():raise ValueError('launch ledger snapshot exists')
    before.write_bytes(ledger.read_bytes());l=read(ledger)
    record=dict(status='STARTED_ONCE_RESULTS_PENDING',launch_time_Asia_Shanghai=localtime.isoformat(),
        gpu_index=started['gpu_index'],gpu_uuid=admitted['expected_gpu_uuid'],cores=started['cores'],timeout_s=12600,
        session=started['session'],plan_sha256=started['plan_sha256'],queue_in_experiment_budget=False,
        queue_observed_elapsed_s=admitted['queue_observed_elapsed_s'],primary_launches=1,primary_retries=0,
        new_validation_configurations=0,new_training_steps=0,parent_budget='maskco_base/fold0 12/12 unchanged',
        m1='STOP',monitor='PAUSED',formal_test_open=False,sharing_permitted=False,
        previous_ledger_sha256=sha(before),prelaunch_snapshot='results/static_delivery/wm_mechanism_20261021/remote/wm01/prelaunch_admission.json')
    l['wm_train_mechanism_launch']=record;dump(ledger,l)
    banner=f"> WM训练机制已于{localtime.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）在空闲5090物理卡{started['gpu_index']}启动一次；CPU{started['cores']}，独立tmux，12600秒上限，结果待完成及独立核验。启动前UUID/驻留进程/CPU和SHA已复查并保存快照，未共享GPU；排队不计实验时长。96单元与预算不变，监控PAUSED。以下未启动条目保留为历史。\n\n"
    for entry in (E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md'):
        snapshot=O/('entry_before_launch_'+entry.name)
        if snapshot.exists():raise ValueError('launch entry snapshot exists')
        old=entry.read_bytes();snapshot.write_bytes(old);entry.write_text(banner+old.decode('utf-8'),encoding='utf-8')
    dump(receipt,record);print(json.dumps(record,ensure_ascii=False))

if __name__=='__main__':main()
