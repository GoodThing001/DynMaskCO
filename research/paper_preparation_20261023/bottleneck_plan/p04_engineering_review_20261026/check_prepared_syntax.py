"""Parse the exact prepared payload on the target interpreter, without executing it."""
import base64
import json
from pathlib import Path
import shlex
import sys

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/tools').is_dir())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport
transport.LOCAL = OUT

if __name__ == '__main__':
    target = OUT / 'prepared_target_syntax.json'
    if target.exists():
        raise FileExistsError('Use the existing syntax result')
    files = [OUT / 'prepared_payload/job.sh'] + sorted((OUT / 'prepared_payload/source').glob('*.py'))
    payload = {p.relative_to(OUT / 'prepared_payload').as_posix(): base64.b64encode(p.read_bytes()).decode('ascii') for p in files}
    code = '''import ast,base64,json,subprocess,platform
files=json.loads(%r)
reports={}
for name,value in files.items():
 data=base64.b64decode(value)
 if name.endswith('.py'):
  ast.parse(data.decode('utf-8'),filename=name)
  reports[name]={'python_parse':'PASS'}
 else:
  result=subprocess.run(['bash','-n'],input=data,capture_output=True,timeout=10)
  reports[name]={'CR_bytes':data.count(b'\\r'),'BOM':data.startswith(b'\\xef\\xbb\\xbf'),
    'final_LF':data.endswith(b'\\n'),'bash_n_exit':result.returncode,
    'stderr':result.stderr.decode('utf-8','replace')}
print(json.dumps({'python':platform.python_version(),'files':reports,'source_executed':False,
 'remote_writes':0,'solver_calls':0,'route_evaluations':0,'tmux_launches':0}))
''' % json.dumps(payload)
    command = ('env PYTHONDONTWRITEBYTECODE=1 taskset -c 1 timeout --kill-after=2s 30s '
               '/home/hzeng/envs/MASKCO_env/bin/python -B -c ' + shlex.quote(code))
    client = None
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        result = json.loads(transport.remote_exec(client, command))
        with target.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        if client is not None:
            client.close()
