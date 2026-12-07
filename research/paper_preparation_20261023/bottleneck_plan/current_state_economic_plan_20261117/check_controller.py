"""Check conditional submission and the actual Windows archive recovery path."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import dispatch
import transport_helpers as h
import sys
sys.path.insert(0,str(h.ROOT/'src'))
from stage_report import decide


def main():
    for a_status,a_decision,expected in [('COMPLETE','RUN_DEVELOPMENT',['A','B']),
            ('COMPLETE','STOP_MECHANISM',['A']),('COMPLETE','STOP_INSUFFICIENT_LOCAL_OPPORTUNITY',['A']),
            ('NOT_COMPLETE','RUN_DEVELOPMENT',['A'])]:
        with tempfile.TemporaryDirectory(dir=h.ROOT) as tmp:
            root=Path(tmp);calls=[];closed=[]
            shutil.copyfile(h.ROOT/'authorization.json',root/'authorization.json')
            (root/'preflight.json').write_text('{"status":"PASS"}')
            def run(phase):
                calls.append(phase)
                return dict(status=a_status if phase=='A' else 'COMPLETE',decision=a_decision if phase=='A' else 'STOP_DEVELOPMENT')
            with patch.object(dispatch,'ROOT',root),patch.object(dispatch,'run_stage',run),patch.object(dispatch,'finish',lambda results,error:closed.append((results,error))):dispatch.main()
            assert calls==expected and closed[0][1] is None
    m=dict(mean_U=20.,improved=8,worst_U=0.,by_seed={'one':20.,'two':20.})
    assert decide('A',{'L-R':m,'L-G':m},4,3)[0]=='RUN_DEVELOPMENT'
    assert decide('A',{'L-R':m,'L-G':m},3,3)[0]=='STOP_INSUFFICIENT_LOCAL_OPPORTUNITY'
    assert decide('B',{'L-ALNS':dict(m,mean_U=30.),'L-R':m})[0]=='DEVELOPMENT_SUPPORTED'
    with tempfile.TemporaryDirectory(dir=h.ROOT) as tmp:
        root=Path(tmp);folder=root/'A';folder.mkdir()
        member='outputs/'+('/'.join(['qualification_long_path']*6))+'/result.json'
        payload={'source.py':b'pass\n',member:b'{"fixture":true}'}
        manifest={n:hashlib.sha256(v).hexdigest() for n,v in payload.items()}
        remote_archive=root/'remote.tar.gz'
        with tarfile.open(remote_archive,'w:gz') as archive:
            for n,v in dict(payload,archive_manifest=json.dumps(manifest).encode()).items():
                name='archive_manifest.json' if n=='archive_manifest' else n
                info=tarfile.TarInfo(name);info.size=len(v);archive.addfile(info,io.BytesIO(v))
        h.save(folder/'launch_intent.json',dict(inputs={'source.py':manifest['source.py']}))
        sf=SimpleNamespace(get=lambda source,dest:shutil.copyfile(remote_archive,dest),close=lambda:None)
        conn=SimpleNamespace(open_sftp=lambda:sf)
        packed=dict(archive_sha256=h.sha(remote_archive),worker_exit=0)
        tr=SimpleNamespace(HERE=folder,REMOTE=h.PurePosixPath('/fake/current_state'),execute=lambda *a,**k:json.dumps(packed))
        h.recover(tr,conn,dict(exit=0,tmux_alive=False))
        assert h.read(folder/'RECOVERY.json')['verified_members']==2
        longroot=Path('\\\\?\\'+str((folder/'recovered').resolve()))
        assert len(str(longroot/member))>260 and (longroot/member).read_bytes()==payload[member]
        shutil.rmtree(longroot)
    h.save(h.ROOT/'controller_acceptance.json',dict(status='PASS',conditional_submit=True,
        incomplete_cannot_advance=True,frozen_gates=True,actual_long_path_recovery=True,
        receipt_manifest_verification=True,numerical_submissions=0))
    print('CONTROLLER_AND_WINDOWS_RECOVERY_PASS')


if __name__=='__main__':main()
