# ALNS55 LABELLED经济尾段条件在线比较

状态PREPARED_CONDITIONAL，数值启动0、服务器连接0。父authorization.json的18000秒总预算和2026-11-15T13:03:50Z绝对截止保持。

候选为冻结ALNS运行至55秒，再执行native LABELLED有界标号列生成＋子集划分，然后原扩展整条路线重插和最多2秒、最多2次改善的SWAP。候选与ALNS60共用原ALNS种子、acceptance和1000000迭代上限；仅截止时间与末端经济邻域不同。初始化、任务构造、全部完整候选及独立审计共用在线起点，尾段截止始终为原起点+60秒。库导入沿用冻结ALNS的起点外加载口径，实际单元外壳68秒仍覆盖全部工作。ALNS60继续走冻结launch_alns独立子进程与原账本合并，不调用候选尾段。

确认对照E0为ALNS55→原扩展重插→SWAP2，是native LABELLED的直接消融；复用alns_tail_online已验收的无native管线。开发、确认均无权重加载、模型前向或GPU需求。

## 条件与门槛

开发要求alns_labelled_screen/probe/summary.json为COMPLETE / ALNS_LABELLED_SCREEN_COMPLETE / selected=ALNS_LABELLED，并全部通过相对归档同cell ALNS60均差≥15 U、至少6/11改善、最差≥−25 U。native_pipeline.py等同筛查ejection_worker.py，candidate.py与reinsertion.py以及native依赖与筛查版本一致。LABELLED仅对已生成列池执行子集划分，保留native截断计数。

开发使用11个XTW几何×14200/14201两个新种子×候选/ALNS两臂，共44单元；候选−ALNS均差≥25 U且至少8/11改善才进入确认。

确认使用10个封存几何×14300/14301两个新种子×候选/无native消融/ALNS三臂，共60单元，候选与开发提交代码保持一致。相对ALNS均差≥25 U、至少7/10改善、几何整簇bootstrap 95%描述区间下界>0；相对无native消融均差≥15 U、至少6/10改善、最差≥−25 U。先按种子平均，再几何等权。

## 预算与计账

开发4000秒：44×68=2992单元、准入240、后审计180，worker3412、shell3472、资格180、回收300、观察汇报48。启动要求全局剩余≥4200秒。

确认5000秒：60×68=4080单元、准入240、后审计180，worker4500、shell4560、资格140、回收300。启动要求全局剩余≥5200秒。保留全局关账200秒。

开发四请求池693664400、前向0；确认四池959948000、前向0。候选每单元core16400000、在线independent15000；native400000严格请求上限以及RR/SWAP共400000严格额度均借入原在线ticket；核心总额16400000覆盖ALNS15000000和完整尾段。native最多8个已审计改善事件，RR与SWAP各最多2个；在线独立15000和后审计260状态覆盖新增事件。开发不产生权重load receipt，准入11个几何的load receipt照常借记；确认仅封存几何准入单列，不产生权重load receipt。

## 人工验收

local_acceptance.json为PASS，检查ALNS55起点和剩余时间归一、共享60秒截止与收口审计、候选完整native/RR/SWAP与无native消融、instrument缓存传递、44/60矩阵与4000/5000预算、两阶段均无checkpoint和前向、筛查模块字节一致。local_dev_plan_ablation_final和local_confirm_plan_ablation_final为静态组包，未评价真实候选。

开发资格阶段编译regroup.cpp并运行人工native核验，无权重加载；确认同样执行native资格核验，不加载权重。

确认E0在线独立额度为15000，覆盖ALNS最多10000及额外RR/SWAP审计；这使确认四请求池较基础方案增加100000，墙钟预算不变。
