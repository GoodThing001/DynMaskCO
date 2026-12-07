"""Read-only receipt for own completed job logs/exit/scripts; no launch or search."""
import hashlib
import json
import static_profit_remote as b

def main():
    out=b.EXT/'results/static_delivery/alns_mechanism_20261021'
    target=out/'remote_evidence_receipt.json'
    if target.exists():raise ValueError('receipt already exists; preserve it')
    client,_=b.ssh.connect(b.ROOT/'.vscode/sftp.json');records={}
    try:
        sftp=client.open_sftp()
        for group in ('cpu','r','r2','rc2','probes2'):
            local=out/'remote'/group;started=json.loads((local/'started.json').read_text(encoding='utf-8'));remote=started['remote']
            receipt=json.loads((local/'download_verification.json').read_text(encoding='utf-8'));items={}
            for source,name in [('run.log','run.raw.log'),('run.exit','run.raw.exit'),('job.sh','job.remote.sh'),('output_manifest.json','output_manifest.raw.json'),('workspace/payload_manifest.json','payload_manifest.remote.json')]:
                with sftp.file(remote+'/'+source,'rb') as f:data=f.read()
                path=local/name
                if path.exists():assert path.read_bytes()==data
                else:path.write_bytes(data)
                assert hashlib.sha256(path.read_bytes()).hexdigest()==hashlib.sha256(data).hexdigest()
                items[source]=dict(local=path.relative_to(b.EXT).as_posix(),sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            assert int((local/'run.raw.exit').read_text())==receipt['exit_code']
            assert json.loads((local/'output_manifest.raw.json').read_text())==json.loads((local/'output_manifest.json').read_text())
            manifest=json.loads((local/'payload_manifest.remote.json').read_text())
            assert manifest==json.loads((local/'stage.json').read_text())['manifest']
            records[group]=dict(exit_code=receipt['exit_code'],files=items)
        sftp.close();b.save(target,dict(action='READ_ONLY_COMPLETED_OWN_JOBS',jobs=records))
        print(json.dumps(dict(verified_jobs=len(records),raw_files=sum(len(r['files']) for r in records.values()))))
    finally:client.close()

if __name__=='__main__':main()
