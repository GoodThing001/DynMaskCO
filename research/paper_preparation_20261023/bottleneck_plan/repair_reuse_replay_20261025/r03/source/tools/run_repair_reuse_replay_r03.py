"""Local one-shot preparation tests and the authorized 128 fixed repairs."""
import argparse
import datetime
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import shutil
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E, WORKSPACE_ROOT as ROOT

OUT = ROOT/'research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03'


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def test_worker():
    import unittest
    from unittest.mock import patch
    sys.path[:0] = [str(E/'scripts/static_profit'), str(E/'scripts/tests')]
    import test_repair_route_reuse as tests
    import profit_core
    suite = unittest.TestSuite(tests.ReuseTests(name) for name in tests.TESTS)
    with patch.object(profit_core, 'load_original', side_effect=AssertionError('real original data in token tests')), \
         patch.object(profit_core.PublicationModel, 'route', side_effect=AssertionError('physical oracle in token tests')):
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, failfast=True).run(suite)
    save(OUT/'tests.json', dict(status='PASS' if result.wasSuccessful() else 'FAIL', tests=result.testsRun,
        whitelist=list(tests.TESTS), real_instance_reads=0, real_route_evaluations=0,
        original_model_reads=0, full_model_forwards=0, gpu_enabled=False,
        pure_token_score_table_tests=True, generic_discovery=False))
    return 0 if result.wasSuccessful() else 1


def finish_report(plan):
    from repair_reuse_replay import read, write_table
    outcome = read(OUT/'outputs/completion.json')
    rows = [json.loads(line) for line in (OUT/'outputs/records.jsonl').read_text().splitlines()] if (OUT/'outputs/records.jsonl').exists() else []
    summaries=[]
    for phase in ('equivalence','timing'):
        for arm in ('B','R'):
            subset=[r for r in rows if r['arm']==arm and (('repeat' in r)==(phase=='timing'))]
            summaries.append(dict(phase=phase,arm=arm,repairs=len(subset),
                core_requests=sum(r['core_requests'] for r in subset),
                all_requests_including_audit=sum(r['total_requests_including_audit'] for r in subset),
                cache_hit=sum(r['cache_final']['hits'] for r in subset),
                cache_miss=sum(r['cache_final']['misses'] for r in subset),
                independent_routes=sum(r['audit']['routes'] for r in subset),
                exact_options_reused=sum(r['stats'].get('exact_options_reused',0) for r in subset),
                position_rows_reused=sum(r['stats'].get('position_rows_reused',0) for r in subset),
                new_priority_values=sum(r['stats'].get('priorities_computed',r['stats'].get('ranked_positions',0)) for r in subset)))
    write_table(OUT/'outputs/request_reuse_summary.csv',summaries)
    lines=['# 保持基础B决策的repair内部复用：r03','',f"状态：**{outcome['status']}**；决定：**{outcome.get('decision','NOT_COMPLETE')}**。",'',
        '## 唯一实现差异','',
        'R在一次repair内保存pending客户×路线的容量资格、位置优先级排序和已精评动作。变化路线单独失效，未变路线保持；每步重新归并全局top8，新进入位置按原oracle精评。singleton仍请求原路线缓存，索引按当前len(routes)重建。原B、精确评价器和公共运行器未修改。', '',
        '原task.route的LRU缓存属于既有机制。此次减少的是其上游重复排序及已知插入请求；没有重建精确评价器。GVNS SourceReuse面向固定源N1的未变路线总分，本模块仅在十客户repair内保留插入位置及动作结果，不恢复GVNS。','',
        '## 静态等价依据和调用包络','',
        '固定H与未变路线使容量、边界、位置优先级及原算式ΔU不变；各路线按(-priority,route_id,position)排序后归并，与原全局lexsort具有相同全序。只精评同一全局前8；变化路线清除旧资格/排序/动作，当前客户移除；singleton和regret2平分不变。缓存命中仍执行原每一top8位置的截止检查。', '',
        '10+9+…+1=55个pending请求；每个最多8×2+1=17次route请求，核心≤935；repair终态≤100，独立审计≤200，合计≤1235，包含在原1435包络。源状态16次各≤200；128×1435+16×200=186880≤250000，单次≤2000。cache hit/miss每次入口均计请求，miss触发的同一次底层计算另报告但不重复计为第二个请求；绕过缓存直接调用与独立复算单独计数。没有新增填表式oracle预评估。','',
        '## 测试与真实输入预检','',
        '8项显式token/预设评分表测试覆盖局部失效、容量变化的top8替换、稳定平分、singleton/K、不可行复用、命中截止、regret决策和生命周期；不调用真实实例或物理评价器。真实阶段逐件读取原16个NPZ的B_logits、原context映射、原身份记录和四例冻结主条件，见outputs/actual_input_preflight.json；没有权重加载、网络前向、训练或外层搜索。','']
    if outcome['status']=='COMPLETE':
        lines+=['## 逐步等价与计时结果','',
            '16上下文全部B/R逐步等价通过后才执行96次计时修复。128次修复、1280次实际插入全部完成；16个源状态与128个新完整结果逐件独立审计。所有pending、容量合格位置、全局top8、可行选项/ΔU、regret、所选客户/位置及最终路线均核对，离散决策相同、数值差≤1e-7U。', '',
            f"整体16上下文中位配对speedup的几何平均：**{outcome['overall_speedup']:.6f}×**。",'',
            '|实例|四上下文speedup几何平均|','|---|---:|']
        lines += [f'|{case}|{value:.6f}×|' for case,value in outcome['per_case_speedup'].items()]
        lines += ['', '|原门槛|满足|','|---|---|']+[f'|{key}|{value}|' for key,value in outcome['gates'].items()]
        lines += ['', '原始配对秒数见outputs/raw_repairs.csv，各上下文中位数及speedup见outputs/paired_timings.csv；完整逐步记录在outputs/records.jsonl。三个计时重复用于降低波动，独立实例仍为四个。','']
    else:
        lines += ['## 未完成','',f"阶段：{outcome.get('stage')}；错误：{outcome.get('error')}。",'',
            f"已完成修复{outcome.get('completed_repairs')}，等价上下文{outcome.get('equivalent_contexts')}。原日志、失败状态及缺项保留，未自动重试；不填0或作完整提速结论。",'']
    lines += ['## 请求、审计和资源','',f"实际请求及审计计数：`{json.dumps(outcome['requests'],ensure_ascii=False)}`。",'',
        '请求/局部复用分项见outputs/request_reuse_summary.csv；cache miss描述底层严格计算，缓存hit和局部动作复用不等同于真实重新计算。repair计时包含独立空缓存建立、局部结构、筛选/归并、原精评和终态检查；原始解析、H查表、轨迹输出和独立审计另列。所有B/R按预登记AB/BA规则交替。', '',
        '环境、单CPU亲和性和线程变量见resource.json，数据无关测试、数值阶段和总保护分别为300/900/1200秒；GPU关闭，没有远端部署。独立审计包含完整覆盖、容量、有向时间窗、连续等待、服务完成品质、回仓和金额，逐路线原件见outputs/independent_routes.jsonl。','',
        '## 结论边界','']
    if outcome.get('decision')=='PASS_FIXED_REPLAY_ONLY':
        lines += ['本次仅通过固定状态等价与工程提速门槛，值得提交同批B/R固定次数及60秒收益验证申请；该申请未启用。本轮不运行同时间业务实验。','']
    elif outcome['status']=='COMPLETE':
        lines += ['未同时满足原工程继续条件，停止这个具体复用实现，不追加数据结构、参数或计时补救。','']
    lines += ['固定回放提速不代表60秒净效益改善，也不代表优于ALNS。METHOD_FINAL、12终点、16/5/4/4预算及Q/K和其他既有STOP保持；validation新增0，正式测试关闭，监控PAUSED。无提交推送，完成后停止。','',
        '执行入口（仅本批一次）：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/run_repair_reuse_replay_r03.py`。不能重跑覆盖本目录。']
    with (OUT/'README.md').open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')


