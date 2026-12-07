"""Stage, observe and retrieve only the dedicated cross-method comparison."""
import argparse
import json
import shlex
import tarfile
import time
from server_access import HERE,ROOT,REMOTE,PYTHON,transport

DEST=REMOTE+'/_unified_comparison_20261118'


def main(a):
    client,_=transport.connect(ROOT/'.vscode/sftp.json')
    try:
        def execute(cmd):return transport.remote_exec(client,cmd)
        sftp=client.open_sftp()
        if a.action in ('qualify','start'):
            for text in [a.name,*a.methods]:
                if not all(c.isalnum() or c in '_-' for c in text):raise ValueError('Invalid campaign label')
            try:sftp.stat(DEST)
            except FileNotFoundError:sftp.mkdir(DEST)
            try:sftp.stat(DEST+'/'+a.name)
            except FileNotFoundError:pass
            else:raise FileExistsError(a.name)
            for name in ['matrix.json','campaign.py','worker.py']:
                sftp.put(str(HERE/name),DEST+'/'+name)
            if a.action=='start':
                if len(list((HERE/'reservations').glob('*.json')))!=28:raise ValueError('Missing reservations')
                if not (HERE/'qualification_pass.json').exists():raise ValueError('Missing interface acceptance')
            cmd=shlex.join([PYTHON,'-B',DEST+'/campaign.py','qualify' if a.action=='qualify' else 'search',a.name,*a.methods])
            session='maskco_unified_comparison_20261118'
            print(execute('tmux new-session -d -s '+session+' '+shlex.quote(cmd+' > '+DEST+'/'+a.name+'_controller.log 2>&1')))
        elif a.action=='watch':
            last=None
            while True:
                with sftp.open(DEST+'/'+a.name+'/status.json') as f: state=json.loads(f.read())
                current=(state['complete'],len(state['failed']),state['ended'])
                if current!=last:
                    print('complete',current[0],'failed',state['failed'],'ended',current[2],flush=True)
                    last=current
                if state['ended']:break
                time.sleep(30)
        elif a.action=='status':
            try:print(sftp.open(DEST+'/'+a.name+'/status.json').read().decode())
            except FileNotFoundError:print(sftp.open(DEST+'/'+a.name+'_controller.log').read().decode())
        elif a.action=='recover':
            data=json.loads(sftp.open(DEST+'/'+a.name+'/status.json').read())
            if not data['ended']:raise RuntimeError('Campaign still running')
            root=HERE/a.name
            root.mkdir(exist_ok=True)
            remote_tar=DEST+'/'+a.name+'.tar.gz'
            execute('cd '+DEST+' && tar -czf '+remote_tar+' '+shlex.quote(a.name))
            sftp.get(remote_tar,str(root.with_suffix('.tar.gz')))
            with tarfile.open(root.with_suffix('.tar.gz')) as tar:
                for entry in tar:
                    dest=HERE/entry.name
                    if not dest.resolve().is_relative_to(root.resolve()):raise ValueError('Archive outside campaign')
                    if entry.isdir():dest.mkdir(parents=True,exist_ok=True)
                    elif entry.isfile():dest.write_bytes(tar.extractfile(entry).read())
            for k in data['failed']:
                print(k,(root/'logs'/(k+'.log')).read_text(encoding='utf8',errors='replace')[-1700:])
            print('recovered',data['complete'],len(data['failed']))
        sftp.close()
    finally:client.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['qualify','start','status','watch','recover'])
    p.add_argument('name')
    p.add_argument('methods',nargs='*')
    main(p.parse_args())
