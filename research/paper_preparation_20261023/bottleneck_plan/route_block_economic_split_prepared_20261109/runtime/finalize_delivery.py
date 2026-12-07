"""Owned, deadline-bounded local verification and report process."""
import argparse,hashlib,zipfile
from pathlib import Path
from canonical_split_runtime import read,write
from canonical_split_report import report,exit_code

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--attempt',required=True);p.add_argument('--numerical-exit',type=int,required=True)
    a=p.parse_args(argv);attempt=Path(a.attempt);plan=read(attempt/'execution.json');info=read(attempt/'collection_receipt.json')
    archive=attempt/'evidence.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=info['archive_sha256']:raise ValueError('download archive differs')
    recovered=Path(plan['paths']['local_recovered'])
    if recovered.exists():raise FileExistsError('recovered directory already exists')
    with zipfile.ZipFile(archive) as z:z.extractall(recovered)
    manifest=read(recovered/'output_manifest.json')
    if any(hashlib.sha256((recovered/n).read_bytes()).hexdigest()!=h for n,h in manifest.items()):raise ValueError('downloaded member differs')
    write(attempt/'download_verification.json',dict(status='PASS',files=len(manifest),source_identity_passed=info['identity_passed']),new=True)
    result=report(plan,recovered,attempt/'report',identity_passed=info['identity_passed'],numerical_exit=a.numerical_exit)
    return exit_code(a.numerical_exit,result)

if __name__=='__main__':raise SystemExit(main())
