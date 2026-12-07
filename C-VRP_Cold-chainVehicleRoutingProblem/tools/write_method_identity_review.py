"""Static evidence, specifications and INACTIVE design; no experimental execution."""
import ast
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/method_identity_design_20261021'
D=E/'docs/static_delivery_research_20261021'
PAPER='https://proceedings.iclr.cc/paper_files/paper/2026/file/d85816bf41e54d9b0847e02249f4fcc6-Paper-Conference.pdf'
GERAD='https://www.gerad.ca/papers/G-2003-46.pdf'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def dump(p,r):p.write_text(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def write(name,s):
    path=D/name
    if path.exists():raise ValueError('review already exists; append new version')
    path.write_text(s,encoding='utf-8')
def ref(relative,needle):
    path=ROOT/relative;lines=path.read_text(encoding='utf-8').splitlines()
    index=next(i+1 for i,line in enumerate(lines) if needle in line)
    return f'[{relative}:{index}]({path.as_posix()}:{index})'
def ext(name,needle):return ref('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+name,needle)
def author(name,needle):return ref('MASKCO_code/'+name,needle)


def main():
    source=read(O/'sources/receipt.json');commit=source['author_commit']
    full=read(O/'sources/full_author_local_identity.json');differences=[r['path'] for r in full if not r['bytes_equal']]
    budgetpath=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    budget=read(budgetpath)
    # AST inventory only: never import a test fixture or solve an original instance.
    inventory=[];definitions=[]
    for root in (E/'scripts/static_profit',E/'scripts/tests'):
        for p in sorted(root.glob('*.py')):
            tree=ast.parse(p.read_text(encoding='utf-8'))
            for n in ast.walk(tree):
                if isinstance(n,(ast.FunctionDef,ast.ClassDef)):
                    definitions.append(dict(path=p.relative_to(E).as_posix(),symbol=n.name,line=n.lineno,end_line=n.end_lineno))
                if isinstance(n,ast.Call):
                    text=ast.unparse(n.func)
                    if any(s in text for s in ('ProfitTask','load_teacher','load_checkpoint','warmup','discover','read_text','read_bytes')):
                        inventory.append(dict(path=p.relative_to(E).as_posix(),line=n.lineno,call=ast.unparse(n)[:800]))
    dump(O/'access_inventory.json',inventory);dump(O/'source_locations.json',definitions)
    rows=[
      ('骨干与条件上下文','原机制已保留','保留作者CVRPModel的encode→带timestep和邻接偏置decode、对称内积头。层数16/6；“完整”仅指扩展的非smoke层数，不等于原论文全部配置。',author('models/CVRPModel.py','class CVRPModel(')+'；'+ext('profit_neural.py','self.backbone = CVRPModel')),
      ('宽度/归一化/计算实现','工程简化','当前256维、qk_norm默认False、FP32 portable_attention；作者CVRP100脚本选512维/qk_norm/Muon。改变并非冷链必需，不能称原作者同配方。',author('cvrp_scripts/train/cvrp100.sh','qk_norm_base_dim512')+'；'+author('models/CVRPModel.py',"case 'qk_norm_base_dim512'")+'；'+ext('profit_neural.py','def portable_attention')),
      ('训练标签身份','冷链任务必要适配','由当前净效益教师替代距离CVRP参考路线；现用VNS短预算后ALNS单调提升，未证明最优。沿用给定参考路线重建，不是无监督真实利润标签。具体短预算是开发选择。',ext('teacher_upgrade.py','result=alns_search')+'；'+ext('training_data.py','def load_teachers')+'；'+ext('run.py',"metadata = dict(task=")),
      ('客户行损失','原机制已保留','CVRP作者代码使用对称邻接的log-softmax损失、忽略仓库行；当前对每行目标归一化、客户行平均CE。一般节点度2时等价；单客户往返多重边归一化需注意。不可把论文通式BCE直接当成发布CVRP代码。',author('training/train_cvrp.py','return - (logits[:, 1:]')+'；'+ext('profit_neural.py',"ce = -(batch['targets']")+'；'+ext('profit_core.py','denominator = targets.sum')),
      ('训练掩码分布','工程简化','作者数据加载器先均匀采t，训练器按t独立Bernoulli保留路线序列位置对应的边。当前每步固定删20个客户及所有相邻原边；不是作者的全范围边掩码。',author('data/CVRPDataloader.py','timestep = generator.uniform')+'；'+author('training/train_cvrp.py','mask = jax.random.bernoulli')+'；'+ext('run.py','size=20,replace=False')),
      ('timestep含义','原机制已保留','当前传入实际保留客户边计数比例，而不是训练步号；作者也从当前邻接完成度估计t。保留了完成度条件，但训练/推理分布不相同。',author('decoding/cvrp.py','timestep = (neighbors >= 0)')+'；'+ext('profit_core.py','timestep = adjacency[1:].sum')),
      ('物理/经济输入','冷链任务必要适配','原3通道坐标/需求扩为16通道，基础版启用前11通道并含窗口、品质/价格/制冷条件和可见标志。F新增上下文未启用，D保持候选；派生输入不含隐藏教师服务时刻。',ext('profit_core.py','def partial_batch')+'；'+ext('profit_core.py','features[i,:11]')),
      ('训练规模/优化/增强','工程简化','当前fold0为38原例×6条件=228教师样本，1440单样本更新约6.316遍历；固定AdamW1e-4、clip1，无作者坐标增强/大batch/Muon日程。不能按更新次数称与作者训练量相当。',ext('profit_neural.py','self.tx = optax.chain')+'；'+ext('training_data.py','def sample_schedule')+'；'+author('cvrp_scripts/train/cvrp100.sh','--batch_size 8192')+'；'+author('data/CVRPDataloader.py','self.argument_fn')),
      ('推理解码/去噪日程','工程简化','基础版每次删10客户，仅一次前向；固定一张热图贯穿10客户遗憾修复。作者发布解码在渐进插边阶段重复前向，K与保留率为独立参数；当前没有多阶段刷新热图或shifted schedule。',ext('timed_search.py','heatmap=provider.heatmap')+'；'+ext('profit_search.py','while pending:')+'；'+author('decoding/cvrp.py','searching_node_times_schedule')+'；'+author('decoding/cvrp.py','for i in range(sampling_steps):')),
      ('可见图与修复残余路线','工程简化','输入仅保留原路线两端均未删的边；实际remove_customers压缩路线并桥接删除缺口。两种上下文可不完全一致；这不是教师时刻泄露，但可能影响排序的适用分布。',ext('profit_core.py','kept = a not in removed')+'；'+ext('profit_search.py','def remove_customers')),
      ('路线重建的任务约束','冷链任务必要适配','用完整净效益、容量/窗口/品质/回仓硬约束评价代替距离/容量惩罚；不能照搬原CVRP允许超载的2-opt。具体top8+遗憾2/单客户兜底属于工程设计，并非唯一必要适配。',ext('profit_search.py','def repair')+'；'+ext('profit_core.py','def evaluate')+'；'+author('lib/cvrp.hpp','const float penalized_cost_reduction')),
      ('插入排序/候选范围','工程简化','作者按全局边概率排序、结构性插边；当前以logp(a,i)+logp(i,b)−logp(a,b)筛选每客户top8，再按真实目标遗憾2决策，无额外全位置回退。二者不是同一个解码器。',author('decoding/cvrp.py','adjmat = jax.nn.softmax')+'；'+ext('profit_search.py','priority=heatmap[a,customer]')+'；'+ext('timed_search.py',"implementation='vectorized',stats=stats,fallback=False")),
      ('搜索当前解接受','工程简化','作者每轮把重建结果写入当前sols，再另存min_costs；当前仅严格改善最好解时同时更新routes/value。由允许工作轨迹转为贪婪单调轨迹，并非冷链硬约束要求。',author('decoding/cvrp.py','sols = insertion.get_sols()')+'；'+author('decoding/cvrp.py','min_costs = np.minimum')+'；'+ext('timed_search.py','if score>value+1e-7 and clock.offer')),
      ('初解/最好解','冷链任务必要适配','当前共享在线可行近邻初解、预算内独立审计后保存最好解；作者先神经从空结构构造。共享初解服从冻结比较协议，不应单方更换为多起点。',ext('profit_core.py','def initial')+'；'+ext('timed_search.py','def offer')+'；'+author('decoding/cvrp.py','# generation')),
      ('停止/时间预算','冷链任务必要适配','原脚本按cycles/runs和前向预算停止；当前严格60秒与1/10/60秒预算内审计完成incumbent，加载/JIT另报。两者不是相同算力实验。',author('cvrp_scripts/eval/cvrp100.sh','--runs 8 --cycles')+'；'+ext('timed_search.py','class SearchClock')),
      ('作者数据/参数的完整复现','尚未核验','本轮核验论文与发布源码，没有运行原作者数据/检查点/编译库的逐步数值等价测试；也没有证明启发式冷链教师等同原HGS标签质量。作者主CVRP允许容量松弛，论文另有严格可行设置，不能直接借原表成绩。',author('decoding/cvrp.py','cvrp_two_opt(')+'；'+ext('profit_neural.py','class ProfitMaskCO')),
      ('本地来源历史','尚未核验',f'固定作者commit {commit}；93个共有文件87个原字节相同，6处既有兼容差异。其引入时间与原始历史commit尚未核验；本轮只读保存diff，不恢复或改动上游。','results/static_delivery/method_identity_design_20261021/sources/full_author_local_identity.json；sources/local_preexisting_changes.diff')]
    dump(O/'mechanism_table.json',[dict(item=a,classification=b,finding=c,evidence=d) for a,b,c,d in rows])
    matrix='\n'.join(['|环节|分类|已核验实现与差异|源码证据|','|---|---|---|---|']+['|'+'|'.join(r)+'|' for r in rows])
    write('MASKCO完整机制对照_v1.md',f'''# 基础MASKCO适配完整机制核对 v1

本轮仅静态核对，不执行路由搜索、训练或验证。m1维持STOP；这里的解释不能改写m1、v0—v3或冻结结论。

## 原论文与发布代码身份

[Chen、Li、Yan，ICLR2026论文]({PAPER})已取得正式会议全文，重点核对§4.1—4.3、Alg.1、附录E表11/13/16与F.1。论文通式为BCE；发布CVRP分支实际采用客户行softmax损失。纸面均匀比例后固定大小子集与代码的条件Bernoulli也不完全相同。Alg.1更新当前解并单独保留最好解；该差异同时有发布源码支持。表11的CVRP宽度512，表13的CVRP100为K=2、p=.3，表16标签来自HGS；主设置使用容量惩罚，附录另报严格可行空间。**这些原文数字与算法属性不应当作当前适配的参数或结果。**

作者公开commit：`{commit}`。下载原件与SHA在results/static_delivery/method_identity_design_20261021/sources/receipt.json。全作者ZIP中本地共有93个文件，87个相同；差异文件：{', '.join(differences)}。本地来源快照仍按本轮前SHA只读保护，但不能称作者原字节完全一致。未在作者ZIP发现LICENSE/COPYING文件，本轮不据此推定额外许可；仅核验公开来源，不发布其源码副本。

## 逐项对照

{matrix}

## 已有证据、解释假设与待验证项

**已有证据**：m1同状态训练热图减打乱平均+771.12U，但完整60秒低于基础17.35U，预登记失败。当前方法保留了masked adjacency条件建模，但没有完整保留作者训练分布、渐进解码与当前工作轨迹；所以此负结果不能推广成“原MaskCO机制在冷链无效”。

**解释假设H1**：只允许改善的工作轨迹可能过早停在局部区域。这是源码差异，尚无单因素因果实验；m1同时改变ALNS移除、SA、修复槽与随机流，不能代替该消融。优先级最高的是先核对这一缺口，而不是增加训练步数。

**解释假设H2**：mask20训练与remove10推理不是同一边完成度分布。均匀删m个客户时，一条客户—客户边的保留概率为(100−m)(99−m)/(100×99)：m=20约.6384，m=10约.8091；仓库—客户边为.8/.9。此处是组合概率，不是新实例实验。已有续训mask10分支未超过1440参照，不能据此证明所有分布修正均有效或无效。

**解释假设H3**：静态热图不随遗憾修复进度刷新、可见邻接与桥接后残余路线不同，可能使后续插入排序失配。尚未通过逐步刷新对照核验，本轮不另提第二个实验方向。

**解释假设H4**：228个启发式教师样本、较小宽度及不同优化器可能限制表示质量。但当前没有最优标签差距、作者权重迁移或同预算尺度对照，不能称为已定位的根因；不增加训练长度。

**研究定位**：候选最多是基于作者机制的工作轨迹恢复研究，不天然构成新算法创新。若无法合法获得后续验证预算或进一步独立证据，应保留当前实现，将论文目标收敛为固定复合冷链基准上的机制/适配评估与负结果，不承诺改进方法必优或能够发表某分区。
''')
    write('实验范围守卫_v1.md',f'''# 实验范围守卫 v1

本轮新增任务级fold/role/case清单，修复“换折即可读入另一个几何”的缺口；**不会撤销c105/c205既往访问**。m1原记录与封存保持原字节。

## 有效范围和执行入口

访问策略：configs/static_delivery/method_audit_access_v1.json，唯一允许的实例身份为fold0/train/r101,r201,rc101,rc201。operations和artifacts均为空；本轮不允许初解构造、推理、搜索、训练或预热，也不读取真实教师/检查点。该文件只是门禁测试访问清单，不是实验准入。

{ext('profit_core.py','require_case(case,fold,role)')}在构造器第一步验证任务清单，先于折元数据、配置及load_original。随后仍检查冻结折角色，策略不能篡改原划分。无scope默认拒绝，role=test恒拒绝。嵌套范围只能收窄。

{ext('training_data.py','cases=require_teacher_request')}先检查请求案例及原train划分，再核对教师文件规范路径与SHA。文件授权不满足时不读取其内容；已授权文件解析后，先检查全部元数据是否属于声明来源，再创建任何原实例。检查点元数据同样先授权；源训练任务必须属于冻结的本折train，且只允许weights.npz/optimizer.npz文件名，之后才读权重。教师产物需要覆盖全部可读案例；检查点可单独列出全部合法训练来源，来源元数据授权不会放宽实际实例白名单。

当前预热选择函数从**本任务允许的本折train**中确定性选首个；找不到就拒绝，不能退回全局r101。ProfitTask.initial及修复/搜索入口、Trainer.step、predict均有操作门禁。run/crossfold/续训/诊断/教师升级入口增加前置操作检查。历史m1运行器不作为新launcher入口；没有新增重跑授权。

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/run_static_profit_train_tests.py --out <全新测试输出目录>
```

仅加载明确白名单test_static_profit_scope，不使用discover。--modules传入旧crossfold/teacher fixture会在导入测试模块前拒绝。22项数据无关测试覆盖越界fold/role/case、缺失策略、冻结划分不能被策略覆盖、教师读取前拒绝、文件SHA与来源元数据、检查点权重前拒绝、预热、嵌套范围、操作门禁及源码顺序。原实例加载器和近邻构造器被全局tripwire监测；调用数均0。旧通用测试中的c105/c205 fixture仅AST盘点，未重新执行。

未来经批准的实验可用tools/run_static_profit_scoped.py --scope-file <已核准策略> --entry run/crossfold -- <参数>；空operations策略会在启动目标前拒绝。教师/检查点每个可读产物必须先登记绝对路径、SHA和来源清单；新产物不能自动取得读取权限。因此历史流水线需要拆分阶段、显式登记新产物，旧命令不能无范围直接继续跑。给出CLI入口不等于启用实验或新增预算。

## 范围与局限

这是受支持扩展入口的访问守卫，不是操作系统沙箱；直接调用冻结底层读取器、任意Python文件读取或外部工具仍可绕过，不能宣称防恶意代码。对冻结/封存/来源做字节SHA核验与读取折名元数据，不是加载实例求解或新增角色性能结果。新增控制只规范今后的访问，历史可见性必须继续披露。

旧v0—v3/m1源码原件均在其封存内。当前扩展源码因守卫版本升级而改变；历史复现应在独立目录使用对应封存源码，不能把当前守卫后的文件SHA冒充旧执行版本。完整AST访问清单：results/static_delivery/method_identity_design_20261021/access_inventory.json；不把静态扫描当所有Python间接I/O的形式化证明。
''')
    write('强GVNS实现规格_v1.md',f'''# 强基线候选：GVNS完整净效益适配规格 v1（未实现、未运行）

## 选择与来源身份

明确选择**General VNS（GVNS）框架适配**，而不是现有随机四邻域VNS，也不称完整复现某篇冷链VRP算法。原始机制核对[Hansen与Mladenović，GERAD G-2003-46]({GERAD})：PDF第8页Fig.3定义顺序VND，第14页Fig.6定义RVNS初始化、随机shake、VND以及改善后邻域重置；基本VNS在第13页Fig.5使用一般局部搜索。正文印刷页码与阅读器页码不同，引用以图号为主。采用严格改善，拒绝把SA写成该基本机制。来源仅给通用框架；下述具体路由算子、枚举、上限是本研究自定义适配，不能归给作者。

已检查GERAD论文页及全文附录的信息来源链接，并检索题名＋作者＋code；没有获得与该伪代码一一对应、具可核验许可证的作者路由实现。这里只能写“本轮未发现可固定的作者代码”，不能证明全网不存在。故未来身份是**本项目自实现、来源框架已核验**，作者代码commit/许可证不适用；实现后另固定本项目源SHA/依赖/许可证，未通过资格核验前不称强基线已完成。当前CC_Compare/models/VNS/IMPLEMENTATION.json及vns_search身份保留；不覆盖，也不追溯升级。

## 状态与四个下降邻域

状态为100客户完整有向路径集合；只对车辆列表排序做无意义重排规范化，不翻转路径。当前解、扰动解、下降解和最好解分别存储。每个接受状态必须满足同一冻结覆盖、20吨、服务开始时窗、服务完成品质、择时出库、回仓及K≤100。目标始终最大总净效益U，不混入车辆数优先、距离代理或软化品质惩罚。

|顺序|完整下降邻域|精确定义与边界|
|---|---|---|
|N1|单客户relocate|枚举每个客户移到任一路线每个位置，含同路线及合法新单客户路线；删除空车，跳过原状态|
|N2|客户swap|枚举客户ID i<j的同/跨路线交换；路径方向不自动反转|
|N3|路线内2-opt|枚举每条路线中长度≥2的连续段反转；重算时间/品质/金额，不用对称距离增量冒充真实目标|
|N4|路线间2-opt-star|枚举不同路径对u<v及0..len的两切点，交换有向尾段；含导致空路径/合并的边界，删除空车，去重规范状态|

VND采用确定性best improvement：按上述顺序完整枚举当前邻域，用容量等安全必要条件提前筛掉不可能解；其余重算受影响路径和完整解。若该邻域的最好可行解改善>1e-7U，独立审计完成后更新下降当前解并重置l=1；否则l++。全部四邻域无改善且完整扫描，才标记为这些声明邻域的局部最优。枚举顺序按当前规范路径和客户ID固定，平分时取字典序；不以任意top-k截断冒充完整VND。

## 扰动与外层接受的具体设计

研究自定k_max=4；Nk为从当前可行状态连续做k次随机基本移动可达的集合（不是严格图距离k，也不保证嵌套或均匀覆盖整个集合）。每一步先等概率选择N1—N4之一，再在对应语法移动中随机选择，至多64次尝试找到可行非原状态；64次仍无可行移动则标记shake_failure并推进k，不把它当无邻居证明。中间工作状态必须可行，但允许净效益降低；不引入SA温度。

在线共同近邻初解及其审计计入预算。按Fig.6保留一个有界RVNS初始化阶段：最多16个完整扰动提议，以改善更新、重置k；否则扩张k。之后外层循环执行shake→完整或截断VND→真实目标比较：比外层当前解改善>1e-7且独立审计在预算内完成，才接受并k=1；否则k++，k>4时新一轮从1开始。初始化16、k_max4、64次重试均为自定固定值，不是论文原参数；本轮不搜索这些数值。

## 截止、最好解和计时

单逻辑CPU、BLAS/OpenMP线程1、无GPU；60秒主上限和100000个外层提议安全上限，以先到者停止。NN、扰动、VND、特征/缓存维护、接受前审计均计时；导入/加载另报。初始化、每个新全局最好候选的独立审计完成时间决定1/10/60秒incumbent。下降过程中发现的更好完整解可在审计完成后单独记入全局最好，不必等整轮邻域扫描完成。

若60秒截断邻域，只返回此前已验证的最好解并保存VND_truncated、未完成邻域、已枚举数和已耗工作；不得标局部最优。最后收尾审计和原子操作越界另报，不把迟到解计入预算内。列出route requests/cache miss、语法移动数、完整可行评价数、审计次数、接受数、shake失败、车辆数和成本分解。此规格完整不等于60秒一定能完成VND；资格需看实际实现和截断披露，性能本轮不测。

## 先实现后测试的具体清单（本轮仅设计）

1. 数据无关的移动元数据测试：覆盖/不重复、空路径删除、单客户/切点边界、方向保留、规范去重；不伪造研究实例。
2. 注入可控oracle和已枚举结果，证明VND取最好邻居、改善后l=1、无改善推进；只在完整扫描后标局部最优。使用预定义标量状态机即可，不构造虚假客户坐标。
3. 注入固定随机流，证明k步shake允许劣化而接受阶段只改善；64次失败可追溯；k重置/扩张、初始16提议上限正确。
4. 假时钟及审计延迟：59.999s完成可接受，60.001s完成不接受；中断扫描不丢旧incumbent，收尾开销单列。
5. 后续另经批准，才在允许train原实例验证增量oracle与冻结独立审计的金额/时间/品质一致；然后预登记对应vns父谱系的单一验证配置及CPU60秒资格比较。

预算：既有第0折VNS4/12，剩8；本规格尚未占用或预留槽。实现改变仍记vns父谱系，不因GVNS名称重获12。其他折余额从v4原账本继承。若未来选参或候选限制再变，逐一累计；不能用CPU资源空闲作为增加配置的理由。
''')
    plan=dict(protocol_id='MASKCO-WM-MECHANISM-PROPOSAL-v1',status='DRAFT_NOT_ACTIVE',execute=False,
        purpose='Audit whether restoring a separate nonmonotone WORKING trajectory improves the fixed base adaptation; not a new-module innovation claim.',
        parent_protocol='publication_model_v1_scientific_freeze_20261021',parent_budget_sha256=sha(budgetpath),
        supersedes_m1=False,m1_status='STOP',old_budgets_reset=False,
        existing_evidence='Author Alg1/current sols update vs greedy base; m1 ordering contribution positive but m1 60s inferior to base.',
        one_new_direction='separate current working solution from audited best; commit each complete feasible reconstruction to current regardless of benefit; best only improves',
        cases=['r101','r201','rc101','rc201'],fold=0,role='train',seeds=[1000,1001],formal_seeds=False,
        checkpoint='reuse sealed fold0 base1440 mask20 identity from m1; no training or weight change',
        factors=dict(working_policy=['best_only','unconditional_feasible'],ranking=['trained','shuffled','distance_top8']),
        regimes=[dict(name='fixed',completed_repairs=32,safety_cap_s=180),dict(name='wall',seconds=60,anytime=[1,10,60])],
        expected_cells=96,core_budget_s=4*2*6*(180+60),job_cap_s=12600,primary_retries=0,
        resources=dict(logical_cpu_per_solve=1,gpu_per_solve=1,training_updates=0,threads=1),
        confounding_controls=['same online initializer; paired mask stream; exact regret2 remove10/top8; all arms independently audit EVERY complete reconstruction before work-state admission',
            'all six arms compute both neural and distance rankings; only selected ranking and working admission differ; not production no-network timing',
            'fixed candidate requests matched, cache misses and elapsed time separately disclosed; no equal FLOPs claim',
            'seeded balanced order within case/seed blocks; role policy checked before I/O; no candidate-specific favorable case/seed choice'],
        primary_gate=dict(complete_audited=True,no_scope_violations=True,fixed_trained_WM_minus_best_mean_U_min=0,
            wall_trained_WM_minus_best_mean_U_strictly_greater=1,wall_positive_case_means_min=3,
            interaction_trained_WM_gain_minus_distance_WM_gain_U_strictly_greater=1),
        stopping='Any missing/failure/invalid gate stops; no seed/step/module/case or threshold additions; artifacts retained. Even pass does not open validation.',
        validation=dict(status='BLOCKED_BY_INHERITED_BUDGET_NOT_AUTHORIZED',parent_method='maskco_base',
            fold0_used=12,fold0_remaining=0,new_configurations_this_round=0,
            rule='All six future controls inherit base lineage; no reset, no transfer to D/ALNS, no skipping to other folds to choose architecture. Review a new explicit protocol first; preserve consumed12. No extra slots proposed here.'),
        inference='Already visible geometries and one checkpoint; descriptive train mechanism only; search seeds not fresh-training repeats; no unseen spatial or formal superiority claim.',
        fallback='If no lawful independent validation route or performance gate fails, retain current base and narrow manuscript to fixed-benchmark adaptation/mechanism evidence including negative results.')
    dump(E/'configs/static_delivery/maskco_wm_protocol_draft_v1.json',plan)
    write('MASKCO工作解策略草案_WM_v1.md',f'''# 唯一后续方向：恢复独立工作解轨迹 WM v1（草案，未启用）

协议标识：MASKCO-WM-MECHANISM-PROPOSAL-v1。机器可读矩阵：configs/static_delivery/maskco_wm_protocol_draft_v1.json。m1 STOP不变，不补m1消融，不改变m1准入门槛。5090可用不等于该方案已获实验准入；本轮没有任何新性能运行。

## 缺口与实质区别

依据机制对照，作者Alg.1/发布CVRP循环将重建结果写入当前解，另存最好值；当前基础适配只接受改善。唯一新方向是把**当前工作解**与**预算内独立审计的最好完整可行解**分开。工作解接受每个按时完成审计的可行重建，即使目标下降；最好解仍只改善。其余保留同一1440步检查点、mask20训练历史、remove10/top8遗憾2、硬约束和共同初解。没有ALNS自适应移除、SA温度、D/F、多步训练或新增网络。相对基础有真实状态转移差异；相对作者是机制恢复，不能包装为首创新模块。

**已有证据**：源码有此差异；热图在m1训练集同状态有排序信号。**解释假设**：单调当前轨迹可能压制跨局部区域探索。**可证伪假设**：仅改变工作解策略，在固定训练实例、检查点和总时间下改善最好净效益；如果不改善，停止该方向，不增加训练补救。

## 最小因素矩阵与计算上限

两种工作解策略（best_only/unconditional_feasible）×三种排序（训练热图/同流程打乱/距离增量top8）=6臂。后两排序是本方向的最小机制控制，不是重开m1的ALNS消融。所有臂都前向同一模型并计算两种排序，选用其中一个，避免把省去神经前向混作排序收益；不能把距离控制当实际无网络部署时间。全部完整候选均在接收前独立审计，B0因此是审计对齐的基础控制，不冒称与历史v3逐位相同计时。

仅fold0/train原r101,r201,rc101,rc201，种子1000/1001；32完整修复（180秒保护）及严格60秒两制度，共96单元。每完整修复同440插入位置请求＋55单客户检查；另报cache miss、实际修复数和迟到开销，等请求不称等FLOPs。共享在线初解、配对客户mask随机流、精确修复与硬约束；同case/seed区组内预登记平衡顺序。单逻辑CPU＋一张空闲5090、线程1；不训练。所有核心预算最坏11520秒，独立tmux总保护12600秒，预热/加载另报；未启动，不抢占资源。

## 准入、停止与父预算

全部96单元及有效incumbent独立核验、没有缺项/失败/新范围违规；固定32步训练排序WM减best_only均值≥0；60秒同差值>1U且至少3/4实例均值为正；训练排序的WM收益减距离排序的WM收益>1U，才允许提出后续验证申请。任何一项不满足即停；失败不自动重跑，不追加种子/长度/其他机制，不改阈值。所有收益及负结果报告U和正分母等价损失变化。这是事前待审规则，本轮未据数据选择。

全部六臂继承**maskco_base**谱系。第0折12/12、余0，不能移到D剩余2或ALNS剩余8，也不能改名建立新12槽。本轮新增validation=0。未来即使train机制通过，validation仍关闭；原协议内不得继续花第0折基础配置。不建议绕到其他折调共同架构。若要改变正式研究假设/数据或评估流程，必须单独批准新协议、保留原消耗12及全部历史；本草案没有增加任何额度。

## 可见性与论文判断

四组几何均已有开发可见性；m1还保留c105/c205功能访问偏离。今后守卫成功不恢复未见身份。该矩阵只有已见训练实例、一个检查点和两个搜索种子，只能作条件机制诊断，不能当验证、独立训练重复或空间泛化。正式101—110及outer-test不启用。

需要另行批准的差异：冻结主假设中的“新改进模块优于所有方法”收窄为“原机制恢复的条件政策效应”，具体比较清单/消融须重锁；物理模型、原数据、几何与独立评价器均不改。若仍要求独立原创改进与正式优势，目前证据不足；如无法建立合规验证路径，应保留当前基础实现，收敛为适配机制/固定基准评估论文，包含负结果。不得把恢复作者机制本身宣称创新，也不承诺论文分区或接收。
''')
    write('方法身份核对与下一阶段设计_v1.md',f'''# 方法核对与下一阶段设计 v1

本轮完成代码范围守卫、数据无关门禁测试、作者论文/源码身份核验、GVNS具体实现/测试规格，以及唯一WM方向的未启用草案。没有路由搜索、网络训练、验证实验、正式种子或outer-test；没有恢复监控、提交或推送。

|交付|入口|状态|
|---|---|---|
|任务级范围守卫|[实验范围守卫](实验范围守卫_v1.md)|默认拒绝无策略；fold/role/case先于实例读取；教师/检查点先授权|
|22项门禁测试|../../results/static_delivery/method_identity_design_20261021/gate_tests_final/result.json|PASS；原实例、近邻构造、真实教师/权重加载、搜索及训练均0|
|完整机制表|[MASKCO对照](MASKCO完整机制对照_v1.md)|保留/必要适配/工程简化/尚未核验四类；不把简化归因为已验证瓶颈|
|强VNS来源与具体规格|[GVNS规格](强GVNS实现规格_v1.md)|选择GVNS框架自实现；原VNS不覆盖；未实现/未跑资格性能|
|唯一后续方向|[WM协议草案](MASKCO工作解策略草案_WM_v1.md)|DRAFT_NOT_ACTIVE；父基础预算12/12、验证仍阻断|

最关键事实：基础适配保留编码器/条件邻接解码，却简化了作者工作轨迹、多步解码与训练掩码分布。工作解恢复有直接源码依据，收益仍待验证。作者公开commit {commit}，93个共有文件中6个既有修改；本轮未动只读上游，不追溯声称作者原字节一致。

m1维持STOP，全部失败、恢复、范围偏离与负结果保持原件；v0—v3/m1及累计预算通过原字节保护清单核验。历史访问不被当前修复撤销。完整证据与SHA入口：results/static_delivery/method_identity_design_20261021/。
''')
    dump(O/'design_summary.json',dict(status='REVIEW_AND_GUARDS_ONLY_NO_EXPERIMENT',m1='STOP',new_searches=0,new_training=0,new_validation=0,
        new_direction='WM: restore separate feasible working trajectory; DRAFT_NOT_ACTIVE',base_fold0_budget='12/12;0remaining',
        vns_identity='future self-implemented full-objective GVNS framework adaptation; current native VNS unchanged in mechanism',
        author_commit=commit,author_local_common_files=len(full),preexisting_differences=differences,
        access_test_result='gate_tests_final/result.json',budget_sha256=sha(budgetpath),budget_remaining=budget['remaining'],
        existing_evidence=['published source current-state vs best-only difference','m1 ordering signal but no full-search gain over base'],
        hypotheses=['greedy current-state may suppress exploration','mask/corruption and static-repair context mismatch may limit ranking utility'],
        unverified=['causal performance benefit of restoring working state','full numerical reproduction of author inference','strong GVNS performance/qualification','new lawful validation route beyond inherited exhausted fold0 base budget']))
    print(json.dumps(dict(documents=5,source_inventory_calls=len(inventory),definitions=len(definitions),draft_active=False)))

if __name__=='__main__':main()
