"""Run the isolated training-case startup study and retrieve timing summaries."""
import ast
from pathlib import Path
import shlex
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"unified_external_20261120"))
from unified_transport import CAMPAIGN, PYTHON, connect, transport

def main(action,stage="startup02"):
    scripts={"startup02":"startup_measure.py","service01":"service_trial.py"}
    script=scripts[stage]
    target=CAMPAIGN+"/"+stage
    with connect() as c,c.open_sftp() as s:
        if action=="submit":
            p=HERE/script
            ast.parse(p.read_text(encoding="utf8"))
            s.mkdir(target)
            s.put(str(p),target+"/"+script)
            command=f"cd {target} && {PYTHON} -B {script} > controller.log 2>&1; echo $? > exit_code"
            transport.remote_exec(c,f"tmux new-session -d -s maskco_{stage}_20261120 {shlex.quote(command)}")
            print("Submitted",stage,flush=True)
            return
        if action!="recover": raise ValueError(action)
        while True:
            try:
                with s.open(target+"/exit_code") as remote:
                    code=int(remote.read())
                break
            except FileNotFoundError:
                time.sleep(20)
        out=HERE/"results"/stage
        out.mkdir(parents=True,exist_ok=True)
        names=["controller.log","resource.json","exit_code"]
        if stage=="startup02":
            names.append("summary.json")
        else:
            from service_trial import CASES,ARMS
            names.extend(f"{c}_{seed}_{a}.json" for c in CASES for seed in (65211,65212) for a in ARMS)
        for name in names:
            try:s.get(target+"/"+name,str(out/name))
            except FileNotFoundError:
                if code==0:raise
        print("Exit",code,flush=True)
        if code:raise RuntimeError("See controller.log")


if __name__=="__main__":main(*sys.argv[1:])
