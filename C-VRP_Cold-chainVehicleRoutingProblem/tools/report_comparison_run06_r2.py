"""Report the authorized r2 continuation and retain its original incident identity."""
import report_comparison_run06 as report
import json


if __name__=='__main__':
    report.LOCAL=report.LOCAL/'recovery_r2'
    report.main()
    d=json.loads((report.LOCAL/'summary.json').read_text(encoding='utf-8'))
    with (report.LOCAL/'RESULTS.md').open('a',encoding='utf-8') as f:
        f.write('\n## r2实际接续边界\n\n')
        f.write('RouteFinder起点为原cursor456；CaDA起点为已落盘的正式验收cursor1，原定位与两种pilot没有重复运行。\n\n')
        for m in d['methods']:
            r=m['records'];a=r.get('resource_accounting.json',{});p=r.get('next_update_resume.json') or r.get('acceptance/next_update_resume.json') or {}
            f.write(m['method']+'：'+json.dumps(dict(accounting=a,parent_restore_checks=p.get('restored_parent_checks'),
                saved_state_unchanged_after_probes=p.get('checks',{}).get('saved_state_unchanged_after_both_probes'),
                storage_ownership=p.get('optimizer_storage')),ensure_ascii=False)+'\n\n')
            if m['method']=='CaDA' and m.get('not_started'):
                f.write('CaDA r2因资源准入余量不足未启动，原截止后不再运行；真实已保存验收cursor仍为1，r2新增更新0，r2恢复核验未执行。先前已确认的tanh饱和及所选legal_center的pilot证据继续保留，未完成456任务。\n\n')
                f.write('原实际梯度定位：'+json.dumps(r.get('chain_cause.json'),ensure_ascii=False)+'\n\n')
                f.write('原预登记候选与选择：'+json.dumps(r.get('selected_recipe.json'),ensure_ascii=False)+'\n\n')
        f.write('绝对截止为CaDA 2026-10-22T15:15:43Z、RouteFinder 2026-10-22T21:15:43Z；等待资源和恢复检查共用剩余时间。原退出及39件核验材料保存在上级incident01，r2再次失败不自动重启。\n')
