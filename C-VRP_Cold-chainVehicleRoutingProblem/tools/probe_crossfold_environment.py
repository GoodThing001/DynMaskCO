"""Read-only driver/runtime identity, without importing or allocating a JAX GPU."""
import json
import shlex
import static_profit_remote as base


def main():
    client,_=base.ssh.connect(base.ROOT/'.vscode/sftp.json')
    code='''import subprocess,json,platform,importlib.metadata as md,time
r=dict(timestamp_unix=time.time(),python=platform.python_version(),cpu=subprocess.run(['lscpu'],capture_output=True,text=True).stdout,
gpu=subprocess.run(['nvidia-smi'],capture_output=True,text=True).stdout)
r['packages']={d.metadata['Name']:d.version for d in md.distributions() if any(s in d.metadata.get('Name','').lower() for s in ('jax','flax','optax','nvidia','cuda','cudnn','numpy','scipy','psutil'))}
print(json.dumps(r))'''
    try:
        r=json.loads(base.ssh.execute(client,base.PYTHON+' -B -c '+shlex.quote(code)))
        path=base.EXT/'results/static_delivery/algorithm_crossfold_20261021/environment_5090.json'
        with path.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2)
        print(json.dumps(dict(saved=str(path),packages=r['packages'])))
    finally:client.close()


if __name__=='__main__':main()
