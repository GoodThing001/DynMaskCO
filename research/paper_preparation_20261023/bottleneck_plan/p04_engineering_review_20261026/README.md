# p04执行前工程审查

状态：**PREPARED_NOT_AUTHORIZED**。p04候选载荷已准备；未上传p04文件、创建远端p04目录或启动tmux。新增求解、路线评价、客户TXT读取、前向、训练、资源准入均0。

## 核对结果

|对象|本轮结果|证据|
|---|---|---|
|服务器解释器|Python3.10.19，`/home/hzeng/envs/MASKCO_env/bin/python`|remote_readonly_review.json|
|数值依赖|NumPy2.2.6、SciPy1.15.3、psutil7.2.1；MILP/稀疏接口导入通过，未求解|remote_readonly_review.json|
|Shell工具|bash、tmux、taskset、timeout均位于/usr/bin|remote_readonly_review.json|
|冻结工作区|实际project_paths/profit_core均来自既有b02/workspace；布局完整|remote_readonly_review.json|
|原实例引用|r101/r201/rc101/rc201各唯一TXT路径存在，均属于fold0/train；未读取TXT内容|remote_readonly_review.json|
|旧归档输入|八ID与申请顺序一致|remote_readonly_review.json、prepared_payload_review.json|
|新批次占用|检查时本地p04结果与远端p04目标均不存在|远端记录及本轮本地检查；正式上传前仍须独占创建|
|Shell字节|准备的实际job.sh无CR、无UTF-8 BOM、以LF结尾|prepared_target_syntax.json|
|目标环境语法|服务器Python3.10解析三份准备源码通过；实际准备job.sh在内存中通过bash -n|prepared_target_syntax.json|
|数学模型|与p03载荷数学模块逐字节一致|prepared_payload_review.json|

服务器语法核对传送的是内存文本，没有部署或执行候选源码。读取实际p03模块仅导入定义，没有调用其main、tests或numeric。未采集实时RAM，不以这次审查替代正式作业的唯一资源准入。

## 已准备的最小修改

候选文件在`prepared_payload/`，独立于历史结果和运行源码。

1. job.sh按UTF-8字节/LF准备，写标准started_utc.txt、run.log、run.exit、finished_utc.txt。
2. 启动器、工作器、上下文清单、输入P0与scope身份统一到p04_5090；b02/workspace保持只读依赖来源。新工作器、启动器和Shell中无p03_5090执行目标残留。
3. 路径检查导入实际工作器并比较其OUT/P0；读取数学模块和profit_core的实际__file__，代替仅重复填写同一个路径。
4. 启动器明确核对本轮服务器版本；原数学模型不动，数值工作器同步检查NumPy/SciPy版本。
5. 准入通过后，启动器用真实progress记录器写一条零数值调用的工程事件；再通过原监督器执行工作器现有tests模式，实际执行10项检查。只有10/10通过且子进程退出正常才调用numeric。

差异分别保存在`server_launcher.py.diff`与`fixed_skeleton_gap_remote.py.diff`。原数学模型、八条输入、求解参数、路线审计及收益判据保持。

## 执行前仍须完成

- 二进制上传后读回远端job.sh，与本地准备字节直接比较，随后对远端实际文件运行bash -n；本轮内存核验不能替代实际上传文件核验。
- 远端p04文件的导入来源和输入路径预检；任何不一致则停止，不重新挑源码或改模型。
- 唯一正式资源准入：RAM≥4GiB、磁盘≥1GiB、单CPU、GPU禁用、数值线程1、RSS≤4GiB。
- 服务器10项无数据检查、真实日志和监督器退出链尚未运行，不能登记为已通过。HiGHS运行时线程及真实B嵌入仍待数值阶段。

没有启动求解就不能证明其运行资格或模型收益。准备材料不承诺实际求解无故障；后续失败仍须保存原件并按既定规则停止。

完整人类执行指令见[最终给Codex的指令.txt](最终给Codex的指令.txt)。授权来自用户发送该指令，不来自本README或准备目录。
