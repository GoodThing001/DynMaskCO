"""Record the gain-scaled hypothesis without changing the original clock."""
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parent
MASTER=ROOT.parent/'autonomous_5h_20261116'
TREE=Path('C:/Users/mmc/.agents/skills/arbor/scripts/tree.py')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def run(*args):subprocess.run([sys.executable,'-B','-X','utf8',str(TREE),'--run-dir',str(MASTER),*args],check=True)
def main():
    phase=sys.argv[1];d=read(ROOT/'online'/phase/'summary.json')
    if d['status']!='COMPLETE':return
    if phase=='screen':
        score=d['comparisons']['GAIN_REHEAT']['mean']['U'];old=d['comparisons']['GAIN_MINUS_REHEAT']['mean']['U']
        result=f"New-seed screen: GAIN-STANDARD={score:.6f} U; GAIN-REHEAT={old:.6f} U; {d['decision']}"
        run('set-evidence','--node','n3','--dev-score',str(score),'--result',result,'--insight','Gain-calibrated heat must pass both endpoint stability and same-batch original-reheat comparisons.','--branch-ref',str(ROOT/'online'))
    else:result=f"{phase}: {d['decision']}; versus ALNS={d['comparisons']['ALNS']['mean']['U']:.6f} U; versus STANDARD={d['comparisons']['STANDARD']['mean']['U']:.6f} U."
    run('propagate','--node','n3','--insight',result,'--to-root')
    if d['decision'].startswith('STOP_'):run('prune','--node','n3','--reason',result)
    elif phase=='confirm':run('merge','--node','n3','--test-score',str(d['comparisons']['STANDARD']['mean']['U']),'--branch-ref',str(ROOT/'online/confirm'))
if __name__=='__main__':main()
