"""Budget feasibility from phase caps; no timing measurements are invented."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def budget(prefix, branch):
    block = prefix + 3 * branch + 1 + 9
    stage_a = 22 * block + 430
    total = 700 + stage_a + 6700 + 5600 + 500
    return dict(prefix_s=prefix, branch_s=branch, block_s=block,
                stage_A_s=stage_a, total_s=total, fits_18000=total <= 18000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=float)
    parser.add_argument('--branch', type=float)
    args = parser.parse_args()
    if (args.prefix is None) != (args.branch is None):
        parser.error('Specify both phase caps together')
    if args.prefix is not None and min(args.prefix, args.branch) <= 0:
        parser.error('Phase caps must be positive')
    result = dict(status='PREPARED_NOT_RUN',
        timing_evidence='NO_REAL_PROCESS_CPU_MEASUREMENTS',
        recovery_limits_frozen=False, previous_failed_limits=budget(70, 35),
        maximum_block_s_at_18000=185,
        feasibility='prefix + 3 * branch <= 175, with all other allocations unchanged',
        minimum_total_formula='13930 + 22 * (prefix + 3 * branch + 10)',
        requested_caps=None if args.prefix is None else budget(args.prefix, args.branch),
        authorization='NO_NEW_NUMERICAL_SUBMISSION',
        preserved_B_s=6700, preserved_C_s=5600)
    (ROOT / 'budget_assessment.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
