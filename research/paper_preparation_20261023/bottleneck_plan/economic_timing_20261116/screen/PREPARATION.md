# A阶段：配方精简与分段回放

PREPARED_NOT_SUBMITTED。176单元静态绑定和人工验收PASS；未连接服务器、未加载权重、未启动性能实验。只读本轮根目录authorization.json，不复制或重写授权。授权登记token为APPROVE_ECONOMIC_TIMING_20261116，以根记录的用户指令与截止时刻为准。

## 四臂与起点

11个已见XTW开发几何，每几何4条归档ALNS58起点：14200/14201取autonomous_5h_20261115/alns_labelled_online/dev，14600取alns58_online/dev，14800取long_tail_online/dev。只取每条ALNS轨迹最后一条elapsed_s≤58且独立审计的状态，保留其原ALNS60终点。44个源各执行四臂，共176单元：

| 臂 | 配方 | 调用窗口 |
|---|---|---|
| FULL | native＋long＋RR＋SWAP | 连续58—60秒 |
| CORE | native＋RR | 连续58—60秒 |
| FULL_SPLIT | native＋long＋RR＋SWAP | 58—59、59—60秒各重新调用 |
| CORE_SPLIT | native＋RR | 58—59、59—60秒各重新调用 |

同源四臂初始路线与分数相同，执行顺序按源索引轮换。源来自已有实例，不生成客户或改变模型。各臂只回放2秒经济调用，A不是在线ALNS效果估计。

## 时钟、状态与共享额度

回放启动时设全局origin=perf_counter−58。所有组件接收同一start=origin，记录history.elapsed_s为58..60；连续绝对deadline=origin+60，分段deadline分别为origin+59/60。第一段提前结束时，等待到59秒边界再启动第二段，未用时间不转移。第二段以第一段最后完整独立审计状态为输入；分段迟到结果拒绝。初始归档状态重新独立审计发生在2秒回放钟外，耗时单列但请求借记本单元。

调用接口为timing_pipeline.create_state()和run(task,routes,value,recipe,quota,cached,start=origin,window_start=absolute_begin,deadline=absolute_end,state=shared)。state原地更新并返回快照，history已完成独立审计，调用者不重复即时审计；最终post仍复算全部状态。

native全单元最多500000前缀、400000严格请求；long/RR/SWAP各最多180000搜索软请求，均跨两段共享。临时绑定原生额度和Search初始请求计数，保持冻结算法候选行为。每调用重新建立搜索对象及局部memo；原每调用native最多8轮，long/RR/SWAP各最多2接受/轮次。接受上限随调用重新开始，因此两段FULL最多28个新状态（加初始共29）；独立/post保留33状态额度。分段与连续的差异同时包含窗口切分、搜索重启和轮次重置，不能称纯时机效应。后续B/C增强臂使用同一接口/预算语义；B空闲时间交回ALNS，与A等待边界的设计不同。

## 选择规则与报告

只依据 **CORE_SPLIT−FULL_SPLIT**：先每几何平均4归档种子，再11几何等权；均差≥−5 U且最差几何≥−25 U，选择CORE，否则FULL。仅176单元和账本全部COMPLETE时应用。decision=ECONOMIC_TIMING_SCREEN_COMPLETE，selected=CORE/FULL，selection_basis=CORE_SPLIT_MINUS_FULL_SPLIT。continuous比较及split−continuous只作诊断，不据其调整调用时刻。

summary.json并列四臂相对原ALNS60、两种配方差和两种分段差。screen_components.csv记录四阶段直接收益、第一/第二段增益、空闲窗口时间及共享额度用量；component_calls.csv记录每次组件开始/完成/截止、接受数、请求数、native前缀和截断。每调用状态重置与轮次上限保留在窗口记录及summary。

## 预算与执行

A阶段1000秒：worker780、shell810、资格80、post150（worker内）、回收100；全局终止时间读取根授权，执行器另保留300秒收口。唯一远端目录/home/hzeng/project/MASKCO-Main/_economic_timing_screen_20261116，唯一tmux maskco_economic_timing_screen_20261116。一次提交，观察和回收同一作业，数值失败不重试。

176单元每单元core1005000、closing100、independent3300；post strict3300、independent3300、state33。总路线请求池178662000（prep20000、core176880000、post/closing598400、independent1163600）。native真实前缀最多88000000，人工资格另列20000。0GPU/权重/训练/前向；只CPU单线程。probe资格明确编译regroup.so并运行人工native资格，再提交任务。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/economic_timing_20261116/screen/dispatch.py
```

人工验收覆盖全局58/59/60时钟、初始状态传递、闲置不转移、native和各组件额度不重置、已耗尽额度跳过、迟到状态拒绝、176单元归档绑定、split配方选择门槛、根授权只读与原生编译资格。所有验收均为人工接口或只读归档核对，没有真实候选评价。
