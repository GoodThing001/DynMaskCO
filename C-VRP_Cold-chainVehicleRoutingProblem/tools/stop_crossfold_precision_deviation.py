"""One-off containment of own dev17..19 jobs after pre-validation recipe audit."""
import json
import shlex
import static_profit_remote as base


def main():
    client,settings=base.ssh.connect(base.ROOT/'.vscode/sftp.json')
    code='''import psutil,subprocess,json,signal,time,pathlib
roots=%r;actions=[]
for label,remote in roots.items():
 r=pathlib.Path(remote)
 if (r/'run.exit').exists():continue
 pane=subprocess.run(['tmux','list-panes','-t','profit_20261021_'+label,'-F','#{pane_pid}'],capture_output=True,text=True)
 if pane.returncode:continue
 for line in pane.stdout.splitlines():
  descendants=psutil.Process(int(line)).children(recursive=True)
  parents=[p for p in descendants if p.name().startswith('python') and any(x==remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/crossfold.py' for x in p.cmdline()) and 'pipeline' in p.cmdline()]
  for parent in parents:
   parent.send_signal(signal.SIGSTOP)
   children=parent.children(recursive=True)
   killed=[]
   for child in children:
    try:
     cmd=child.cmdline()
     if any(x.startswith(remote+'/workspace/') and x.endswith('.py') for x in cmd):
      child.terminate();killed.append(child.pid)
    except psutil.NoSuchProcess:pass
   parent.send_signal(signal.SIGCONT)
   try:parent.send_signal(signal.SIGINT)
   except psutil.NoSuchProcess:pass
   actions.append(dict(label=label,parent=parent.pid,terminated_own_child_pids=killed,reason='training highest differs from selected default; excluded, no result-based selection'))
print(json.dumps(actions))'''
    roots={label:base.paths(settings,label)[0] for label in ('dev17','dev18','dev19')}
    try:
        r=json.loads(base.ssh.execute(client,base.PYTHON+' -B -c '+shlex.quote(code%roots)))
        base.save(base.EXT/'results/static_delivery/algorithm_crossfold_20261021/precision_containment.json',r)
        print(json.dumps(r))
    finally:client.close()


if __name__=='__main__':main()
