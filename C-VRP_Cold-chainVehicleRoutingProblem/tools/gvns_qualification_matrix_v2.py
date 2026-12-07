"""Run the24 explicitly authorized corrected-v2 CPU cells once, in eight balanced blocks."""
import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

def dump(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--cores',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());cores=list(map(int,a.cores.split(',')));assert len(cores)==len(set(cores))==3
    a.out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();codes={}
    ext=a.plan.parents[2];entry=ext/'scripts/static_profit/run_gvns_qualification_v2.py'
    dump(a.out/'matrix_identity.json',dict(plan=plan,cores=cores,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        CUDA_VISIBLE_DEVICES=os.environ.get('CUDA_VISIBLE_DEVICES'),JAX_PLATFORMS=os.environ.get('JAX_PLATFORMS')))
    for block in plan['blocks']:
        children=[]
        for index in block:
            spec=plan['runs'][index];output=a.out/f'cell_{index:02d}.json';log=(a.out/f'cell_{index:02d}.log').open('wb')
            command=['taskset','-c',str(cores[spec['lane']]),sys.executable,'-B',str(entry),'--plan',str(a.plan),'--cell',str(index),'--out',str(output)]
            children.append((index,subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT),log,time.perf_counter()))
        failed=False
        for index,child,log,launched in children:
            try:code=child.wait(timeout=max(.1,90-(time.perf_counter()-launched)))
            except subprocess.TimeoutExpired:child.kill();child.wait();code=124
            log.close();codes[str(index)]=code;failed|=code!=0
            row=dict(variant=plan['runs'][index]['method'],index=index,expected=24,exit_code=code,**plan['runs'][index])
            path=a.out/f'cell_{index:02d}.json'
            if path.exists():
                result=json.loads(path.read_text());row.update(status=result['status'],net_benefit_U=result['final']['net_benefit_U'] if result['final'] else None)
            print(json.dumps(row),flush=True)
        dump(a.out/'cell_exit_codes.json',codes)
        if failed:
            dump(a.out/'failure.json',dict(status='STOP_NO_RETRY',reason='failed/timeout cell',codes=codes,remaining=24-len(codes)));raise SystemExit(1)
    dump(a.out/'completion.json',dict(status='COMPLETE_24_TRAIN_QUALIFICATION',cells=24,exit_codes=codes,matrix_elapsed_s=time.perf_counter()-start,
        validation_new=0,training_new=0,gpu_used=False))

if __name__=='__main__':main()
