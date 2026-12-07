from pathlib import Path
import ast,collections,csv,datetime as dt,hashlib,importlib,json,sys,time,zipfile
P=Path(__file__).resolve().parents[1];ROOT=P.parents[3]
sys.path.insert(0,str(P/'runtime'))
from canonical_split_plan import validate,TOKEN
from rbs_budget import GLOBAL,STAGES,CELL,POST,STATE_LIMIT
from dispatch import verify_acceptance
def read(n):return json.loads((P/n).read_text(encoding='utf-8'))
def save(n,x):(P/n).write_text(json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8',newline='\n')
plan=read('plan_DISABLED.json');assert Path(plan['project'])==ROOT
assert validate(plan)=='PASS_LOCAL_RBS_PLAN'
assert plan['enabled'] is False and all(c['enabled'] is False for c in plan['cells'])
assert read('scope_DISABLED.json')['status']=='DRAFT_NOT_AUTHORIZED'
assert not Path(plan['paths']['local_attempt']).exists() and not Path(plan['paths']['local_recovered']).exists()
assert not (P/'authorization_once.json').exists() and not (P/'execution_activity_once.json').exists()
assert b'\r' not in (P/'job_DISABLED.sh').read_bytes()
budget=read('REQUEST_BUDGET_DISABLED.json')
assert budget['global_limits']==GLOBAL and budget['stage_limits']==STAGES and budget['cell_limits']==CELL
assert budget['post_limits']==POST and budget['state_limits']==STATE_LIMIT
for k in ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts'):
    assert GLOBAL[k]==sum(s.get(k,0) for s in STAGES.values())
with (P/'matrix_304_DISABLED.csv').open(encoding='utf-8-sig',newline='') as f:matrix=list(csv.DictReader(f))
assert len(matrix)==304
positions=collections.Counter((c['arm'],(c['order']-1)%4) for c in plan['cells'])
assert set(positions.values())=={19}
runtime=list(sorted((P/'runtime').glob('*.py')))
for file in runtime:
    ast.parse(file.read_text(encoding='utf-8'),filename=str(file))
    importlib.import_module(file.stem)
assert not any(x in sys.modules for x in ('jax','profit_core','profit_neural','profit_search'))
frozen=['c_search.py','split_core.py','split_records.py','swap_split_core.py']
old=P.parent/'order_flexible_split_prepared_20261108/runtime'
for name in frozen:assert (P/'runtime'/name).read_bytes()==(old/name).read_bytes(),name
mapping=read('CHECKPOINT_MAPPING.json')
assert mapping['scope_checkpoint_artifact']==plan['checkpoints']['f0_r0']['remote_directory']+'/checkpoint.json'
with zipfile.ZipFile(ROOT/plan['dependency_payload']) as z:
    names=set(z.namelist())
    assert set(mapping['additional_required_members'])<=names
request=read('EXEC_TOOL_REQUEST_DISABLED.json')
assert request['sandbox_permissions']=='require_escalated' and request['workdir']==str(ROOT)
assert '--authorized '+TOKEN in request['cmd'] and str(P/'runtime/dispatch.py') in request['cmd']
latest={}
record_files=sorted(P.glob('LOCAL_REGRESSION_*.json'))
for f in record_files:
    for r in json.loads(f.read_text(encoding='utf-8'))['records']:latest[r['test']]=dict(r,record=f.name)
assert all(r['status']=='PASS' for r in latest.values())
coverage=dict(algorithm=[k for k in latest if k.startswith('test_algorithm.')],
    actual_entry=[k for k in latest if k.startswith('test_entry.')],
    controller_and_decision=[k for k in latest if k.startswith('test_control.')])
prep_files=['AUTHORITY.txt','plan_DISABLED.json','scope_DISABLED.json','recipe_DISABLED.json','matrix_304_DISABLED.csv',
    'job_DISABLED.sh','REQUEST_BUDGET_DISABLED.json','CHECKPOINT_MAPPING.json','EXEC_TOOL_REQUEST_DISABLED.json']
accepted=dict(status='LOCAL_ACCEPTANCE',preparation_status='PREPARED_NOT_AUTHORIZED',
    accepted_utc=dt.datetime.now(dt.timezone.utc).isoformat(),unique_tests=len(latest),tests=list(latest.values()),coverage=coverage,
    record_files=[f.name for f in record_files],runtime_sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in runtime},
    prepared_sha256={n:hashlib.sha256((P/n).read_bytes()).hexdigest() for n in prep_files},
    frozen_reuse_byte_equal=frozen,checks=dict(actual_entry_imports=True,absolute_entry=True,disabled_matrix=True,
        matrix_cells=304,balanced_arm_positions=19,integer_budget_closed=True,linux_script_lf=True,checkpoint_payload_mapping=True,
        no_real_import=True,formal_output_absent=True,remote_qualification='PENDING'),
    real_instances_read=0,weights_loaded=0,real_evaluations=0,backbone_forwards=0,training=0,
    remote_connections=0,active_scope_created=False,source_identity_purpose='Consumed by dispatch.verify_acceptance to reuse passed artificial acceptance')
