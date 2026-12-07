from collections import defaultdict
import base_report

def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    for c in cells:
        blocks[c['geometry'],c['case'],c['block_seed']][c['arm']]=base_report.endpoint(terminals[c['id']])
    metrics={a:base_report.stats(base_report.comparisons(blocks,a,'CONTINUE')) for a in ('PAIR','REORDER','SWAP')}
    selected=max(metrics,key=lambda a:(metrics[a]['mean']['U'],metrics[a]['improved'],a))
    return dict(decision='SCREEN_COMPLETE',comparisons=metrics,selected=selected)
base_report.probe_decision=decision
close=base_report.close
