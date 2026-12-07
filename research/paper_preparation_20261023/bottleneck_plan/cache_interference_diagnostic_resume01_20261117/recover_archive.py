"""Recover and verify the existing archive using Windows extended paths."""
import datetime as dt
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def extended(path):
    return Path('\\\\?\\' + str(path.resolve()))


def extract(archive, destination):
    with tarfile.open(archive, 'r:gz') as stream:
        members = stream.getmembers()
        stream.extractall(extended(destination), filter='data')
    return len(members)


def check():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        root = Path(tmp)
        archive = root / 'fixture.tar.gz'
        member = '/'.join(['qualification_fixtures'] * 7) + '/controller.json'
        payload = b'{"fixture":true}'
        with tarfile.open(archive, 'w:gz') as stream:
            info = tarfile.TarInfo(member)
            info.size = len(payload)
            stream.addfile(info, io.BytesIO(payload))
        destination = root / 'out'
        assert len(str(destination / member)) > 260
        assert extract(archive, destination) == 1
        assert (extended(destination) / member).read_bytes() == payload
        shutil.rmtree(extended(destination))
    (ROOT / 'recovery_acceptance.json').write_text(json.dumps(dict(
        status='PASS',long_path_extract=True,byte_comparison=True,real_data=False)),encoding='utf-8')
    print('LONG_PATH_RECOVERY_ACCEPTANCE_PASS')


def main():
    began = time.perf_counter()
    assert json.loads((ROOT/'recovery_acceptance.json').read_text())['status']=='PASS'
    spec=importlib.util.spec_from_file_location('diagnostic_dispatch', ROOT/'dispatch.py')
    dispatch=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dispatch)
    assert dispatch.remaining()>0
    tr=dispatch.transport()
    conn=dispatch.connect(tr)
    try:
        state=tr.observe(conn)
        assert state['exit']==0 and not state['tmux_alive']
        code=f"from pathlib import Path;import hashlib,json;r=Path({str(dispatch.REMOTE)!r});print(json.dumps(dict(archive_sha256=hashlib.sha256((r/'originals.tar.gz').read_bytes()).hexdigest(),worker_exit=int((r/'run.exit').read_text()))))"
        packed=json.loads(tr.execute(conn,code))
    finally:
        conn.close()
    folder=ROOT/'run'
    archive=folder/'originals.tar.gz'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==packed['archive_sha256']
    count=extract(archive,folder/'recovered')
    recovered=extended(folder/'recovered')
    manifest=json.loads((recovered/'archive_manifest.json').read_text())
    assert count==len(manifest)+1
    for name,expected in manifest.items():
        assert hashlib.sha256((recovered/name).read_bytes()).hexdigest()==expected,name
    intent=json.loads((folder/'launch_intent.json').read_text())
    assert all(manifest[name]==value for name,value in intent['inputs'].items())
    dispatch.save(folder/'RECOVERY.json',dict(status='PASS',**packed,members=count,
        verified_members=len(manifest),worker_exited=True,originals_unchanged=True,
        elapsed_s=time.perf_counter()-began,utc=dispatch.utc().isoformat(),
        recovery_method='existing_archive_extended_windows_paths'))
    preserved=ROOT/'recovery_attempt01'
    preserved.mkdir()
    for name in ('campaign_close.json','RESULTS.md'):
        shutil.copy2(ROOT/name,preserved/name)
    from report import close
    result=close()
    finalized=dict(status=result['status'],decision=result['decision'],phase='report',
        closed_utc=dispatch.utc().isoformat(),
        wall_used_s=(dispatch.utc()-dt.datetime.fromisoformat(dispatch.read(ROOT/'authorization.json')['started_utc'])).total_seconds(),
        numerical_launch_attempted=True,numerical_submissions=1,method_final=False,
        prior_recovery_record='recovery_attempt01/campaign_close.json')
    (ROOT/'campaign_close.json').write_text(json.dumps(finalized,indent=2),encoding='utf-8')
    dispatch.event('existing_archive_recovery_complete',**finalized)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    check() if '--check' in sys.argv else main()
