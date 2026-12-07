"""Record the completed signal diagnostic and a disabled paired-teacher draft."""
import csv
import json
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from training_signal_study import E,ROOT,O,A,PLAN,LOCAL_POLICY,REMOTE_POLICY,CASES,L,read,save,sha

def rows(name):
    with (O/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def f(x):return f'{float(x):.6f}'
def table(headers,data):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in data])+'\n'
def main():
    if A.exists():raise ValueError('training signal archive already exists')
    audit=read(O/'signal_audit.json');assert audit['status']=='PASS_64_FROZEN_FORWARDS_INDEPENDENT_METRICS'
    plan=read(PLAN);summary=rows('group_summary.csv');comp=rows('teacher_comparison.csv');delta=rows('search_minus_teacher.csv')
    replacements=[r for r in plan['reference_runs'] if r['method']=='original_alns' and r['seed']==1000]
    assert len(replacements)==4
    for r in delta:assert float(r['net_benefit_U'])>0
    trainplan=E/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/training_plan.json'
    exposure={case:read(trainplan)['teacher_indices'].count(index) for case,index in zip(CASES,plan['selected_teacher_indices'])}
    draft=dict(protocol='MASKCO-TEACHER4-PAIRED-DRAFT-v1',status='DRAFT_NOT_AUTHORIZED',executable=False,
        selected_factor='teacher_route_quality',root_cause_identified=False,
        hypothesis='Replacing only four main/nominal teacher labels by fixed m1 original-ALNS seed1000 routes improves final1440-step paired train-search mean U by >1 and at least3/4 case means.',
        teacher_control=dict(source=plan['teacher_source'],sha256=plan['teacher_source_sha256'],rows=228),
        teacher_candidate=dict(rows=228,replace_only_indices=plan['selected_teacher_indices'],replacements=replacements,
            selection='fixed original_alns seed1000 for all four; no cross-method/seed maximization',other224rows_unchanged=True),
        paired_training=dict(from_scratch=True,models=2,steps_each=1440,total_optimizer_updates=2880,
            model='maskco_base/maskco_256',initialization_seed=1000,train_matmul_precision='default',
            learning_rate=1e-4,weight_decay=1e-4,clip_global_norm=1,optimizer='AdamW',mask_customers=20,
            row_weights='all customer rows1, depot0',loss='original symmetric teacher-neighbor cross entropy',
            original_sample_schedule=trainplan.relative_to(E).as_posix(),schedule_sha256=sha(trainplan),
            exact_same_1440_sample_indices=True,mask_rng='np.random.default_rng(1000), choice(1..100,20,replace=False) per step',
            checkpoint_selection='only final step1440, no intermediate checkpoint selection',
            expected_epochs=1440/228,replaced_record_visits=exposure),
        diagnostic=dict(frozen_forward_calls_after_training=128,definition='same registered64 masks for each final checkpoint; not checkpoint selection'),
        proposed_train_search=dict(cases=CASES,seeds=[1000,1001],models=2,cells=16,seconds_each=60,
            total_solve_cap_s=960,recipe='same current base remove10/top8/vectorized exact regret2/strict best-only/compiled highest; no extra fallback',
            endpoints=[1,10,60],common_initial=True,independent_caches=True,accept_only_predeadline_audited=True),
        compute=dict(gpu='one idle5090',cpu='one logical CPU, threads1',training_cap_s_each=1800,
            total_training_cap_s=3600,total_job_cap_s=5400,automatic_retries=0),
        gates=dict(integrity_required=True,mean_paired_train_U_delta_greater_than=1,positive_case_means_at_least=3,
            failure_or_gate_miss='STOP without additional seeds, lengths or label choices',on_pass='train mechanism candidate only; no validation admission'),
        authorization_required=['full original228-row fold0/train teacher access for the two matched training runs; current scope only four raw tasks',
                                'one paired training and the16 train-search cells; this draft is not execution permission'],
        validation_budget_parent='maskco_base',fold0_validation_used=12,fold0_validation_remaining=0,
        new_validation=0,validation_open=False,formal_test_open=False,formal_seeds=[],
        historical_visibility='four cases and all current geometries have development visibility; no unseen/generalization claim',
        scope_limit='only four of228 labels change; negative result does not exclude broader teacher improvements',
        changes_to_frozen_protocol=False,WM='STOP',m1='STOP',refresh5='STOP',GVNS='ENGINEERING_CANDIDATE_NO_PERFORMANCE_ITERATION',monitor='PAUSED')
    draftpath=E/'configs/static_delivery/training_signal_next_teacher_draft_v1.json';save(draftpath,draft)
    save(O/'decision.json',dict(selected_factor='teacher_route_quality',status='PLAN_ONLY_NOT_EXECUTED',
        rationale='All16 fixed reference routes beat the corresponding teacher in true U; loss shares are not gradient evidence, nested mask comparison is nearly unchanged.',
        root_cause_identified=False,other_training_changes_selected=[],teacher_replacements=replacements,
        current_forward_calls=64,current_training_updates=0,current_searches=0,new_validation=0,parent_used=12,
        next_plan=draftpath.relative_to(E).as_posix(),next_plan_status='DRAFT_NOT_AUTHORIZED'))
    S={(int(r['mask']),r['group']):r for r in summary if r['case']=='ALL'}
    text=['# MASKCO训练信号诊断v1\n',
        '本轮完成64次固定权重前向，未训练、未构造初解、未进行路线搜索。下一轮仅建议检验教师路线质量，具体配对训练方案为未启用草案。现有观察不能因果定位主导训练瓶颈，也没有证明替换教师后模型会提高净效益。\n',
        '## 教师质量\n',
        '使用dev09升级教师中fold0/train四例的main_Product1、最低品质0.8、名义价格记录，正是1440步基础检查点的对应训练标签。固定参照为m1原ALNS与基础MASKCO的开发搜索种子1000/1001、严格60秒记录，全部保留，不跨实验或种子选最好值。\n']
    data=[]
    for case in CASES:
        t=next(r for r in comp if r['case']==case and r['method']=='upgraded_teacher')
        avg=lambda method:statistics.mean(float(r['net_benefit_U']) for r in delta if r['case']==case and r['method']==method)
        data.append([case,f(t['net_benefit_U']),f(avg('original_alns')),f(avg('base_maskco'))])
    text.append(table(['实例','教师净效益U','ALNS平均ΔU','MASKCO平均ΔU'],data))
    text.append('16份固定搜索记录均高于对应教师，差值范围'+f(min(float(r['net_benefit_U']) for r in delta))+'—'+f(max(float(r['net_benefit_U']) for r in delta))+' U。教师是既有可行监督标签，不是最优上界。\n')
    data=[]
    for case in CASES:
        for method in ('upgraded_teacher','original_alns','base_maskco'):
            rr=[r for r in comp if r['case']==case and r['method']==method]
            data.append([case,method]+[f(statistics.mean(float(r[k]) for r in rr)) for k in ('net_benefit_U','quality_loss_value_U','distance_km','distance_cost_U','refrigeration_cost_U','used_vehicles')])
    text.append(table(['实例','方法','净效益U','品质价值损失U','距离km','距离费U','制冷费U','车辆数'],data))
    text.append('货损口径为冻结模型的品质价值损失，未解释为实物质量损失。两方法表中取两种子的算术均值；逐种子原金额及分解见teacher_comparison.csv，搜索减教师的分量差见search_minus_teacher.csv。同目标独立重算20份路线的覆盖、容量、连续等待、时窗、完成品质、回仓和金额，原记录比较容差1e-6、独立分量容差1e-7。\n')
    text.append('## 64次前向的监督信号\n')
    text.append('每例使用default_rng(42000＋实例序号)固定抽取8组20客户遮蔽；每组前10名构成嵌套mask10。四例×8组×两种遮蔽，共64次，全部在同一cuda后端、同一既有1440步权重执行，无额外预热前向。模型只接收features/adjacency/timestep；完整教师邻接只作为标签，服务时刻不进入输入。\n')
    text.append('行分组互斥且覆盖100名客户：masked为被移除客户；visible_boundary为未移除且教师邻接中至少一名邻居被移除的客户；visible_internal为其余客户。仓库行权重0，全部客户行权重1。CE逐行按冻结训练表达式计算；类别贡献＝该类加权CE之和/100，占比＝类别贡献/总损失。召回@k为真实不同教师邻居落在logits前k名的比例，包含仓库邻居，按列编号稳定处理平分。\n')
    data=[]
    for mask in (20,10):
        for group in ('masked','visible_boundary','visible_internal'):
            r=S[mask,group];data.append([mask,group,f(r['mean_rows']),f(r['mean_ce']),f(r['total_loss_contribution']),f(100*float(r['loss_share'])),f(100*float(r['recall_at2'])),f(100*float(r['recall_at8']))])
    text.append(table(['遮蔽','行类别','平均行数','平均CE','总损失贡献','损失占比%','召回@2 %','召回@8 %'],data))
    total20=float(S[20,'masked']['total_loss']);total10=float(S[10,'masked']['total_loss']);n=audit['nested_summary']
    text.append(f'总客户损失：mask20为{total20:.9f}，mask10为{total10:.9f}，差{total20-total10:+.9f}。共同10名遮蔽客户的配对CE：{n["ce_mask20"]:.6f}→{n["ce_mask10"]:.6f}；召回@2：{100*n["recall2_mask20"]:.4f}%→{100*n["recall2_mask10"]:.4f}%；召回@8：{100*n["recall8_mask20"]:.4f}%→{100*n["recall8_mask10"]:.4f}%。本轮未显示出mask20相对mask10的明显困难增量。\n')
    text.append('逐实例与类别汇总见group_summary.csv；64份前向的总损失、特征及前向耗时见forward_metrics.csv；32组共同10客户配对见nested_common10.csv；全部行CE及原始logits/输入在remote/signal01/outputs/signal保留。类别跨遮蔽时成员会变化，共同10客户配对单独控制这一点。\n')
    text.append('## 训练决策\n')
    text.append('选择教师路线质量作为唯一待检验因素。依据是四例全部16份既有同目标搜索记录均超过其训练标签；新标签的真实净效益改善能够直接核验。内部可见行占mask20总损失61.06%、mask10占78.89%是监督分配事实，单凭标量占比不能认定这些行无用或推断梯度分配失衡，本轮不据此修改损失。嵌套遮蔽差异接近，也不据此调整mask20。\n')
    text.append('最小方案：两臂从相同seed1000初始化，均训练1440步，使用原228条六条件教师序列。候选仅把四例主条件记录索引2/74/140/188替换为m1固定原ALNS seed1000路线；其余224条、骨干、mask20随机流、均匀客户损失、优化器、学习率、default训练精度和样本顺序全部相同。检查点只取最终1440步，无中间选优，不从当前旧权重继续追加训练。\n')
    replacement_gain=statistics.mean(float(r['net_benefit_U']) for r in delta if r['method']=='original_alns' and int(r['seed'])==1000)
    text.append(f'四份拟替换标签的净效益平均提升{replacement_gain:.6f} U。原1440步样本序列中四条记录的出现次数为{exposure}，总等效遍历1440/228＝{1440/228:.6f}次；这是一项范围有限的标签替换，不检验全部228条教师的整体升级。\n')
    text.append('可证伪假设：只提高这四份监督路线的目标质量，在同一1440步配方后可使四例训练搜索平均净效益提高。最小后验对照拟为两份最终检查点各复用本轮64次前向，并进行四例×两种子×两模型的16个严格60秒训练求解单元；共同初解、相同基础搜索、独立缓存及接受前审计。若完整性不通过、平均配对ΔU≤1 U或少于3/4实例均值为正，则停止，不补种子/长度/标签选择。CE仅诊断，不选择业务赢家。\n')
    text.append('计算预算草案：两次训练共2880次优化器更新，每臂最多1800秒；诊断128次前向；16次求解合计960秒；总保护5400秒，单CPU/线程1＋一张空闲5090。草案状态DRAFT_NOT_AUTHORIZED：完整228条配对教师访问、训练和16项求解均须另行授权，本轮没有启用。\n')
    text.append('## 核验与资源\n')
    c=audit['completion'];started=read(L/'started_lf.json')
    text.append(f'8项新增显式白名单测试通过；测试中真实实例、权重和网络前向读取0。64份输入与监督分组离线重建一致，6400名客户行CE及召回独立复算，与冻结float32训练损失相差≤1e-5。下载129份原始输出逐件SHA通过；参数摘要及权重文件SHA前后相同，步数1440→1440，无优化器更新、初解构造或搜索。\n')
    text.append(f'使用物理GPU{started["gpu"]}（UUID {started["uuid"]}），逻辑CPU{started["core"]}，线程1。检查点加载{c["checkpoint_load_s"]:.6f}秒，首次前向含JIT {c["first_forward_includes_JIT_s"]:.6f}秒，64次同步前向合计{c["all_forward_s"]:.6f}秒；不把首次JIT摊销成方法性能。启动资源、依赖版本、原始退出码和执行配置一并保存。\n')
    text.append('本轮复用已有冻结口径及访问工具，只核验所读来源和本次输出，没有再次执行72项冻结文件或全部第三方源码的全量审计。旧v0—v3及各机制封存未修改。\n')
    text.append('## 局限与访问边界\n')
    text.append('四例来自已见训练几何，仅主品质条件、名义价格和一个1440步检查点；固定八组遮蔽不代表总体分布。CE和邻接召回是监督诊断，不是净效益，也不等于搜索插入位置top8召回。损失贡献不等于梯度贡献，未进行梯度或训练因果干预，因此无法把主瓶颈唯一归因于教师、损失分配或掩码。教师替换是基于真实目标的优先实验选择，效果仍待配对训练证伪。\n')
    text.append('历史教师文件是228条的打包产物，本轮按身份提取索引2/74/140/188，未实例化或评价其他记录；检查点同折38例训练来源仅核对元数据，不授予其他原实例访问。现有几何已有开发可见性，范围守卫不撤销历史访问。\n')
    text.append('基础验证预算仍12/12，新增validation0；未来同谱系不能改名退款。validation、outer-test和正式101—110种子关闭，下一轮草案不解除预算及方法封存门槛。热图刷新、WM、m1维持STOP；GVNS保留工程候选且不追加性能迭代。周期监控暂停，未提交或推送。\n')
    report='\n'.join(text);(O/'RESULTS.md').write_text(report,encoding='utf-8')
    doc=E/'docs/static_delivery_research_20261021/MASKCO训练信号诊断_v1.md';doc.write_text(report,encoding='utf-8')
    draftdoc=E/'docs/static_delivery_research_20261021/MASKCO四教师配对训练草案_v1.md'
    draftdoc.write_text('# MASKCO四教师配对训练草案v1\n\n状态：DRAFT_NOT_AUTHORIZED。\n\n'+report[report.index('## 训练决策'):report.index('## 核验与资源')]+'\n完整机器可读规格：configs/static_delivery/training_signal_next_teacher_draft_v1.json。基础验证12/12、validation及正式测试关闭；本草案不修改冻结协议、不重置预算、不授权执行。\n',encoding='utf-8')
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    snapshots=O/'entry_before_completion';snapshots.mkdir()
    for i,p in enumerate(entries):(snapshots/f'{i}_{p.name}').write_bytes(p.read_bytes())
    banner='> MASKCO训练信号诊断完成：64次冻结前向、20份既有路线复核；优先项为四份教师标签的配对替换，下一轮仅DRAFT、未授权执行。结果：results/static_delivery/training_signal_20261022/RESULTS.md。训练/搜索新增0，基础验证12/12，验证与正式测试关闭；热图刷新/WM/m1 STOP，GVNS保留工程候选，监控暂停。\n\n'
    for p in entries[:3]:p.write_text(banner+p.read_text(encoding='utf-8'),encoding='utf-8')
    ledger=read(entries[3]);ledger['maskco_training_signal_v1']=dict(status='COMPLETE_DIAGNOSTIC_ONLY',forward_calls=64,new_training=0,new_searches=0,new_validation=0,
        parent='maskco_base',parent_used=12,decision='teacher_route_quality_draft_only',next_execution_authorized=False,
        result='results/static_delivery/training_signal_20261022/RESULTS.md')
    entries[3].write_text(json.dumps(ledger,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    paths=[p for p in O.rglob('*') if p.is_file()]+entries+[doc,draftdoc,draftpath,Path(__file__),E/'tools/training_signal_study.py',PLAN,PLAN.with_suffix('.sha256'),LOCAL_POLICY,REMOTE_POLICY]
    paths += [E/n for n in plan['source_sha256']]
    A.mkdir(parents=True,exist_ok=False);manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(paths))};save(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
    save(A/'LOCK.json',dict(protocol='MASKCO-TRAINING-SIGNAL-v1',files=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),status='COMPLETE_DIAGNOSTIC_ONLY'))
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(manifest)
        for name,h in manifest.items():assert __import__('hashlib').sha256(z.read(name)).hexdigest()==h,name
    print(json.dumps(dict(status='SEALED_TRAINING_SIGNAL',members=len(manifest),lock_sha256=sha(A/'LOCK.json'),decision='teacher_route_quality_DRAFT_ONLY')))
if __name__=='__main__':main()
