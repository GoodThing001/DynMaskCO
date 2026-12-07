"""Register paired diagnostic blocks and a separate execution budget."""
import csv
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parent
GEOMETRIES = (101, 115, 125, 134, 143, 148)
SEEDS = (22400, 22401)
ARMS = ('CONTINUE', 'WAIT_KEEP', 'WAIT_CLEAR', 'INJECT_CLEAR', 'INJECT_KEEP')


def main():
    rng = random.Random(20261117)
    blocks = [(g, s) for g in GEOMETRIES for s in SEEDS]
    rng.shuffle(blocks)
    rows = []
    for ordinal, (geometry, seed) in enumerate(blocks, 1):
        order = list(ARMS)
        rng.shuffle(order)
        for position, arm in enumerate(order, 1):
            rows.append(dict(block_order=ordinal, block_id=f'CACHE_n{geometry}_{seed}',
                geometry=f'XTW-n{geometry}', block_seed=seed, search_seed=seed*10,
                arm_order=position, arm=arm, branch_window_s=31))
    with (ROOT/'matrix_diagnostic.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    budget = dict(status='PENDING_APPROVAL',
        approval_token='APPROVE_CACHE_DIAGNOSTIC_20261117',
        total_wall_s=5400, previous_campaign_budget_reused=False,
        components_s=dict(integration_and_preflight=900, diagnostic_stage=3840,
                          final_analysis=300, observation_transport_reserve=360),
        stage=dict(blocks=12, prefix_tickets=12, probe_tickets=12,
                   branch_tickets=60, post_tickets=84, numerical_submissions=1,
                   block_cap_s=270, worker_cap_s=3600, shell_cap_s=3630,
                   resource_admission_s=120, submission_s=30, recovery_s=60),
        block_caps_s=dict(prefix=45, probe=5, branch=40, coordination=20),
        scientific_windows_s=dict(prefix=29, probe=1, branch_total=31,
                                  intervention=1, continuation_after_intervention=30),
        request_caps=dict(prep_strict=600, core_strict=1164000000,
                          post_closing_strict=8400000, independent=24000600,
                          forward_attempts=0),
        request_cap_total=1196401200,
        same_source_candidate_for_injection_arms=True,
        training_runs=0, formal_test=False, automatic_retry=False,
        conditional_performance_stages=False,
        resource=dict(cpu=0, threads=1, gpu=None, ram_available_min_gib=6,
                      disk_available_min_gib=4),
        readiness='LOCAL_CACHE_PROTOTYPE_PASSED_RUNTIME_INTEGRATION_PENDING')
    assert sum(budget['components_s'].values()) == budget['total_wall_s']
    assert 45+5+5*40+20 == 270
    assert 12*270+60+240+60 == 3600
    assert 3630+120+30+60 == 3840
    assert sum(budget['request_caps'].values()) == budget['request_cap_total']
    assert 72*16000000+12*1000000 == budget['request_caps']['core_strict']
    assert 72*200000+12*100000+84*100000+600 == budget['request_caps']['independent']
    assert len(rows) == 60
    assert len({(r['geometry'], r['block_seed']) for r in rows}) == 12
    (ROOT/'budget_request.json').write_text(json.dumps(budget, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(status='DESIGN_BUDGET_PASS', blocks=12, branches=60,
                         total_wall_s=5400, request_cap_total=1196401200,
                         numerical_experiments_started=0), indent=2))


if __name__ == '__main__':
    main()
