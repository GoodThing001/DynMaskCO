"""Attach fixed-anchor evidence while leaving rejected mechanisms pruned."""
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parent;MASTER=ROOT.parent/'autonomous_5h_20261116'
def main():
    phase=sys.argv[1];d=json.loads((ROOT/'online'/phase/'summary.json').read_text(encoding='utf-8'))
    if d['status']!='COMPLETE':return
    e=d['comparisons']['ALNS']
    insight=f"Fixed INITIAL ANCHOR validation, not a promotion of n1/n2/n3: {phase} {d['decision']}; STANDARD-ALNS={e['mean']['U']:.6f} U, improved={e['improved']}/{len(e['by_geometry'])}."
    subprocess.run([sys.executable,'-B','-X','utf8','C:/Users/mmc/.agents/skills/arbor/scripts/tree.py','--run-dir',str(MASTER),'propagate','--node','n3','--insight',insight,'--to-root'],check=True)
if __name__=='__main__':main()
