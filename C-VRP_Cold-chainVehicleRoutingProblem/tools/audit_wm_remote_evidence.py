"""Download byte-exact evidence of the one owned WM job; never execute work."""
import datetime
import hashlib
import json
import static_profit_remote as b

O=b.EXT/'results/static_delivery/wm_mechanism_20261021'

def main():
    target=O/'remote_evidence_receipt.json'
    if target.exists():raise ValueError('write-once evidence already exists')
    local=O/'remote/wm01';started=json.loads((local/'started.json').read_text(encoding='utf-8'))
    receipt=json.loads((local/'download_verification.json').read_text(encoding='utf-8'))
    if receipt['exit_code'] is None:raise ValueError('job still running; no final receipt')
    client,_=b.ssh.connect(b.ROOT/'.vscode/sftp.json');items={}
    try:
        sftp=client.open_sftp()
        for source,name in [('run.log','run.raw.log'),('run.exit','run.raw.exit'),('process.exit.original','process.raw.exit.original'),
                            ('job.sh','job.remote.sh'),('output_manifest.json','output_manifest.raw.json'),
                            ('workspace/payload_manifest.json','payload_manifest.remote.json')]:
            with sftp.file(started['remote']+'/'+source,'rb') as f:data=f.read()
            path=local/name
            if path.exists():assert path.read_bytes()==data
            else:path.write_bytes(data)
            h=hashlib.sha256(data).hexdigest();assert hashlib.sha256(path.read_bytes()).hexdigest()==h
            items[source]=dict(local=path.relative_to(b.EXT).as_posix(),sha256=h,bytes=len(data))
        sftp.close()
        assert int((local/'run.raw.exit').read_text())==receipt['exit_code']
        assert json.loads((local/'output_manifest.raw.json').read_text())==json.loads((local/'output_manifest.json').read_text())
        assert json.loads((local/'payload_manifest.remote.json').read_text())==json.loads((local/'stage.json').read_text())['manifest']
        b.save(target,dict(action='READ_ONLY_COMPLETED_OWN_JOB',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            exit_code=receipt['exit_code'],original_exit_code=int((local/'process.raw.exit.original').read_text()),files=items))
        print(json.dumps(dict(raw_files=len(items),exit_code=receipt['exit_code'])))
    finally:client.close()

if __name__=='__main__':main()
