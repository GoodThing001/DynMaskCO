"""Recover the completed isolated build evidence and actual binding artifact."""
import hashlib
import json
from pathlib import Path
import shlex
import time
from inspect_build import HERE, ROOT, REMOTE, PYTHON, transport, save


def main():
    client=None
    started=time.perf_counter()
    try:
        client,_=transport.connect(ROOT/'.vscode/sftp.json')
        code=r'''
import hashlib,json,subprocess
from pathlib import Path
r=Path(REMOTE)
if not (r/'launcher.exit').exists():
 print(json.dumps(dict(complete=False,status=json.loads((r/'build_result.json').read_text()))))
else:
 files=[*r.glob('*.json'),*r.glob('*.stdout'),*r.glob('*.stderr'),*r.glob('*.log'),*r.glob('*.exit'),r/'HiGHS-222cce7.tar.gz',r/'native_build/HConfig.h',r/'native_build/CMakeCache.txt',r/'native_build/build.ninja',*r.glob('isolated_binding/*.so')]
 records=[]
 for p in files:
  if p.is_file():records.append(dict(path=p.relative_to(r).as_posix(),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),download=True))
 static=r/'native_build/lib/libhighs.a'
 if static.is_file():
  records.append(dict(path=static.relative_to(r).as_posix(),bytes=static.stat().st_size,sha256=hashlib.sha256(static.read_bytes()).hexdigest(),download=False))
 links={}
 for p in r.glob('isolated_binding/*.so'):
  v=subprocess.run(['readelf','-d',str(p)],capture_output=True,text=True,timeout=10)
  links[p.name]=dict(exit_code=v.returncode,stdout=v.stdout,stderr=v.stderr)
 d=dict(complete=True,files=records,linkage=links,launcher_exit=int((r/'launcher.exit').read_text()),tmux_present=subprocess.run(['tmux','has-session','-t','maskco_incumbent_consistency_phaseA_a01'],capture_output=True).returncode==0)
 (r/'recovery_manifest.json').write_text(json.dumps(d,indent=2))
 print(json.dumps(d))
'''.replace('REMOTE',repr(REMOTE))
        result=json.loads(transport.remote_exec(client,'taskset -c 1 '+PYTHON+' -B -c '+shlex.quote(code)))
        if not result['complete']:
            d=result['status']
            print(json.dumps({k:d.get(k) for k in ('status','phase','elapsed_s','peak_tree_RSS_bytes','error','message')}))
            return
        if (HERE/'recovery.json').exists():raise FileExistsError('Final evidence already recovered')
        dest=HERE/'download'
        dest.mkdir(exist_ok=False)
        sf=transport.open_sftp(client)
        try:
            for record in result['files']:
                if record['download']:
                    local=dest/record['path']
                    local.parent.mkdir(parents=True,exist_ok=True)
                    sf.get(REMOTE+'/'+record['path'],str(local))
                    if hashlib.sha256(local.read_bytes()).hexdigest()!=record['sha256']:
                        raise ValueError('Recovered evidence differs: '+record['path'])
        finally:sf.close()
        result['recovery_s']=time.perf_counter()-started
        result['download_identity_verified']=True
        result['remote']=REMOTE
        save('recovery.json',result)
        state=json.loads((dest/'build_result.json').read_text())
        print(json.dumps(dict(status=state['status'],phase=state['phase'],elapsed_s=state['elapsed_s'],
            error=state.get('error'),message=state.get('message'),recovered_files=sum(x['download'] for x in result['files']),
            recovery_s=result['recovery_s'],launcher_exit=result['launcher_exit'],tmux_present=result['tmux_present'])))
    finally:
        if client:client.close()


if __name__=='__main__':main()
