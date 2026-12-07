"""Record each completed gate in the persistent hypothesis tree."""
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
TREE=Path('C:/Users/mmc/.agents/skills/arbor/scripts/tree.py')
def run(*args):subprocess.run([sys.executable,'-B','-X','utf8',str(TREE),'--run-dir',str(ROOT),*args],check=True)
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))

def main():
    phase=sys.argv[1]
    data=read(ROOT/'online'/phase/'summary.json')
    if data['status']!='COMPLETE':return
    if phase=='screen':
        for arm,node in [('RR_RESERVE','n1'),('REHEAT','n2')]:
            effect=data['comparisons'][arm];passed=all(data['checks'][arm].values())
            result=f"A: mean={effect['mean']['U']:.6f} U versus STANDARD; improved={effect['improved']}/11; gate={passed}"
            insight=('Complete online development screen supports this mechanism for independent new-seed validation.' if passed else
                'This registered intervention does not meet the paired mean, geometry coverage and seed stability requirements; no automatic retuning.')
            run('set-evidence','--node',node,'--dev-score',str(effect['mean']['U']),'--result',result,'--insight',insight,'--branch-ref',str(ROOT/'online'))
            run('propagate','--node',node,'--insight',insight,'--to-root')
            if not passed:run('prune','--node',node,'--reason',result)
    else:
        variant=read(ROOT/'online/selected.json')['variant'];node={'RR_RESERVE':'n1','REHEAT':'n2'}[variant]
        insight=f"{phase}: {data['decision']}; SELECTED-ALNS={data['comparisons']['ALNS']['mean']['U']:.6f} U; SELECTED-STANDARD={data['comparisons']['STANDARD']['mean']['U']:.6f} U."
        run('propagate','--node',node,'--insight',insight,'--to-root')
        if phase=='confirm' and data['decision']=='CONFIRMATION_SUPPORTED':
            run('merge','--node',node,'--test-score',str(data['comparisons']['STANDARD']['mean']['U']),'--branch-ref',str(ROOT/'online/confirm'))
        elif data['decision'].startswith('STOP_'):run('prune','--node',node,'--reason',insight)
    if data['decision'] in ('RUN_DEVELOPMENT','RUN_CONFIRMATION'):run('cycle')

if __name__=='__main__':main()