save('LOCAL_ACCEPTANCE.json',accepted);verify_acceptance(P)
review='''# 最终入口、候选池、时间和预算复核

LOCAL_ACCEPTANCE / PREPARED_NOT_AUTHORIZED。本轮交付是固定包准备；远端资格PENDING。

|复核对象|实际实现与结论|
|---|---|
|唯一入口|dispatch.py run→canonical_split_entry.main/run→solve_neural→block_search；ALNS同一父入口子分支，非零退出先合并消耗再传播|
|原C与冻结模块|c_search、split_core、split_records、swap_split_core与OFS锁定副本逐字节一致；新增路径仅本包|
|8＋8池|candidate_pool按完整排列去重，距离前8＋剩余均匀无放回8；小池全取、同分字典序、非正分不删除|
|D/G公平域|同一候选函数和无臂局部随机种子；同输入同池，不消费B随机流；各单元缓存隔离|
|显式序列|explicit_split直接向enumerate_arcs和dag_partition传入π'；pair仅子集，原切点回退；不重新规范排序|
|经济排序|所需全部pair按评分截止完成才登记值；UNKNOWN不是0；正分优先，其余距离回退；实际访问顺序变化单列作为机制暴露|
|触发边界|原C触发序号必须增加1且为1—8；第9/10次不调用，无模块接受递归|
|计时|同步后任务构造前60秒；C返回立即t_C，局部t_C+0.5、评分t_C+0.15，虚拟迟到审计不进入history|
|原子越界|记录实际耗时和overrun，正常截断保留此前已接受解；请求/审计/外层保护传播为失败|
|资格与加载|传输、资格和加载共用1800秒；真实工作器本机进入时起算硬截止；跨机只传剩余额度|
|矩阵与预算|304项全部DISABLED，四臂每位置19次；单元/阶段/全局整数一致，父子同源；68秒包含60秒及单元收尾|
|失败与回收|失败不启动下一行；权威controller_status只有一个；确认退出后一次封包，成员身份核对，原失败和回收失败分列|
|费用闭合|独立生产者收据与阶段、汇总核对；UNKNOWN或非零退出不能COMPLETE；本地覆盖的远端墙钟不重复相加|
|累计准备|活动起点与首段证据见activity_start.json，关账见activity.json；旧专项成本和余额均不转入|

人工验收覆盖明细与每个用例的有效通过记录见LOCAL_ACCEPTANCE.json。原始验收记录保留，源码变化只重跑受影响用例，没有重复真实搜索或性能试验。

实际资格将检查原服务器、Python、项目模块、CPU/GPU资源、冻结配置、fold、FREEZE_LOCK和原检查点；本地导入和人工验收不代表上述条件已在远端通过。

未来完整执行命令见CONTINUE_DISABLED.txt和EXEC_TOOL_REQUEST_DISABLED.json。只有另获明确数值授权后才允许调用。失败或触限停止，不修改固定配方或追加版本。
'''
(P/'FINAL_REVIEW.md').write_text(review,encoding='utf-8',newline='\n')
print(json.dumps(dict(unique_tests=len(latest),coverage={k:len(v) for k,v in coverage.items()},
    runtime_modules=len(runtime),status='LOCAL_ACCEPTANCE',preparation_elapsed_so_far_s=time.perf_counter()-338368.8307191+39.445620)))
