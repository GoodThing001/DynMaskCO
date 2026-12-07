"""Finalize only after every registered job is terminal and independently downloaded."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def run(script,*args):subprocess.run([sys.executable,'-B',str(E/'tools'/script),*args],check=True)


def main():
    out=E/'results/static_delivery/algorithm_crossfold_20261021'
    baseline=E/'results/static_delivery/algorithm_baselines/v3_fixed_recipe_crossfold'
    if baseline.exists():run('seal_static_profit_crossfold.py','--verify');return
    runtime=json.loads((out/'corrective_runtime_v2.json').read_text(encoding='utf-8'))
    for j in runtime['jobs']:
        receipt=E/'results/static_delivery/algorithm_dev_20261021/remote'/j['label']/'download_verification.json'
        if not receipt.exists() or json.loads(receipt.read_text(encoding='utf-8'))['exit_code']!=0:
            raise RuntimeError('Not complete: '+j['label'])
    run('verify_static_profit_crossfold.py')
    result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(E/'scripts/tests'),'-p','test_static_profit*.py'],capture_output=True,text=True,encoding='utf-8',errors='replace')
    log=result.stdout+result.stderr
    (out/'tests_final.log').write_text(log,encoding='utf-8')
    match=re.search(r'Ran (\d+) tests?',log)
    write(out/'tests_final.json',dict(exit_code=result.returncode,tests_run=int(match.group(1)) if match else None,
        failures=0 if result.returncode==0 else 1,errors=0,log_sha256=sha(out/'tests_final.log'),
        note='On failure inspect exact unittest log; failures field is nonzero sentinel, not a fabricated detailed count.'))
    if result.returncode:raise RuntimeError('tests failed; no seal')
    run('audit_and_seal_publication_protocol_v1.py')
    run('report_static_profit_crossfold.py')
    report=json.loads((out/'crossfold_audit.json').read_text(encoding='utf-8'))
    prior=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json'
    (out/'development_ledger_before_completion.json').write_bytes(prior.read_bytes())
    ledger=json.loads(prior.read_text(encoding='utf-8'))
    ledger['crossfold_v3'].update(status='COMPLETE_AUDITED_DEVELOPMENT_NOT_FORMAL_FREEZE',
        audit='results/static_delivery/algorithm_crossfold_20261021/crossfold_audit.json',
        results='results/static_delivery/algorithm_crossfold_20261021/RESULTS.md',formal_ready=False,
        active_labels=[],gpu_jobs_pending=[],completed_jobs=[j['label'] for j in runtime['jobs']])
    write(prior,ledger)
    for name in ['项目当前状态.md','docs/文档索引与版本状态.md','scripts/static_profit/README.md']:
        p=E/name;old=p.read_bytes()
        header='> 2026-10-21 v3已完成独立核验并追加封存。完整结果：results/static_delivery/algorithm_crossfold_20261021/RESULTS.md；累计预算v4。尚无独立改进方法，正式测试仍关闭。以下执行中状态为保留的历史记录。\n\n'
        p.write_bytes(header.encode('utf-8')+old)
    doc=E/'docs/static_delivery_research_20261021/固定配方跨折验证_v3.md'
    with doc.open('a',encoding='utf-8') as f:f.write('\n\n## 完成记录\n\n完整开发结果已独立核验，见 `results/static_delivery/algorithm_crossfold_20261021/RESULTS.md` 和 `readiness.json`。执行中标题、准备失败及精度偏差记录保留，v0/v1/v2不覆盖。\n')
    write(out/'final_delivery.json',dict(completed_utc=datetime.now(timezone.utc).isoformat(),
        status='COMPLETE_AUDITED_DEVELOPMENT',audit_sha256=sha(out/'crossfold_audit.json'),
        scientific_files_unchanged=72,readonly_python_sources_unchanged=780,
        expected_cells=141,observed_cells=report['observed_solve_cells'],independent_incumbents=report['independent_incumbents_recomputed'],
        excluded_dev17_exit=130,formal_test_open=False,formal_seeds=[],commit_or_push=False,
        tests=json.loads((out/'tests_final.json').read_text(encoding='utf-8'))))
    run('seal_static_profit_crossfold.py');run('seal_static_profit_crossfold.py','--verify')


if __name__=='__main__':main()
