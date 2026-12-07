"""Prepare the development-stage interfaces for data-free local review."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / '_ts04/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
OUT = ROOT / '_ts05p'
REVIEW_START = '2026-10-29T01:03:48+00:00'
REVIEW_UPPER_S = 600


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected one source match: ' + old)
    return text.replace(old, new, 1)


def main():
    if (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(REVIEW_START)).total_seconds() > REVIEW_UPPER_S:
        raise TimeoutError('Review preparation budget')
    OUT.mkdir(exist_ok=False)
    ledger = json.loads((ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt04/delivery_accounting.json').read_text(encoding='utf-8'))
    h = ledger['cumulative_time_charges']
    history = dict(end_to_end_s=h['end_to_end_upper_s'] + REVIEW_UPPER_S,
                   implementation_s=h['implementation_upper_s'] + REVIEW_UPPER_S,
                   post_s=h['post_recovery_report_upper_s'], load_s=h['load_s'], wait_s=h['wait_s'],
                   environment_s=h['environment_s'], training_s=h['training_s'], GPU_s=h['GPU_upper_s'])
    window = ledger['continuation_window_remaining_s'] - REVIEW_UPPER_S
    s = (SOURCE / 'terminal_sequence_development_support.py').read_text(encoding='utf-8')
    start = s.index('HISTORY_TIME='); end = s.index('NUMERICAL_KEYS=', start)
    s = s[:start] + 'HISTORY_TIME=' + repr(history) + '\nCONTINUATION_WINDOW_S=' + repr(window) + '\n' + s[end:]
    s = replace_once(s, "expected=dict(self.oldplan['limits'],search_starts=145,online_s=8700)",
                     "expected=dict(self.oldplan['limits'],search_starts=145,online_s=8700,training_s=10200,post_s=6000)")
    s = replace_once(s, "raise ValueError('only search starts and online protection amended')", "raise ValueError('authorized stage and search limits differ')")
    s = replace_once(s, "(end-start).total_seconds()!=14400", "abs((end-start).total_seconds()-CONTINUATION_WINDOW_S)>1e-6")
    s = replace_once(s, "seconds=10800-HISTORY_TIME['implementation_s']", "seconds=p['limits']['implementation_s']-HISTORY_TIME['implementation_s']")
    s = replace_once(s, "        runtime=p['runtime']", "        if self.spec['attempt']!='attempt05' or self.spec['recovery_reserve_s']!=600:raise ValueError('attempt05 identity or reserve differs')\n        runtime=p['runtime']")
    s += '''

def absolute_workspace(value):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError('An absolute workspace path is required')
    return path.resolve()


def bind_deadlines(plan, start):
    plan['deadline_utc'] = (start + dt.timedelta(seconds=CONTINUATION_WINDOW_S)).isoformat()
    plan['worker_deadline_utc'] = (start + dt.timedelta(seconds=CONTINUATION_WINDOW_S - 600)).isoformat()
    plan['implementation_deadline_utc'] = (start + dt.timedelta(seconds=plan['limits']['implementation_s'] - HISTORY_TIME['implementation_s'])).isoformat()
    plan['development_resume']['active_start_utc'] = start.isoformat()
    plan['development_resume']['historical_time'] = dict(HISTORY_TIME)
    plan['development_resume']['attempt'] = 'attempt05'
    plan['development_resume']['recovery_reserve_s'] = 600
    return plan
'''
    s = replace_once(s, "self.plan=plan;self.workspace=Path(plan['workspace']);self.spec=plan['development_resume']",
                     "self.plan=plan;self.workspace=absolute_workspace(plan['workspace']);self.spec=plan['development_resume']")
    (OUT / 'terminal_sequence_development_support.py').write_text(s, encoding='utf-8', newline='\n')
    w = (SOURCE / 'terminal_sequence_development_worker.py').read_text(encoding='utf-8')
    w = replace_once(w, 'import datetime as dt\n', 'import datetime as dt\nimport json\n')
    w = replace_once(w, "attempt='attempt02' if inherited else 'attempt03'", "attempt='attempt02' if inherited else budget.spec['attempt']")
    w = replace_once(w, '            telemetry.check()\n', "            telemetry.check()\n            if budget.remaining('post',ledger)<=plan['development_resume']['recovery_reserve_s']:quota.reject('closing reserve exhausted')\n")
    (OUT / 'terminal_sequence_development_worker.py').write_text(w, encoding='utf-8', newline='\n')
    r = (SOURCE / 'terminal_sequence_development_report.py').read_text(encoding='utf-8')
    r = replace_once(r, 'HEADS,RETRY,HISTORY_TIME', 'HEADS,RETRY,HISTORY_TIME,CONTINUATION_WINDOW_S')
    r = r.replace("'attempt03'", "plan['development_resume']['attempt']")
    r = replace_once(r, 'active<=14400', 'active<=CONTINUATION_WINDOW_S')
    r = replace_once(r, "ledger['implementation_new_s']<=10800", "ledger['implementation_new_s']<=limits['implementation_s']")
    r = replace_once(r, 'post_new<=5400', "post_new<=limits['post_s']")
    r = replace_once(r, "ledger['training_seconds']<=10800", "ledger['training_seconds']<=limits['training_s']")
    r = r.replace("score['distance_km'],score['refrigeration_cost_U']", "score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U'],score['refrigeration_cost_U']")
    r = r.replace('本次采用新绝对UTC和4小时保护', '本次采用新绝对UTC及已扣历史工作的续接窗口')
    (OUT / 'terminal_sequence_development_report.py').write_text(r, encoding='utf-8', newline='\n')
    test = (SOURCE / 'test_development_resume.py').read_text(encoding='utf-8')
    test = replace_once(test, "spec=dict(inherited_valid_ids=inherited)", "spec=dict(inherited_valid_ids=inherited,attempt='attempt05')")
    (OUT / 'test_development_resume.py').write_text(test, encoding='utf-8', newline='\n')
    note = dict(status='PREPARED_FOR_DATA_FREE_REVIEW',review_start_utc=REVIEW_START,
                review_implementation_upper_s=REVIEW_UPPER_S,historical_time=history,
                continuation_window_s=window,remaining_implementation_s=10800-history['implementation_s'],
                remaining_post_s=6000-history['post_s'],numerical_source_attempt='attempt02',new_attempt='attempt05',
                numerical_started=False,remote_connected=False)
    (OUT / 'review_accounting.json').write_text(json.dumps(note, indent=2), encoding='utf-8')
    print(json.dumps(note))


if __name__ == '__main__':
    main()
