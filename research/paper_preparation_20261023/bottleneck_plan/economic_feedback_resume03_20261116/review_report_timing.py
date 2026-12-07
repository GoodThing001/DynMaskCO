"""Reassess recovered results using their registered timing limits."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'mechanism/probe'
TARGET=ROOT/'report_timing_review'


def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    TARGET.mkdir()
    source=(ROOT/'mechanism/report.py').read_text(encoding='utf-8')
    updated=source.replace("    rows,terminals=[],{}", "    limits=plan['experiment']\n    prefix_s=limits['prefix_seconds']\n    branch_s=limits['branch_seconds']\n    block_s=limits['block_seconds']\n    rows,terminals=[],{}")
    updated=updated.replace("(70 if cell['arm']=='COMMON' else 35)","(prefix_s if cell['arm']=='COMMON' else branch_s)")
    updated=updated.replace("terminal['timing']['budget_s']==185","terminal['timing']['budget_s']==block_s")
    updated=updated.replace("terminal['timing']['search_finished_s']<=185","terminal['timing']['search_finished_s']<=block_s")
    updated=updated.replace("0<=h['elapsed_s']<=185","0<=h['elapsed_s']<=block_s")
    path=TARGET/'report.py'
    path.write_text(updated,encoding='utf-8')
    def decision(text):
        return ast.dump(next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=='decide'),include_attributes=False)
    assert decision(source)==decision(updated)
    sys.path.insert(0,str(ROOT/'mechanism'))
    spec=importlib.util.spec_from_file_location('reviewed_report',path)
    report=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    save_original=report.save
    csv_original=report.write_csv
    def save(target,value): save_original(TARGET/target.name,value)
    def csv(target,rows): csv_original(TARGET/target.name,rows)
    with patch.object(report,'save',save),patch.object(report,'write_csv',csv):
        result=report.close(SOURCE,'probe')
    facts=dict(status=result['status'],decision=result['decision'],selected=result['selected'],
        original_summary_preserved=True,original_campaign_close_preserved=True,
        numerical_retries=0,new_route_evaluations=0,
        changed_checks='Read prefix/branch/block seconds from recovered registered plan',
        scientific_decision_function='UNCHANGED',registered_limits=read(SOURCE/'plan.json')['experiment'])
    save_original(TARGET/'review.json',facts)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
