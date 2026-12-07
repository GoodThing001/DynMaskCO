"""Download three pinned author archives without running any third-party code."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import sys
import urllib.request
import zipfile

SCRIPTS=next(p/'scripts' for p in Path(__file__).resolve().parents if (p/'scripts/project_paths.py').is_file())
sys.path.insert(0,str(SCRIPTS))
from project_paths import WORKSPACE_ROOT as ROOT

CC=ROOT/'CC_Compare'
OUT=CC/'results/source_acquisition_20261021'
METHODS=[
 dict(method='AttentionModel',repo='wouterkool/attention-learn-to-route',
      commit='c9abf41ac2f878a55b20dc7e829bc942bb999631',
      readme_git_blob='52d1991f83c18d281252d925fc434806de8a29d1',venue='ICLR 2019'),
 dict(method='POMO',repo='yd-kwon/POMO',commit='d7c3d6ea580499a53e874fe9e065f69e799a8551',
      readme_git_blob='8a2a08a4ac1d245b274463bf41612c1115d0da50',venue='NeurIPS 2020'),
 dict(method='CaDA',repo='CIAM-Group/CaDA',commit='b9868e1e09b3a1a3754960d830e801e51c7cb38d',
      readme_git_blob='eeeba198378afa247b87795c640e956df2936250',venue='see author paper; venue not inferred from repository name'),
]

def sha(data):return hashlib.sha256(data).hexdigest()
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def no_links(path):
    for p in (path,*path.parents):
        if p.exists():
            s=p.lstat()
            if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
                raise ValueError('Reparse/link path refused: '+str(p))
        if p==ROOT:break
    if not path.resolve().is_relative_to(ROOT.resolve()):raise ValueError('outside workspace')

def destination(method,rel):
    if rel.suffix.lower() in {'.pt','.pth','.ckpt','.npz','.safetensors'}:
        return CC/'checkpoints/upstream_extra_20261021'/method/rel,'bundled_pretrained_not_profit_trained'
    if rel.suffix.lower() in {'.pkl','.pickle','.npy','.h5','.hdf5','.zip','.gz','.tar'}:
        return CC/'data/upstream_extra_20261021'/method/rel,'native_task_asset_not_frozen_benchmark'
    return CC/'models'/method/rel,'source_or_documentation'

def acquire(spec):
    method=spec['method'];arc=OUT/(method+'.zip');model=CC/'models'/method
    no_links(arc);no_links(model)
    if model.exists():raise FileExistsError('Refusing existing model directory: '+str(model))
    url='https://codeload.github.com/'+spec['repo']+'/zip/'+spec['commit']
    if not arc.exists():
        req=urllib.request.Request(url,headers={'User-Agent':'fixed-baseline-source-acquisition'})
        with urllib.request.urlopen(req,timeout=120) as response:
            with arc.open('xb') as f:
                while chunk:=response.read(1024*1024):f.write(chunk)
    rows=[];seen=set()
    with zipfile.ZipFile(arc) as z:
        assert z.testzip() is None
        prefixes={PurePosixPath(i.filename).parts[0] for i in z.infolist()}
        if len(prefixes)!=1:raise ValueError('ambiguous archive root')
        readme=None
        for info in z.infolist():
            if info.is_dir():continue
            raw=PurePosixPath(info.filename)
            if raw.is_absolute() or '..' in raw.parts or len(raw.parts)<2:raise ValueError('unsafe archive path')
            if stat.S_ISLNK((info.external_attr>>16)&0xffff):raise ValueError('archive symlink refused')
            rel=Path(*raw.parts[1:])
            if any(':' in p or p in {'.git','..'} for p in rel.parts):raise ValueError('unsafe archive member')
            key=rel.as_posix().casefold()
            if key in seen:raise ValueError('Windows case collision')
            seen.add(key)
            data=z.read(info)
            if rel.as_posix()=='README.md':readme=data
            dest,kind=destination(method,rel);no_links(dest)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:f.write(data)
            assert sha(dest.read_bytes())==sha(data)
            rows.append(dict(original_path=rel.as_posix(),destination=dest.relative_to(ROOT).as_posix(),
                             sha256=sha(data),bytes=len(data),kind=kind,
                             git_lfs_pointer=data.startswith(b'version https://git-lfs.github.com/spec/v1')))
        assert readme is not None
        git_blob=hashlib.sha1(b'blob '+str(len(readme)).encode()+b'\0'+readme).hexdigest()
        assert git_blob==spec['readme_git_blob'],'README differs from independently fetched GitHub blob'
    prov=dict(**spec,download_url=url,archive=arc.relative_to(ROOT).as_posix(),
              archive_sha256=sha(arc.read_bytes()),archive_bytes=arc.stat().st_size,
              readme_git_blob_verified=git_blob,files=rows,
              downloaded_at_date='2026-10-21',code_executed=False,
              licence_files=[r['original_path'] for r in rows if Path(r['original_path']).name.upper().startswith(('LICENSE','LICENCE','COPYING'))],
              external_assets='README-linked external datasets/checkpoints not downloaded; bundled assets relocated with original paths recorded',
              quality_profit_ready=False)
    save(model/'SNAPSHOT_PROVENANCE.json',prov)
    save(OUT/(method+'_manifest.json'),prov)
    return dict(method=method,commit=spec['commit'],files=len(rows),
                source_files=sum(r['kind']=='source_or_documentation' for r in rows),
                checkpoint_files=sum(r['kind']=='bundled_pretrained_not_profit_trained' for r in rows),
                native_data_files=sum(r['kind']=='native_task_asset_not_frozen_benchmark' for r in rows),
                bytes=sum(r['bytes'] for r in rows),archive_sha256=prov['archive_sha256'],
                licences=prov['licence_files'],readme_verified=True)

def verify():
    rows=[]
    for spec in METHODS:
        prov=CC/'models'/spec['method']/'SNAPSHOT_PROVENANCE.json'
        p=json.loads(prov.read_text(encoding='utf-8'))
        assert p['commit']==spec['commit']
        assert sha((ROOT/p['archive']).read_bytes())==p['archive_sha256']
        for r in p['files']:
            file=ROOT/r['destination'];no_links(file)
            assert sha(file.read_bytes())==r['sha256'],str(file)
        rows.append(dict(method=spec['method'],files=len(p['files']),commit=p['commit']))
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify',action='store_true');a=p.parse_args()
    if a.verify:result=verify()
    else:
        OUT.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(max_workers=3) as pool:result=list(pool.map(acquire,METHODS))
        save(OUT/'acquisition_summary.json',dict(methods=result,status='DOWNLOADED_AND_BYTE_VERIFIED',
             new_methods=3,code_executed=False,environments_modified=False))
    print(json.dumps(result,ensure_ascii=True))

if __name__=='__main__':main()
