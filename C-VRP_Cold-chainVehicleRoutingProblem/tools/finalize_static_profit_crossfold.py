"""Historical v3 finalizer is now verification-only; generic discovery retired."""
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def main():
    baseline=E/'results/static_delivery/algorithm_baselines/v3_fixed_recipe_crossfold'
    if not baseline.exists():
        raise RuntimeError('Historical v3 finalization is retired. Generic test discovery cannot be relaunched; use run_static_profit_train_tests.py. Existing evidence must not be overwritten.')
    subprocess.run([sys.executable,'-B',str(E/'tools/seal_static_profit_crossfold.py'),'--verify'],check=True)


if __name__=='__main__':main()
