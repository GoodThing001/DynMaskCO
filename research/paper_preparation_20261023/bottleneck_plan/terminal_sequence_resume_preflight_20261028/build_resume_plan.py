"""Assemble continuation JSON and inherited records; never deploy or start."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'prepared'))
from terminal_sequence_resume_support import make_plan, read, write_completion


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--origin', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--remote-workspace', required=True)
    parser.add_argument('--active-start-utc', required=True)
    parser.add_argument('--prelaunch-json', type=Path, required=True)
    parser.add_argument('--runtime-json', type=Path, required=True)
    parser.add_argument('--authorized', action='store_true')
    args = parser.parse_args()
    original = read(args.origin/'execution.json')
    delivery = read(args.origin/'delivery_accounting.json')
    plan = make_plan(original, delivery, args.remote_workspace,
        args.active_start_utc, read(args.prelaunch_json), read(args.runtime_json),
        authorized=args.authorized)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/'inherited').mkdir()
    files = {'execution.json':'execution.json',
             'delivery_accounting.json':'delivery_accounting.json',
             'remote/outputs/completion.json':'completion.json',
             'remote/outputs/integration_equivalence.json':'integration_equivalence.json'}
    for source, name in files.items():
        (args.out/'inherited'/name).write_bytes((args.origin/source).read_bytes())
    for name in ('scope.json','sources.json','environment_plan.json'):
        (args.out/name).write_bytes((args.origin/name).read_bytes())
    write_completion(args.out/'execution.json', plan)
    print('Continuation JSON prepared; no deployment or numerical start.')


if __name__ == '__main__':
    main()
