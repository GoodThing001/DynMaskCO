"""Seal the completed collection and negative admission decision without reruns."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
O=E/'results/static_delivery/profit_preference_collection_20261022'
L=O/'remote/collect01';F=L/'outputs/collection';V=L/'audit01/outputs'
PLAN=E/'configs/static_delivery/profit_preference_collection_execution_v1.json'
A=E/'results/static_delivery/algorithm_mechanism_archives/maskco_mask20_preference_collection_v1'
DOC=E/'docs/static_delivery_research_20261021/mask20真实净效益偏好采集_v1.md'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False)


def verify():
    lock=read(A/'LOCK.json');m=read(A/'MANIFEST.json')
    assert sha(A/'archive.zip')==lock['archive_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'archive.zip') as z:
        assert set(z.namelist())==set(m)
        for name,h in m.items():assert hashlib.sha256(z.read(name)).hexdigest()==h,name
    print(json.dumps(dict(status='SEALED_STOP_COLLECTION_V1',files=len(m),lock_sha256=sha(A/'LOCK.json'))))


def finish():
    assert (L/'run.exit').read_text().strip()=='0' and (L/'audit01/audit.exit').read_text().strip()=='0'
    p=read(PLAN);r=read(F/'completion.json');v=read(V/'verification.json')
    assert r['attempts']==r['valid_candidates']==r['completed_reconstructions']==208
    assert r['forwards']==26 and r['training_updates']==r['trajectory_search_calls']==0
    assert v['status']=='PASS_READBACK_AUDIT' and not v['data_admitted']
    assert v['route_requests_combined']<=1100000 and v['original3600s_deadline_respected']
    assert read(L/'preflight_tests.json')['tests']==17
    for name,h in p['source_sha256'].items():assert sha(E/name)==h,name
    assert sha(E/'tools/verify_preference_collection.py')==read(L/'audit_started.json')['source_sha256']
    for root,manifest in ((L,read(L/'output_manifest.json')),(L/'audit01',read(L/'audit01/output_manifest.json'))):
        for name,h in manifest.items():assert sha(root/name)==h,name
    contexts=[read(F/f'context_{i:02d}.json') for i in range(26)]
    crows=[];drows=[]
    for case,x in v['cases'].items():
        crows.append(f"| {case} | {x['contexts']} | {x['effective_contexts']} | {x['near10_contexts']} | {x['strict_accuracy_context_macro']*100:.2f}% | {x['tie_rate_context_macro']*100:.2f}% | {x['duplicate_rate_context_macro']*100:.2f}% | {x['collision_excluded_pairs']} |")
        u=x['context_median_abs_delta_U'];s=x['context_median_preferred_score_margin']
        drows.append(f"| {case} | {u['n']} | {u['median']:.6f} | [{u['min']:.6f}, {u['max']:.6f}] | {s['median']:.9f} | [{s['min']:.9f}, {s['max']:.9f}] |")
    forward=sum(x['forward_s'] for x in contexts);features=sum(x['feature_s'] for x in contexts)
    repairs=sum(y['elapsed_s'] for x in contexts for y in x['candidates'])
    starts=read(L/'started.json');duplicates=208-v['total_unique_context_candidates']
    text=f'''# mask20真实净效益偏好数据采集v1

**采集完成，数据准入未通过，状态STOP_COLLECTION_V1。** 主进程退出0，208次重建全部完成并通过硬约束及独立金额审计，26次模型前向；没有训练、性能搜索矩阵、自动重试或候选补齐。两项准入条件均按最终可学习配对计数。

## 准入与冻结模型诊断

| 原实例 | 登记上下文 | 有合法配对 | 合法且两候选距本池最好≤10U | 排序准确率 | 平局率 | 重复率 | 碰撞排除对数 |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(crows)}

每例要求至少6个合法配对上下文，rc101为5/6；近优覆盖要求合计至少8个上下文，实际为3/8。其余三例的合法上下文数量达标，仍不能抵消这两项缺口。近优严格指同一已观察池最好收益的10U范围，不是全局最优界。

rc101原CE步335（上下文6）8次重建仅产生3种不同完整路线，车辆数分别38、39、42；同K配对为0。六种生成臂产生同一38车解，其余两个不同解各自车辆数不同。它们均为完整可行解，按登记规则不能用跨K对照补足门槛。

冻结模型先在上下文内计算合法配对准确率，再在原实例内平均，最后对四实例宏平均为**{v['strict_accuracy_instance_macro']*100:.4f}%**，平局率**{v['tie_rate_instance_macro']*100:.2f}%**。r201为40.68%，保留该结果。平局阈值在运行前固定为分数差绝对值≤1e-9，没有据此调整采样温度或损失系数。

数据共有194个去重“上下文×重建”，14/208次重复（{duplicates/208*100:.4f}%）；137对最终可学习配对分布于25个有效上下文，不能把137当作独立统计样本。排除了2对对称能量碰撞；全部无效、重复与排除候选均保留原记录，没有从源文件删除。

下表先对每个上下文的合法配对取中位数，再在实例内报告这些中位数的中位数与范围。ΔU取绝对值，分数差按真实U胜者减败者定向；负分数差表示冻结模型排反。分数是兼容能量，无U量纲。

| 原实例 | 有效上下文数 | 上下文ΔU中位数的中位数/U | 上下文中位数范围/U | 定向分数差中位数 | 分数差中位数范围 |
|---|---:|---:|---:|---:|---:|
{chr(10).join(drows)}

逐上下文完整分布和逐配对原值分别在`audit01/outputs/context_summary.csv`与`learnable_pairs_not_admitted.json`。逐候选U、货损、距离费、制冷费、车辆数及计数见`candidate_summary.csv`。这些是训练集数据质量和冻结模型诊断，没有显著性或泛化结论。

## 已执行方法与范围

上下文固定来自既有1440步CE流的索引2/74/140/188，逐例6/7/6/7次；使用原升级教师路线，没有使用四标签替换后的标签。26份输入与标签均与原CE定义逐元素重建核对。

每上下文8次独立修复：固定热图top8一次、温度1的Gumbel位置采样六次、距离top8一次。Gumbel使用PCG64与SeedSequence `[1000, 上下文索引, 采样臂1—6, 插入步0—19, 客户ID]`；容量筛选、top8无放回、平分次序、singleton和精确遗憾2修复均在运行前登记。每臂缓存独立，不反馈更新源路线；没有WM、ALNS、刷新、D/F或网络更新。

唯一检查点为原升级1440步maskco_base：`{p['checkpoint']['path']}`；weights SHA256为`{p['checkpoint']['sha256']['weights.npz']}`。highest推理精度，第一份前向包含JIT，不做额外预热。所有候选排序诊断复用本次保存的26份logit。

仅fold0/train四例、main_Product1、最低品质0.8、名义价格。范围策略只给出推理和修复原语所需权限；初始化、训练与完整搜索入口在worker中禁止调用。修复原语所需的search权限不表示启用在线搜索框架。

## 计时、计数与资源

| 项目 | 实测 | 登记上限 |
|---|---:|---:|
| 重建尝试/完整/有效 | 208 / 208 / 208 | 208 |
| 模型前向 | 26 | 26 |
| 每修复最大精确候选请求 | {v['max_exact_candidate_requests']} | 4096 |
| 全部精确候选请求 | {r['requests']['total_exact_candidate_requests']} | 每次分别受限 |
| 主采集路线请求（含缓存命中和审计） | {v['route_requests_main']} | 1100000总额 |
| 独立读回路线审计请求 | {v['route_requests_readback_audit']} | 纳入同一总额 |
| 合并路线请求 | {v['route_requests_combined']} | 1100000 |
| 每修复最大时间/秒 | {v['max_repair_s']:.6f} | 10 |
| 主采集总实测/秒 | {r['requests']['elapsed_s']:.6f} | 3600 |
| 独立读回审计/秒 | {v['verification_s']:.6f} | 原3600秒剩余额度 |

主采集的缓存命中{r['requests']['cache_hits']}、miss {r['requests']['cache_misses']}；独立无缓存路线重算{r['requests']['completed_raw_routes']}。精确候选请求包含插入位置、singleton及终态完整评价；旧路线基准及独立审计另计入全局请求，没有用终态数量替代内部工作量。

主采集内部：检查点加载{r['checkpoint_load_s']:.6f}秒；共享特征{features:.6f}秒；同步前向与传输{forward:.6f}秒（首次含JIT {contexts[0]['forward_s']:.6f}秒）；208次修复及其接受前审计合计{repairs:.6f}秒。其余为导入、源审计、筛选和导出。共享特征/前向计入总3600秒，单次修复从清缓存到独立审计完成计入10秒；数据导出计入总额。

实际使用5090物理卡{starts['gpu'][0]}，UUID `{starts['gpu'][2]}`，逻辑CPU{starts['cpu']}、线程1。启动两次快照核查GPU与CPU；仅排除明确识别的系统桌面服务，未停止其他研究任务。读回审计使用单CPU{read(L/'audit_started.json')['cpu']}、无GPU；与主采集分开计时。两阶段均在原启动后的3600秒保护内完成。资源、依赖版本及实际启动脚本保存在remote/collect01。

## 核验与封存

17项实际payload数据无关测试通过，实例/权重读取均为0。新数据核验包括：208份完整路线覆盖、容量、时窗、连续等待、品质与回仓；冻结净效益及成本分解独立重算；26份实际可见输入和原CE标签重建；{v['shortlist_replay_queries']}次已记录位置采样重放；终态计数与每次截止一致；按最终可学习配对重新计算全部准入及排序诊断。

读回只使用已有路线和日志，不产生新候选、不调用模型。17,126次读回审计请求已计入582,886总请求。原主运行与负准入原件保持不变；每件结果SHA通过。追加独立封存为`maskco_mask20_preference_collection_v1`，旧v0—v3、方法准备及所有STOP材料均保留。

## 决定与局限

**结束本次采集方案，不追加采集、补救训练、参数或种子。** 没有生成“已获准训练”的输入安排。现有CE、骨干、mask20、优化器及在线搜索保持原配方；本轮不是偏好损失训练效果检验，也不能从未准入推出所有偏好学习无效。

样本仅为已见训练实例与单个冻结检查点；同池组合及同实例上下文相关。对称表示不能学习被排除的碰撞偏好；同K筛选也不监督跨车辆数偏好。所有几何已有历史开发可见性。本轮没有验证或泛化证据。

基础谱系fold0验证预算仍12/12，新增0；validation、正式101—110和outer-test关闭。四标签替换、热图刷新、WM、m1维持STOP，GVNS不追加迭代；周期监控暂停，未提交或推送。

## 文件与复查

登记：`configs/static_delivery/profit_preference_collection_execution_v1.json`；范围：`profit_preference_collection_access_v1.json`；主原件：`results/static_delivery/profit_preference_collection_20261022/remote/collect01/outputs/collection/`；独立汇总：同目录上两级`audit01/outputs/`。

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finish_preference_collection.py --verify
```

该命令只检查封存ZIP逐件SHA，不运行采集、训练或搜索。数据无关测试白名单为`test_preference_collection`；实际17项通过记录在`remote/collect01/preflight_tests.log`。
'''
    (O/'RESULTS.md').write_text(text,encoding='utf-8');DOC.write_text(text,encoding='utf-8')
    save(O/'decision.json',dict(status='STOP_COLLECTION_V1',complete=True,data_admitted=False,
        failures=dict(rc101_effective_contexts='5 < 6',near10_contexts='3 < 8'),
        training_authorized=False,additional_collection=False,new_validation=0,parent_used=12,
        original_run_exit=0,readback_audit_exit=0,route_requests_combined=v['route_requests_combined']))
    save(O/'final_delivery.json',dict(status='COMPLETE_COLLECTION_NEGATIVE_ADMISSION_SEALED',
        contexts=26,completed_reconstructions=208,model_forwards=26,learnable_pairs=137,effective_contexts=25,
        ranking_accuracy_instance_macro=v['strict_accuracy_instance_macro'],tie_rate=v['tie_rate_instance_macro'],
        independent_readback='PASS',new_validation=0,training_updates=0,performance_searches=0,
        next='STOP; no added collection or training'))
    note='> mask20真实净效益偏好采集v1完成并STOP：208次有效重建、26次前向，数据准入未通过（rc101合法上下文5<6，近优上下文3<8）。独立审计通过，含读回共582886次路线请求；未训练或运行性能矩阵。结果：results/static_delivery/profit_preference_collection_20261022/RESULTS.md。基础验证12/12、正式测试与监控关闭。\n\n'
    for path in (E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md'):
        path.write_text(note+path.read_text(encoding='utf-8'),encoding='utf-8')
    files=[q for q in O.rglob('*') if q.is_file()]
    files += [PLAN,PLAN.with_suffix('.sha256'),E/p['policy'],DOC,E/p['teachers']]
    files += [E/n for n in p['source_sha256']]
    files += [E/'tools/preference_collection_study.py',E/'tools/verify_preference_collection.py',E/'tools/finish_preference_collection.py',
        E/'configs/static_delivery/profit_preference_collection_contexts_draft_v1.json']
    manifest={q.relative_to(E).as_posix():sha(q) for q in sorted(set(files))}
    A.mkdir(parents=True,exist_ok=False);save(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'archive.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(E/name,name)
    save(A/'LOCK.json',dict(status='STOP_COLLECTION_V1_DATA_NOT_ADMITTED',files=len(manifest),
        archive_sha256=sha(A/'archive.zip'),manifest_sha256=sha(A/'MANIFEST.json')))
    verify()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    verify() if args.verify else finish()
