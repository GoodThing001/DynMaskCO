"""Retrieve the fixed source archive into the admitted isolated directory."""
import json
import shlex
from inspect_build import HERE, ROOT, REMOTE, PYTHON, transport, save

CODE = r'''
import io,json,os,tarfile,time,urllib.request
from pathlib import Path
out=Path(REMOTE)
os.sched_setaffinity(0,{1})
started=time.perf_counter()
url='https://codeload.github.com/ERGO-Code/HiGHS/tar.gz/222cce7'
with urllib.request.urlopen(url,timeout=45) as response:raw=response.read()
(out/'HiGHS-222cce7.tar.gz').write_bytes(raw)
with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
 names=archive.getnames()
 prefix=names[0].split('/')[0]
 archive.extractall(out/'source_archive',filter='data')
source=out/'source_archive'/prefix
paths=['CMakeLists.txt','src/CMakeLists.txt','src/highspy/highs_bindings.cpp','meson.build','src/HConfig.h.in']
record=dict(url=url,archive_bytes=len(raw),source=str(source),elapsed_s=time.perf_counter()-started,files={})
for rel in paths:
 p=source/rel
 if p.is_file():record['files'][rel]=p.read_text()
record['highspy_files']=[str(p.relative_to(source)) for p in (source/'src/highspy').iterdir()]
(out/'source_inspection.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record))
'''.replace('REMOTE', repr(REMOTE))

def main():
    if (HERE/'source_inspection.json').exists():
        raise FileExistsError('Source preparation already recorded')
    command='exec taskset -c 1 timeout --kill-after=2s 100s '+PYTHON+' -B -c '+shlex.quote(CODE)
    (HERE/'source_command.txt').write_text(command+'\n',encoding='utf-8')
    client=None
    try:
        client,_=transport.connect(ROOT/'.vscode/sftp.json')
        result=json.loads(transport.remote_exec(client,command))
        save('source_inspection.json',result)
        print(json.dumps({k:v for k,v in result.items() if k!='files'}))
    except BaseException as exc:
        save('source_failure.json',dict(error=type(exc).__name__,message=str(exc),retries=0))
        raise
    finally:
        if client:client.close()

if __name__=='__main__':main()
