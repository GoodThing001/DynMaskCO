"""Register the round143 development parents before the paid repair experiment."""

from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent/'round143/returned01/formal01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    summary = read(ARCHIVE/'summary.json')
    plan = read(ARCHIVE/'plan.json')
    if summary['status'] != 'PASS' or summary['endpoints'] != 150 or plan['confirmation_days_used'] != 0:
        raise ValueError('Require the audited original development matrix')
    rows = []
    for block in plan['blocks']:
        path = ARCHIVE/'blocks'/f"{block['key']}.json"
        stored = read(path)
        for cutoff in (15, 35):
            event = next(row for row in reversed(stored['arms']['v2']['history']) if row['elapsed_s'] <= cutoff)
            rows.append(dict(case=block['case'], country=block['country'], seed=block['seed'], cutoff_s=cutoff,
                             key=f"{block['key']}_{cutoff}", donor=path.relative_to(HERE.parent).as_posix(),
                             routes=event['routes'], U=event['U'], observed_s=event['elapsed_s']))
    if len(rows) != 60:
        raise ValueError('Expected sixty development donors')
    with (HERE/'parents.json').open('x', encoding='utf-8') as stream:
        json.dump(rows, stream, indent=2, allow_nan=False)
