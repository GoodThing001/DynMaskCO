"""Supersede only the owned still-waiting queue, preserving every prior byte."""
import hashlib
import json
import shlex
from pathlib import Path
import static_rrp_remote as ssh
from comparison_stage3_remote import LOCAL,remote,write
def main():
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json');r=remote(s);r5=r.rsplit('/',1)[0]+'/run05_degeneration_repair'
    f=c.open_sftp()
    try:
        for m in ['CaDA','RouteFinder']:
            try:f.stat(r5+'/'+m)
            except FileNotFoundError:pass
            else:raise RuntimeError('Diagnosis already started; do not revise a running branch')
        src=ssh.EXT/'tools/diagnose_repair_comparison_stage3_r2.py'
        with f.file(r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'+src.name,'wx') as x:x.write(src.read_bytes())
        records=[]
        for m in ['CaDA','RouteFinder']:
            ssh.execute(c,'tmux kill-session -t compare_stage3_repair_'+m)
            with f.file(r5+'/queue_'+m+'.py','rb') as x:original=x.read()
            revised=original.replace(b'/diagnose_repair_comparison_stage3.py',b'/diagnose_repair_comparison_stage3_r2.py')
            assert revised!=original
            name=r5+'/queue_'+m+'_r2.py'
            with f.file(name,'wx') as x:x.write(revised)
            command=ssh.PYTHON+' -B '+shlex.quote(name)+' > '+shlex.quote(r5+'/queue_'+m+'_r2.log')+' 2>&1'
            ssh.execute(c,'tmux new-session -d -s compare_stage3_repair_'+m+'_r2 '+shlex.quote(command))
            records.append(dict(method=m,old_queue_sha256=hashlib.sha256(original).hexdigest(),new_queue_sha256=hashlib.sha256(revised).hexdigest(),training_started_before_revision=False,old_queue_and_logs_retained=True))
        write(LOCAL.parent/'run05_degeneration_repair/queue_revision2.json',dict(records=records,reason='Native normalizer object values require recursive value comparison, not Python object identity',proof_wrapper_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),source_wrapper=src.name))
    finally:f.close();c.close()
    print('Only owned waiting queues superseded; no training process stopped, old queues retained.')
if __name__=='__main__':main()
