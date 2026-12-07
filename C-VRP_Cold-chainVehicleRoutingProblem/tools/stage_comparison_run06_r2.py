"""Stage the explicitly approved single-attempt recovery within original deadlines."""
import datetime as dt
import json
import shlex
from comparison_run06_remote import LOCAL,REMOTE,WORK,RESOURCE_CODE,query,write
import static_rrp_remote as ssh


def main():
    local=LOCAL/'recovery_r2';remote=REMOTE+'/recovery_r2'
    local.mkdir(exist_ok=False)
    original=json.loads((LOCAL/'incident01/recovery_r2_plan.json').read_text())
    branches={}
    for method in ['CaDA','RouteFinder']:
        branch=original[method]
        command=[s.replace('{idle_cpu}','{cpu}').replace('{remaining_to_original_deadline}','{seconds}') for s in branch['command']]
        command+=['--absolute-deadline',branch['deadline']]
        branches[method]=dict(deadline=branch['deadline'],maximum_seconds=7200 if method=='CaDA' else 28800,command=command)
    plan=dict(branches=branches,workspace=WORK,probe_python=ssh.PYTHON,resource_code=RESOURCE_CODE,
        explicitly_authorized=True,maximum_physical_cores=2,additional_candidates=0,rerun_pilots=False,
        deadline_extension=False,formal_test_enabled=False)
    write(local/'queue_plan.json',plan)
    c,_=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
    try:
        query(c,'import pathlib,json;p=pathlib.Path('+repr(remote)+');p.mkdir();print(json.dumps(dict(created=str(p))))')
        f=c.open_sftp()
        try:
            for name in ['comparison_run06_runtime_r2.py','continue_routefinder_run06_r2.py','resume_cada_run06_r2.py','queue_comparison_run06_r2.py']:
                source=ssh.EXT/'tools'/name
                f.put(str(source),WORK+'/'+ssh.EXT.name+'/tools/'+name)
                (local/name).write_bytes(source.read_bytes())
            f.put(str(local/'queue_plan.json'),remote+'/queue_plan.json')
        finally:f.close()
        command=[ssh.PYTHON,'-B',WORK+'/'+ssh.EXT.name+'/tools/queue_comparison_run06_r2.py','--plan',remote+'/queue_plan.json']
        session='compare_run06_r2_admission'
        ssh.execute(c,'tmux new-session -d -s '+session+' '+shlex.join(command))
        write(local/'queue_started.json',dict(tmux=session,command=command,utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            real_training_starts_at_most_once_per_method=True))
        print(json.dumps(dict(remote=remote,tmux=session,original_deadlines={m:b['deadline'] for m,b in branches.items()})))
    finally:c.close()


if __name__=='__main__':main()
