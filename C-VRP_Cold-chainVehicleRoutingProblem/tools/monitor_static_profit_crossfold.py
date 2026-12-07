"""Monitor existing jobs only; SHA-pull terminal runs and finalize a complete panel."""
import json
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime,timezone
import static_profit_remote as base


def main():
    directory=base.EXT/'results/static_delivery/algorithm_crossfold_20261021'
    plan=json.loads((directory/'corrective_runtime_v2.json').read_text(encoding='utf-8'))
    began=time.monotonic()
    for _ in range(360):
        client,settings=base.ssh.connect(base.ROOT/'.vscode/sftp.json')
        states={}
        try:
            sftp=client.open_sftp()
            for job in plan['jobs']:
                label=job['label'];remote,local=base.paths(settings,label)
                if not (local/'started.json').exists():states[label]='WAITING_RESOURCE_ADMISSION';continue
                try:
                    with sftp.file(remote+'/run.exit') as f:code=int(f.read())
                except FileNotFoundError:code=None
                states[label]='RUNNING' if code is None else code
                if code is not None and not (local/'download_verification.json').exists():
                    base.status(client,remote,local,pull=True)
            sftp.close()
        finally:client.close()
        failures={label:code for label,code in states.items() if isinstance(code,int) and code!=0}
        status=dict(utc=datetime.now(timezone.utc).isoformat(),states=states,failures=failures,
            elapsed_s=time.monotonic()-began,policy='No new training, no retries, no result-based selection')
        (directory/'monitor_state.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
        if failures:
            print(json.dumps(dict(status='FAILED_JOBS_PRESERVED_NO_AUTOMATIC_RETRY',failures=failures)),flush=True);return
        if all(code==0 for code in states.values()):
            subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('finalize_static_profit_crossfold.py'))],check=True)
            print(json.dumps(dict(status='FINALIZED_ALL_CORRECTLY_REGISTERED_JOBS')),flush=True);return
        time.sleep(30)
    print(json.dumps(dict(status='MONITOR_BOUND_EXPIRED_KEEP_RUNNING_JOBS_NO_RESTART')),flush=True)


if __name__=='__main__':main()
