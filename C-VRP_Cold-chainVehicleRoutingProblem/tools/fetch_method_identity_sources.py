"""Fetch public primary paper/code evidence only; no project data or credentials."""
import hashlib
import json
from pathlib import Path
import sys
import io
import subprocess
import urllib.request
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

def main():
    out=E/'results/static_delivery/method_identity_design_20261021/sources'
    out.mkdir(exist_ok=True);receipts=[]
    def fetch(url,name):
        path=out/name
        if path.exists():data=path.read_bytes()
        else:
            request=urllib.request.Request(url,headers={'User-Agent':'scientific-method-identity-audit/1.0'})
            with urllib.request.urlopen(request,timeout=45) as r:data=r.read()
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        receipts.append(dict(url=url,path=path.relative_to(E).as_posix(),sha256=hashlib.sha256(data).hexdigest(),bytes=len(data)))
        return data
    fetch('https://proceedings.iclr.cc/paper_files/paper/2026/file/d85816bf41e54d9b0847e02249f4fcc6-Paper-Conference.pdf','MaskCO_ICLR2026.pdf')
    fetch('https://www.gerad.ca/papers/G-2003-46.pdf','GERAD_G2003_46.pdf')
    head=subprocess.run(['git','ls-remote','https://github.com/Thinklab-SJTU/MaskCO.git','HEAD'],capture_output=True,text=True,check=True,timeout=45).stdout
    commit=head.split()[0];(out/'author_head_git.txt').write_text(head,encoding='utf-8')
    archive=fetch('https://codeload.github.com/Thinklab-SJTU/MaskCO/zip/'+commit,'author_commit.zip')
    z=zipfile.ZipFile(io.BytesIO(archive));prefix=z.namelist()[0]
    names=['training/train_cvrp.py','data/CVRPDataloader.py','models/CVRPModel.py','models/TSPModel.py','helpers/solution_transform.py',
        'decoding/cvrp.py','lib/cvrp.hpp','lib/cvrp_interface.hpp','cvrp_scripts/train/cvrp100.sh','cvrp_scripts/eval/cvrp100.sh']
    equality=[]
    for name in names:
        data=z.read(prefix+name)
        dest=out/'author'/name;dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():assert dest.read_bytes()==data
        else:dest.write_bytes(data)
        local=ROOT/'MASKCO_code'/name
        equality.append(dict(path=name,author_sha256=hashlib.sha256(data).hexdigest(),local_sha256=hashlib.sha256(local.read_bytes()).hexdigest(),bytes_equal=data==local.read_bytes()))
    licenses=[n for n in z.namelist() if n.split('/')[-1].lower().startswith(('license','copying'))]
    (out/'receipt.json').write_text(json.dumps(dict(author_commit=commit,author_license_paths=licenses,files=receipts,source_equality=equality),indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(author_commit=commit,files=len(receipts),matched_source_files=sum(r['bytes_equal'] for r in equality),license_paths=licenses)))

if __name__=='__main__':main()
