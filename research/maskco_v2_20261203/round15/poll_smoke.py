"""Read only this isolated smoke job and retrieve its current output."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from remote_readiness import connect, remote_python
from host_access import transport

transport.LOCAL = HERE

REMOTE = "/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched01"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    code = f'''import os,json,subprocess,psutil
from pathlib import Path
p=Path({REMOTE!r})
result=dict(exit_code=int((p/'smoke.exit').read_text()) if (p/'smoke.exit').is_file() else None,tmux_alive=subprocess.run(['tmux','has-session','-t','maskco_v2_v1_smoke01'],capture_output=True).returncode==0,workers=[q.info['pid'] for q in psutil.process_iter(['pid','cmdline']) if q.info['pid']!=os.getpid() and any('v1_v2_matched.py' in part and str(p) in part for part in (q.info['cmdline'] or []))])
print(json.dumps(result))'''
    with connect() as client:
        state = json.loads(remote_python(client, code))
        with client.open_sftp() as sftp:
            for relative in ("smoke.log", "smoke.exit", "runs/smoke01/plan.json", "runs/smoke01/jit_qualification.json",
                             "runs/smoke01/complete.json", "runs/smoke01/v1.json", "runs/smoke01/v2.json"):
                try:
                    destination = args.output / Path(relative).name
                    sftp.get(REMOTE + "/" + relative, str(destination))
                except FileNotFoundError:
                    pass
    (args.output / "poll.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(state))
    if state["exit_code"] is not None and (args.output / "smoke.log").exists():
        print((args.output / "smoke.log").read_text(encoding="utf-8")[-5000:])


if __name__ == "__main__":
    main()
