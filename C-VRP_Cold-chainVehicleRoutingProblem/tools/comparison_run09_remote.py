"""Read-only status of the single authorized GPU1 paired RF queue."""
import json
import comparison_run06_remote as m

LOCAL=m.LOCAL.parent/'run09_rf_gpu1_paired'
REMOTE=m.BASE+'/run09_rf_gpu1_paired'
WORK=REMOTE+'/workspace'
PY=REMOTE+'/env/bin/python'


def status(c):
    code='''import pathlib,json,subprocess
r=pathlib.Path(REMOTE);d={}
for n in ['queue_started.json','queue_complete.json','gpu_latest.json','A_started.json','B_started.json','A_not_started.json','B_not_started.json']:
 if (r/n).exists():d[n]=json.loads((r/n).read_text())
for b in ['A','B']:
 for n in ['progress.json','panel_before_progress.json','panel_after_progress.json','epoch22_review.json','epoch23_review.json','complete.json','failure.json','timeout.json','resource_accounting.json','next_update_resume.json']:
  p=r/'outputs'/b/n
  if p.exists():d[b+'/'+n]=json.loads(p.read_text())
 if (r/(b+'.exit')).exists():d[b+'/exit']=int((r/(b+'.exit')).read_text())
d['gpu_now']=subprocess.run(['nvidia-smi','-i','1','--query-gpu=index,uuid,name,memory.used,memory.free,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True).stdout
print(json.dumps(d))'''.replace('REMOTE',repr(REMOTE))
    d=m.query(c,code)
    (LOCAL/'live_status.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    return d


if __name__=='__main__':
    c,_=m.ssh.connect(m.ROOT/'.vscode/sftp.json')
    try:print(json.dumps(status(c)))
    finally:c.close()