def real_worker():
    sys.path.insert(0,str(E/'scripts/static_profit'))
    from repair_reuse_replay import execute, read
    plan=read(OUT/'execution.json')
    execute(OUT/'outputs',plan)
    finish_report(plan)
    forbidden=set(sys.modules)&{'jax','torch','profit_neural','models.CVRPModel'}
    if forbidden:raise RuntimeError('unexpected model/GPU import: '+str(forbidden))
    save(OUT/'no_model_calls.json',dict(forbidden_model_imports=[],model_forwards=0,weight_reads=0,
        training_updates=0,outer_searches=0,remote_operations=0))


def record_resources(out):
    import psutil
    process=psutil.Process()
    save(out/'resource.json',dict(cpu=process.cpu_affinity()[0],affinity=process.cpu_affinity(),cpu_model=platform.processor(),
        platform=platform.platform(),python=sys.executable,python_version=platform.python_version(),
        available_ram_GiB=psutil.virtual_memory().available/2**30,free_disk_GiB=shutil.disk_usage(str(out)).free/2**30,
        disk_interface='shutil.disk_usage(str(OUT)).free',
        thread_environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','CUDA_VISIBLE_DEVICES','JAX_PLATFORMS')},
        versions={n:importlib.metadata.version(n) for n in ('numpy','psutil')}))


