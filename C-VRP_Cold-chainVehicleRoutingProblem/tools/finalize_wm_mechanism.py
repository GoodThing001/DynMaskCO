"""Descriptive TRAIN report and append-only seal; never launch a search."""
import argparse
import csv
import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/wm_mechanism_20261021'
A=E/'results/static_delivery/algorithm_mechanism_archives/wm_train_v1'
DOC=E/'docs/static_delivery_research_20261021/WM训练集机制执行_v1.md'
TOOLS=['register_wm_mechanism.py','test_wm_datafree.py','wm_mechanism_remote.py','verify_wm_mechanism.py',
       'audit_wm_remote_evidence.py','finalize_wm_mechanism.py','record_wm_admission.py','record_wm_launch.py']

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def mean(xs):return statistics.mean(xs)
def csvrows(n):return list(csv.DictReader((O/n).open(encoding='utf-8-sig',newline='')))
def table(headers,rows):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'

def verify():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    print(json.dumps(dict(status='PASS_WM_ARCHIVE_SHA',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))))

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    if args.verify:verify();return
    if A.exists():raise ValueError('archive exists; only --verify permitted')
    audit=read(O/'audit.json');plan=read(E/'configs/static_delivery/wm_mechanism_execution_v1.json')
    assert audit['status']=='COMPLETE_AUDITED_TRAIN_MECHANISM' and audit['observed_valid_cells']==96
    for n,h in read(O/'protected_before.json').items():assert sha(ROOT/n)==h,n
    for n,h in plan['source_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    tests=read(O/'datafree_tests/result.json')
    assert tests['tests']==36 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h,n
    evidence=read(O/'remote_evidence_receipt.json');assert evidence['exit_code']==evidence['original_exit_code']==0
    for row in evidence['files'].values():assert sha(E/row['local'])==row['sha256']
    g=audit['gate'];rows=csvrows('per_cell.csv');diffs=csvrows('paired_differences.csv');anytime=csvrows('anytime.csv')
    S={(r['regime'],r['policy'],r['ranking']):r for r in audit['summary']}
    decision='通过本轮训练机制门槛；验证仍关闭' if g['passed'] else '停止WM，不追加补救实验；验证仍关闭'
    text=['# WM独立工作解：训练集机制诊断\n',f'**决定：{decision}。**\n',
        '本轮只恢复工作解与最好解的独立状态。best_only仅接受严格改善的工作解；WM接受预算内独立审计完成的完整可行重建，最好解仍仅改善。没有SA、ALNS、D/F、GVNS、续训或其他结构改动；不预先认定创新性。\n',
        '原WM草案保持DRAFT原字节，另建执行配置启用用户授权的train机制矩阵。4个既往已见fold0/train原实例r101/r201/rc101/rc201，开发搜索种子1000/1001，6臂×固定32次完整修复/严格60秒，共96单元。每制度每臂n=8；无新增validation配置，基础fold0仍12/12。\n',
        '## 预登记判定与逐实例差值\n',
        table(['门槛','观测','判定'],[
            ['96单元完整独立审计',audit['observed_valid_cells'],g['complete_audited']],
            ['本轮无范围违例',g['no_scope_violations'],g['no_scope_violations']],
            ['训练排序固定工作量WM−best ≥0 U',f"{g['fixed_trained_WM_minus_best_U']:+.6f}",g['fixed_trained_WM_minus_best_U']>=0],
            ['训练排序60秒WM−best >1 U',f"{g['wall_trained_WM_minus_best_U']:+.6f}",g['wall_trained_WM_minus_best_U']>1],
            ['60秒正差值实例 ≥3/4',g['wall_positive_cases'],g['wall_positive_cases']>=3],
            ['60秒训练策略增益−距离策略增益 >1 U',f"{g['wall_interaction_U']:+.6f}",g['wall_interaction_U']>1]])]
    text.append(table(['原实例','固定32次训练排序WM−best U','60秒训练排序WM−best U'],
        [[c]+[f"{mean(float(r['WM_minus_best_U']) for r in diffs if r['case']==c and r['regime']==regime and r['ranking']=='trained'):+.6f}" for regime in ('fixed','wall')] for c in plan['cases']]))
    text.append('逐实例先平均两个搜索种子。全部逐种子差值及等价损失成本相对变化见paired_differences.csv，训练与距离的逐对交互见interactions.csv；阈值没有按结果修改。L=品质价值损失＋距离费＋制冷费，同实例ΔU=−ΔL，百分比使用各配对参照L后取平均。\n')
    text.append(table(['制度','排序','WM−best均值U','配对损失成本降低%'],
        [[regime,ranking]+[f"{mean(float(r[key]) for r in diffs if r['regime']==regime and r['ranking']==ranking):+.6f}" for key in ('WM_minus_best_U','relative_loss_reduction_pct')]
         for regime in ('fixed','wall') for ranking in ('trained','shuffled','distance_top8')]))
    interactions=csvrows('interactions.csv')
    text.append(table(['制度','训练策略增益−距离策略增益U'],
        [[regime,f"{mean(float(r['trained_gain_minus_distance_gain_U']) for r in interactions if r['regime']==regime):+.6f}"] for regime in ('fixed','wall')]))
    if g['wall_trained_WM_minus_best_U']<0 and g['wall_interaction_U']>0:
        text.append('训练排序的60秒WM绝对差值为负，而相对距离排序的差分交互为正：这是距离排序下WM退步更大所形成的条件性正交互，不能写成WM提高了训练排序的60秒净效益，也不能替代完整准入门槛。\n')
    for regime in ('fixed','wall'):
        text.append(f'## {regime}六臂结果\n')
        text.append(table(['工作策略','排序','净效益U','品质损失U','距离费U','制冷费U','车辆数','完整修复数','前向数','接受/劣化接受'],
            [[p,r]+[f"{S[regime,p,r][k]:.6f}" for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','iterations','forward_calls')]
             +[f"{S[regime,p,r]['accepted']:.2f}/{S[regime,p,r]['accepted_worse']:.2f}"]
             for p in ('best_only','unconditional_feasible') for r in ('trained','shuffled','distance_top8')]))
        text.append(table(['工作策略','排序','插入请求','单客户检查','缓存miss','总实测s','初始化s','特征/推理/传输s','越界s','收尾审计s'],
            [[p,r]+[f"{S[regime,p,r][k]:.6f}" for k in ('exact_positions','singleton_checks','cache_misses','total_s','initialization_s','feature_inference_transfer_s','overrun_s','closing_s')]
             for p in ('best_only','unconditional_feasible') for r in ('trained','shuffled','distance_top8')]))
    text.append('固定制度以32次完整修复为工作量，实际插入候选请求、缓存miss和前向数分别计数。候选数不足8时按真实数量处理；不填充，不将固定迭代数自动当等FLOPs或等独特候选。所有六臂均执行同一完整前向、打乱/距离热图构造及三套排序，再由指定排序选top8精确遗憾修复。距离臂是机制匹配控制，不能作为无网络部署速度。各臂新建任务及独立缓存，共同在线初解与配对移除随机流。工作轨迹不同后热图输入/候选内容自然可不同。\n')
    text.append('## 严格预算anytime与资源\n')
    text.append(table(['工作策略','排序','1秒U/有效数','10秒U/有效数','60秒U/有效数'],
        [[p,r]+[(lambda xs:f"{mean(float(x['net_benefit_U']) for x in xs):.6f}/{len(xs)}" if xs else '无预算内有效解/0')(
            [x for x in anytime if x['regime']=='wall' and x['policy']==p and x['ranking']==r and int(x['seconds'])==t and x['valid']=='True']) for t in (1,10,60)]
         for p in ('best_only','unconditional_feasible') for r in ('trained','shuffled','distance_top8')]))
    resource=audit['resources'];loading=audit['loading'];identity=audit['checkpoint_identity'];started=read(O/'remote/wm01/started.json')
    launch=read(O/'launch_ledger_receipt.json')
    text.extend([f"单逻辑CPU {started['cores']}＋5090物理GPU{started['gpu_index']}，UUID {started['gpu_identity'][2]}，CPU型号{identity['cpu_model']}。独立tmux、总保护12600秒，原始退出码0。启动前卡1无计算进程、利用率0%，未共享0卡或停止其他任务。资源准入原件见remote/wm01/prelaunch_admission.json。共享服务器上未持有系统级独占预约，不能据启动快照声称全程无人干扰。\n",
        f"首次登记等待状态至启动前复查的墙钟间隔{launch['queue_observed_elapsed_s']:.6f}s，含跨轮次等待，不是实验耗时，也不表示持续轮询；实验12600秒保护与其分开。周期监控始终PAUSED。\n",
        f"检查点加载{loading['checkpoint_loading_s']:.6f}s，train预热/JIT {loading['warmup_jit_s']:.6f}s（{loading['warmup_case']}）。作业内总实测{resource['elapsed_s']:.6f}s；采样峰值进程树RSS {resource['observed_peak_tree_rss_bytes']/2**20:.3f}MiB，自有显存{resource['observed_peak_own_gpu_MiB']}MiB。峰值为采样观测下界，共享页可能重复。依赖：{json.dumps(identity['versions'],ensure_ascii=False)}。\n",
        '上述3058秒级总实测是Resources上下文内的计时，包含加载、预热、全部单元、监控及输出；上下文前Python/JAX导入及末尾退出/manifest打包未单独测量，不冒称精确进程端到端总耗时。原timeout包围完整实验进程。\n',
        '实例加载、初始化、特征/传输、同步前向、排序、修复、接受前独立审计均在求解预算。任何迟到候选不得更新工作解或最好解；完整轨迹保存候选、移除集、接受决定、审计完成时间及最好解UTC时间。1/10/60秒只用已审计完成的有效incumbent。收尾最好解重算在预算外单列，不能提高预算内成绩。逐单元实测、越界及收尾见per_cell.csv，不将固定60秒说成总耗时恰好60秒。\n',
        f"独立重算{audit['independent_candidate_audits']}个完整候选及{audit['independent_best_incumbents']}个最好解事件，核对覆盖、容量、时窗、品质、回仓和金额；最终各车发车/服务/回仓时刻和品质见independent_routes.json。36项数据无关白名单测试通过，真实数据/权重读取及网络前向均0；未运行通用discover。72科研冻结及{audit['readonly_files_unchanged']}只读源码保持不变，旧v0—v3、m1、审查封存和原WM草案逐件SHA未变。\n",
        '## 解释边界及后续限制\n',
        '已有证据限于本轮四个训练例、一个既有1440步检查点和两个搜索随机种子。策略差值检验是否恢复工作轨迹改善最好净效益；训练相对距离的差分交互只支持该条件下的机制关联，不能替代跨检查点训练重复或未见数据的泛化证据。打乱热图结果一并保留，不因负结果更换门槛或样本。\n',
        '本轮不撤销历史几何可见性，也不撤销m1旧通用测试跨角色访问。m1仍STOP。WM通过仅准许形成后续提案，未通过则停止且不追加救援。后续validation仍受基础谱系fold0已12/12、新协议需另行批准、方法身份/权重封存、历史可见性推断范围及必要强基线资格限制。不得改名重置预算、借D/ALNS额度或自行转其他折选架构；正式101—110及outer-test关闭。没有运行GVNS、恢复周期监控、提交或推送。\n',
        '复查（仅审计，不搜索/训练）：\n\n```powershell\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_wm_mechanism.py\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finalize_wm_mechanism.py --verify\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_and_seal_publication_protocol_v1.py\n```\n'])
    (O/'RESULTS.md').write_text('\n'.join(text),encoding='utf-8')
    ready=dict(decision=g['decision'],candidate_stopped=not g['passed'],next_validation_authorized=False,
        new_validation_configurations=0,new_training_steps=0,parent_base_fold0='12/12; no reset',
        formal_test_open=False,m1='STOP',monitor='PAUSED',gate=g,result=(O/'RESULTS.md').relative_to(E).as_posix())
    dump(O/'readiness.json',ready)
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json'
    before=O/'development_ledger_before_completion.json'
    if before.exists():raise ValueError('completion ledger receipt exists; no overwrite')
    before.write_bytes(ledger.read_bytes());l=read(ledger)
    l['wm_train_mechanism']=dict(**ready,previous_ledger_sha256=sha(before),archive=A.relative_to(E).as_posix())
    dump(ledger,l)
    banner=f"> 最新已完成：WM工作解训练机制96单元独立核验；{decision}。结果：results/static_delivery/wm_mechanism_20261021/RESULTS.md。m1仍STOP，基础fold0仍12/12，监控PAUSED。以下历史记录保留。\n\n"
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md']
    for entry in entries:
        old=entry.read_bytes();snapshot=O/('entry_before_completion_'+entry.name)
        if snapshot.exists():raise ValueError('entry snapshot already exists')
        snapshot.write_bytes(old);entry.write_text(banner+old.decode('utf-8'),encoding='utf-8')
    files=[p for p in O.rglob('*') if p.is_file() and p.name!='payload.zip']
    files+=list((E/'scripts/static_profit').glob('*.py'))+[E/'tools'/n for n in TOOLS]
    files+=[E/'scripts/tests'/n for n in ('test_wm_mechanism.py','test_static_profit_scope.py')]
    files+=[E/'configs/static_delivery'/n for n in ('wm_mechanism_execution_v1.json','wm_mechanism_execution_v1.sha256','wm_mechanism_access_v1.json')]
    files+=[DOC,ledger]+entries;files=sorted(set(files))
    for path in files:assert path.is_file() and not path.is_symlink()
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in files}
    A.mkdir(parents=True,exist_ok=False);dump(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in files:z.write(path,path.relative_to(ROOT).as_posix())
    dump(A/'LOCK.json',dict(study='WM_TRAIN_MECHANISM_NOT_VALIDATION',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),
        checkpoint_identity=plan['checkpoint'],checkpoint_weights_included=False,old_seals_preserved=True,decision=g['decision']))
    verify()

if __name__=='__main__':main()
