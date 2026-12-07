# 已见R/RC回归保护

状态PREPARED_CONDITIONAL；未启动数值工作。该阶段使用已见的r101、r201、rc101、rc201，准确继承父目录第一版dev/plan.json中的fold0/train身份和冻结任务条件。这四个case只对应两种几何：R与RC各一种，每种几何有两个时窗case；不能记为四个独立几何。

单一种子14400（search_seed144000），三臂为ALNS55→LABELLED有界标号列生成＋子集划分→原扩展整线重插→SWAP2、原ALNS60、无native消融ALNS55→RR→SWAP2，共12个60秒单元。全部CPU、0权重、0模型前向。候选和消融模块按已提交alns_labelled_online/dev原字节复制，禁止依据本阶段结果重新调整候选。

## 进入条件

仅当alns_labelled_online/confirm/summary.json为COMPLETE且CONFIRMATION_SUPPORTED，同时全局剩余至少1600秒时允许执行dispatch.py guard。启动逐字节比较locked_modules.json中的全部17个文件与已提交dev及confirm，包括native_tail.py、native_screen.py、regroup.cpp和所有尾段依赖；不满足条件不启动。仍使用父authorization.json，绝对截止2026-11-15T13:03:50Z，结束另保留全局关账200秒。单次提交，不重试。

## 费用

阶段1400秒：12×68=816秒单元，后审计120、工作器开销104，worker1040；shell另60共1100；资格120、回收180。104秒放在worker内部，用于零加载情况下的初始化与调度，不占用每单元60秒预算。模型加载0，外部几何准入0。四请求池合计191985200：core191200000、post_closing313200、independent472000；prep和forward均为0。

## 报告与参考门槛

先按种子和case平均，再按几何报告。分别报告R与RC相对ALNS60及无native消融的净效益差、改善几何数、几何数和最差几何差。参考门槛要求每个家族相对两个对照均差≥−10 U、最差几何≥−25 U；记录GUARD_REFERENCE_PASS或GUARD_REFERENCE_FAIL。

这是已见R/RC的描述性回归保护，不是第二次盲确认。报告保持原XTW确认身份，不自动标记METHOD_FINAL。单一种子不用于稳定性或泛化推断。

local_acceptance.json为PASS：12单元、准确身份、2种几何、预算、全部模块原字节一致、确认门槛拒绝与启动剩余时间条件。真实路线评价0，服务器连接0。
