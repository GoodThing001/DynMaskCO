"""Close the single timing diagnostic without selecting a research method."""
from collections import Counter
import json
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def close(folder, phase):
    out=folder/'recovered/outputs'
    complete=out/'completion.json'
    result=read(complete if complete.exists() else out/'failure.json')
    records=[json.loads(row) for row in (out/'receipts.jsonl').read_text(encoding='utf-8').splitlines() if row]
    totals=Counter()
    for record in records: totals.update(record['cost'])
    keys=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
    fees={k:totals[k] for k in keys}
    quota={k:result['quota'][k] for k in keys}
    ledger=result['ledger']
    full=(complete.exists() and result['accounting']['status']=='PASS'
          and ledger['prefixes']==1 and ledger['branches']==3 and ledger['blocks']==1
          and ledger['complete']==4 and ledger['audited']==4 and fees==quota)
    summary=dict(status='COMPLETE' if full else 'NOT_COMPLETE',decision='STOP_TIMING_DIAGNOSTIC',
        ledger=ledger,runtime=result['runtime'],request_totals=fees,
        receipt_reconciliation='PASS' if fees==quota else 'MISMATCH',receipt_count=len(records),
        accounting=result.get('accounting'),recovery=read(folder/'RECOVERY.json'),
        scientific_selection='NOT_PERFORMED',full_A='NOT_RUN',B='NOT_RUN',C='NOT_RUN')
    (folder/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return summary