def launcher_test_worker():
    import unittest
    class ActualResourceRegression(unittest.TestCase):
        def test_real_resource_capture_and_json_write(self):
            record_resources(OUT)
            result=json.loads((OUT/'resource.json').read_text(encoding='utf-8'))
            self.assertGreater(result['free_disk_GiB'],0)
            self.assertEqual(len(result['affinity']),1)
            self.assertEqual(result['disk_interface'],'shutil.disk_usage(str(OUT)).free')
            self.assertEqual(os.environ.get('CUDA_VISIBLE_DEVICES'),'')
            self.assertEqual(os.environ.get('JAX_PLATFORMS'),'cpu')
            self.assertEqual(result['thread_environment']['CUDA_VISIBLE_DEVICES'],os.environ.get('CUDA_VISIBLE_DEVICES'))
            self.assertEqual(result['thread_environment']['JAX_PLATFORMS'],'cpu')
            self.assertTrue(all(result['thread_environment'][k]=='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')))
    result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2,failfast=True).run(
        unittest.TestSuite([ActualResourceRegression('test_real_resource_capture_and_json_write')]))
    save(OUT/'launcher_regression.json',dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        real_disk_interface=True,mocked_disk=False,original_instance_reads=0,B_logits_reads=0))
    return 0 if result.wasSuccessful() else 1


def initialize_cpu_environment():
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
        NUMEXPR_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',
        PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    import psutil
    process=psutil.Process();cpu=min(process.cpu_affinity());process.cpu_affinity([cpu])
    return process


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--worker',choices=('launcher','tests','real'))
    args=parser.parse_args()
    started=time.perf_counter();stages=[];stage='startup'
    if not args.worker:
        OUT.mkdir(parents=True,exist_ok=False)
    try:
        process=initialize_cpu_environment()
        # Every process initializes its own environment before any worker import/dispatch.
        if args.worker=='launcher':
            stage='launcher_resource_regression';return launcher_test_worker()
        if args.worker=='tests':
            stage='algorithm_tests';return test_worker()
        if args.worker=='real':
            stage='fixed_replay';return real_worker()
        (OUT/'outputs').mkdir()
        scope=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='repair-reuse-local-r03',
            allowed=[dict(fold=0,role='train',case=c) for c in ('r101','r201','rc101','rc201')],operations=['search'],artifacts=[])
        plan=dict(authorization='AUTHORIZED_FIXED_REPAIR_REUSE_R03_ONCE',scope=scope,
            context_source='research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/plan.json',
            heat_source='run01/outputs/P1/cache/B_logits',arms=['B','R'],contexts=16,trace_repairs=32,timed_repairs=96,
            repairs_max=128,insertions_max=1280,route_requests_max=250000,per_repair_max=2000,
            static_bound=dict(pending_sets=55,requests_per_set=17,core_options=935,terminal=100,
                strict_post=100,independent_post=100,actual_bound=1235,retained_conservative_bound=1435,
                source_audit=200,all_requested_bound=186880),
            order='all 16 equivalence contexts first; trace AB/BA by context parity; timed AB/BA by (context_index+repeat) parity',
            repeats=3,topk=8,regret2=True,fallback=False,objective='frozen main_Product1/minquality0.8/nominal',
            gates=dict(overall_speedup=1.15,minimum_case_speedup=.95,improving_cases=3),
            limits_s=dict(tests=300,real_and_post=900,total=1200),budget=[16,5,4,4],validation_added=0,monitor='PAUSED',
            prior_failure='r01/r02 NOT_COMPLETE preserved; not reused for numerical results')
        save(OUT/'execution.json',plan)
        commands={phase:[sys.executable,'-B',str(Path(__file__).resolve()),'--worker',phase] for phase in ('launcher','tests','real')}
        save(OUT/'locked_commands.json',commands)
        test_start=time.perf_counter()
        for phase in ('launcher','tests','real'):
            stage=phase;begin=time.perf_counter()
            limit=900 if phase=='real' else 300-(time.perf_counter()-test_start)
            with (OUT/(phase+'.log')).open('x',encoding='utf-8') as log:
                completed=subprocess.run(commands[phase],stdout=log,stderr=subprocess.STDOUT,
                    timeout=min(limit,1200-(time.perf_counter()-started)),check=False)
            stages.append(dict(phase=phase,exit=completed.returncode,wall_seconds=time.perf_counter()-begin))
            if completed.returncode:raise RuntimeError(phase+' worker failed with exit '+str(completed.returncode))
        save(OUT/'process_completion.json',dict(status='FINISHED',stages=stages,total_wall_seconds=time.perf_counter()-started,
            automatic_retry=False,cpu_affinity=process.cpu_affinity()))
    except BaseException as exc:
        prefix='worker_'+args.worker if args.worker else 'launcher'
        (OUT/(prefix+'_failure.log')).write_text(traceback.format_exc(),encoding='utf-8')
        name=prefix+'_failure.json' if args.worker else 'process_completion.json'
        save(OUT/name,dict(status='NOT_COMPLETE',stage=stage,error=type(exc).__name__+': '+str(exc),
            stages=stages,total_wall_seconds=time.perf_counter()-started,automatic_retry=False))
        raise
    print(json.dumps(dict(status='FINISHED',output=str(OUT),stages=stages,total_wall_seconds=time.perf_counter()-started)))


if __name__=='__main__':raise SystemExit(main())
