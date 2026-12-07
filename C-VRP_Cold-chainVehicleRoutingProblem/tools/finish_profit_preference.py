"""Report and seal the preparation artifacts, without rerunning any study."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
O=E/'results/static_delivery/profit_preference_preparation_20261022'
L=O/'remote/prep01'
A=E/'results/static_delivery/algorithm_mechanism_archives/maskco_profit_preference_preparation_v1'
DOC=E/'docs/static_delivery_research_20261021/真实净效益偏好学习_方法准备_v1.md'


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)


def verify():
    lock=read(A/'LOCK.json');assert sha(A/'archive.zip')==lock['archive_sha256']
    m=read(A/'MANIFEST.json');assert sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'archive.zip') as z:
        assert set(z.namelist())==set(m)
        for n,h in m.items():
            digest=hashlib.sha256()
            with z.open(n) as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
            assert digest.hexdigest()==h,n
    receipt=read(L/'download_verification.json')
    with zipfile.ZipFile(L/'preparation_outputs.zip') as z:
        for name,h in receipt['files'].items():
            if not name.startswith('outputs/'):continue
            digest=hashlib.sha256()
            with z.open(name) as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
            assert digest.hexdigest()==h,name
    print(json.dumps(dict(status='VERIFIED_PREPARATION_ARCHIVE',files=len(m),lock_sha256=sha(A/'LOCK.json'))))


def finish():
    assert (L/'exit_code.txt').read_text().strip()=='0'
    assert (L/'outputs/final_tests_exit_code.txt').read_text().strip()=='0'
    assert 'Ran 14 tests' in (L/'outputs/final_tests.log').read_text()
    assert (L/'outputs/derived_summary_exit_code.txt').read_text().strip()=='0'
    inv=read(L/'outputs/inventory.json');x=read(L/'outputs/pair_analysis_v2.json')
    assert inv['training_updates']==inv['search_calls']==inv['neural_forwards']==0
    assert x['training_updates']==x['neural_model_forwards']==x['search_calls']==0
    counts=inv['pair_statistics'];g=x['eligible']['gap_U']
    case_rows='\n'.join(f"| {c} | {r['reconstructed']['pairs']} | {r['eligible']['pairs']} | {r['eligible']['contexts']} | {r['nonshuffled']['pairs']} |" for c,r in x['per_case'].items())
    collision=x['genuine_symmetric_collision']['pairs']
    text=f'''# 真实净效益偏好学习：准备结果v1

状态：**PREPARED / MASK20_DATA_REQUIRED / NOT_TRAINED**。最小原型已实现，已有mask10数据可用于离线配对诊断；下一次建议只审查有上限的mask20配对采集。训练和采集草案均未启用。

## 已有证据

5090主机、逻辑CPU{read(L/'started.json')['cpu']}、线程1、CPU后端完成216份已存训练记录盘点。没有使用GPU、加载网络权重或构造新初解，没有训练、模型前向或路由搜索。源只含fold0/train四例、主品质0.8和名义价格。

| 数据项 | 数量 |
|---|---:|
| 原m1直接同状态探针 | 64组，8份文件 |
| 精确匹配上下文 | {inv['contexts']} |
| 本轮独立重算的去重完整路线 | {inv['unique_saved_routes_audited']} |
| 去重“上下文×完整候选” | {inv['unique_context_completions']} |
| 其中重复出现次数 | {x['duplicate_context_completion_occurrences']} |
| 两个重建候选之间的非零差配对 | {x['reconstructed_nonzero']['pairs']} |
| 同K、无表示碰撞的上述配对 | {x['eligible']['pairs']}，覆盖{x['eligible']['contexts']}个上下文 |
| 跨上下文再次去重后的有效完整路线对 | {x['unique_full_route_pairs_across_contexts']['eligible']} |
| 保守排除所有含打乱来源后 | {x['eligible_without_shuffled_provenance']['pairs']}对，覆盖{x['eligible_without_shuffled_provenance']['contexts']}个上下文 |
| 两候选均在本池最好1U以内的有效配对 | {x['eligible_near_observed_pool_best_1U']['pairs']} |
| 原始mask20上下文/有效配对 | {inv['mask_sizes'].get('20',0)} / {x['eligible_mask20_pairs']} |

这些上下文来自同一小组实例及重复搜索，不能按独立样本量解释。当前解锚点仅作单独统计，不混入“双重建候选”主计数。所有配对不跨实例、状态或条件；实际保留边也必须相同。全部非零差配对（包括锚点）的差值分布见inventory.json，双重建及有效集合分布见pair_analysis.json。

| 原实例 | 双重建非零配对 | 有效同K配对 | 有效上下文 | 不含打乱来源的有效配对 |
|---|---:|---:|---:|---:|
{case_rows}

有效配对绝对ΔU最小{g['min']:.9g}、中位{g['median']:.9g}、均值{g['mean']:.9g}、最大{g['max']:.9g} U。{x['eligible_U_prefers_longer_distance']}对的U偏好方向与“更短距离”相反，因此监督并非只有距离优劣。只在已观察候选池内描述困难程度，没有最优上界。

真实双重建非零差配对中发现{collision}对当前对称能量不可区分的候选；所有完整配对（含锚点）中为{counts.get('symmetric_energy_nonzero_collisions',0)}对。实际例子保留在actual_pair_examples_v2.json；表示判定使用完整标签系数直接比较，不用随机合成路线当证据。碰撞不能靠本损失的训练消除，不进入拟议可学习配对。未碰撞也不代表当前权重已正确排序。

39对碰撞全部属于当前解锚点与重建结果的比较，跨上下文去重后为{x['unique_full_route_pairs_across_contexts']['all_symmetric_collisions']}组完整路线对；不能据此声称58对“双重建”监督本身发生碰撞。实际r201上下文23617的两候选距离、制冷费、车辆数相同，但品质损失相差5.253111736U，热图标签相同；这是本表示对部分真实目标差异的可核查限制。

## 方法与测试

完整候选评分采用现有热图的100客户行平均兼容能量；同车辆数配对控制边数偏置，偏好方向由冻结总净效益确定。唯一候选损失为原CE+成对logistic，系数1；对照保留原CE。不增加网络头、骨干、掩码分布、优化器或搜索机制。

14项显式数学/门禁/接口测试通过；另对{len(x['interface_smoke'])}组实际配对完成共享可见输入相等、有限损失与非零原始logit梯度检查。自动微分对象为损失的logit数组，没有网络反向训练或优化器更新。独立路线重算覆盖客户、容量、时窗、连续等待、品质、回仓和金额；47,101条原路线审计不是新的搜索。

原始研究已查证RankNet、Christiano等的偏好模型及Pan等ICML2025组合优化PO。相关思想已有；本项目只是同状态、冻结U、热图能量的拟议适配，尚无创新或性能结论。来源、公式位置和阅读范围见literature_sources.json及方法文档。

## 下一次决定

目前不足的是**原始mask20上下文下的多样完整重建**，不是简单缺少mask10记录。先审查26个既定mask20上下文、每个最多8候选的单次采集草案：最多208次修复、26次模型前向、110万路线评价请求、单CPU+一张GPU、3600秒，禁止反馈搜索或追加采集。上下文直接取已有1440步CE流中四条主条件标签的6/7/6/7次曝光，不按收益挑选。数据覆盖准入失败即停。

采集达标后才申请两臂1440步训练：逐步输入、CE标签与随机流完全相同，候选仅在至多26个原登记步用同一次前向的logit增加偏好项，没有额外样本曝光或网络前向。最终权重一次比较。唯一主要指标为四例×两开发种子严格60秒的平均配对ΔU；拟议保留门槛>1U且至少3/4实例为正。每臂训练2400秒上限、完整研究7200秒上限；不自动实施。

## 局限与权限

所有数据是已见训练实例，多次轨迹高度相关。当前能量无向，实际碰撞可见；同K配对也不监督跨车辆数偏好。尚未测当前网络的偏好准确率，也没有训练收益或泛化证据。所有几何已有历史开发可见性。

maskco_base折0验证预算仍12/12，本轮新增0。后续验证须另行解决预算与分析计划，不能改名重置。四标签替换、热图刷新、WM、m1继续STOP；GVNS不追加性能迭代。validation、正式101—110、outer-test、周期监控、提交和推送均关闭。

## 复查

原型：scripts/static_profit/profit_preference.py；白名单：scripts/tests/test_profit_preference.py。

```powershell
$env:JAX_PLATFORMS='cpu'
$env:PYTHONPATH='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit;C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests'
python -B -m unittest test_profit_preference
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finish_profit_preference.py --verify
```

需要重算已保存路线时，可在独立目录执行prepare_profit_preference.py的--catalog/--out命令；它只读取登记源、重算旧路线，不构造初解或搜索。实际运行的CPU后端和依赖版本在remote/prep01/resource_snapshot.json；计时在inventory.json、pair_analysis.json及pair_analysis_v2.json。主盘点{inv['elapsed_s']:.3f}秒；派生汇总分别记录，不混成求解速度。逐配对pairs.csv、成本和来源completions.csv、完整上下文contexts.json及下载SHA均保留在remote/prep01/。
'''
    (O/'RESULTS.md').write_text(text,encoding='utf-8')
    note='> 真实净效益偏好学习方法准备v1完成：216份既有记录盘点，14项数学/门禁测试通过；原型已实现，mask20配对数据仍缺，采集与训练均为未启用草案。结果：results/static_delivery/profit_preference_preparation_20261022/RESULTS.md。基础验证12/12，validation/正式测试及监控关闭，既有STOP不变。\n\n'
    for p in (E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md'):
        old=p.read_text(encoding='utf-8');p.write_text(note+old,encoding='utf-8')
    save(O/'decision.json',dict(status='PREPARED_MASK20_DATA_REQUIRED_NOT_TRAINED',eligible_pairs=x['eligible'],
        mask20_pairs=0,next_action='review bounded mask20 collection draft; not authorized',new_validation=0,parent_used=12,
        trained=False,searched=False,generalization_evidence=False,neural_preference_accuracy_measured=False))
    files=list(O.glob('*.json'))+[O/'RESULTS.md',DOC]
    files += [p for p in L.glob('*') if p.is_file() and p.suffix in ('.zip','.json','.sh','.log','.txt')]
    files += list((L/'outputs').glob('*.log'))+list((L/'outputs').glob('*exit_code.txt'))
    files += [L/'outputs/inventory.json',L/'outputs/pair_analysis.json',L/'outputs/actual_pair_examples.json',
              L/'outputs/pair_analysis_v2.json',L/'outputs/actual_pair_examples_v2.json']
    files += [E/'scripts/static_profit/profit_preference.py',E/'scripts/tests/test_profit_preference.py',
        E/'tools/prepare_profit_preference.py',E/'tools/profit_preference_preparation.py',E/'tools/summarize_profit_preference.py',E/'tools/finish_profit_preference.py',
        E/'configs/static_delivery/profit_preference_preparation_access_v1.json',E/'configs/static_delivery/profit_preference_next_draft_v1.json',
        E/'configs/static_delivery/profit_preference_collection_contexts_draft_v1.json']
    m={p.relative_to(E).as_posix():sha(p) for p in sorted(set(files))}
    A.mkdir(parents=True,exist_ok=False)
    save(A/'MANIFEST.json',m)
    with zipfile.ZipFile(A/'archive.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in m:z.write(E/name,name)
    save(A/'LOCK.json',dict(status='PREPARATION_ONLY',archive_sha256=sha(A/'archive.zip'),manifest_sha256=sha(A/'MANIFEST.json'),files=len(m)))
    verify()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');a=p.parse_args()
    verify() if a.verify else finish()
