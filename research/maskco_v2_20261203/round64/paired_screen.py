"""Compare the two equivalent economic frontiers under matched tail time."""

import argparse
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/folder) for folder in ('round59','round63')]
import paired_frontier
from feasible_frontier import proposals


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actual',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    old = paired_frontier.fast_proposals
    arms = {'old4':(old,4.),'fast4':(proposals,4.),'fast2':(proposals,2.)}
    with patch.object(paired_frontier.online_tail,'proposals',old), \
         patch.object(paired_frontier,'fast_proposals',proposals), \
         patch.object(paired_frontier,'ARMS',arms):
        paired_frontier.run(args.actual,args.output,args.cpu)
