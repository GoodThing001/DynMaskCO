# 第140轮首次启动与依赖恢复记录

2026-12-08，按用户授权首次执行 `actual_early.py --cpus 1 3 5 --output .../actual01`。

- 启动前实时 CPU1/3/5 准入通过，未发现既有第140轮作业，`actual01` 不存在。
- 首次启动在导入依赖链时以 `ModuleNotFoundError: No module named 'freight_admission'` 退出1。错误发生在创建输出目录和任何任务、求解、图构造或路线评价之前；数值端点为0，`actual01` 未创建。
- 现场核对发现，12月8日用户授权的本地精简已删除 `research/paper_preparation_20261023/bottleneck_plan/maskco_perishable_external_20261119/`，该目录包含 `freight_admission.py` 及 v2 所需源数据和评价依赖。大量 Git ` D` 状态属于既有本地精简，不是本次启动造成。
- 按根目录 `RECOVERY_INDEX_20261208.txt` 的定向恢复方式，仅从当前 Git 对象恢复上述必需目录。未 reset、未整仓恢复、未提交或推送；恢复后该目录无 Git diff，`actual_early.py --help` 导入检查通过。
- 随后的实时内存快照为 1,078,448,128 bytes，低于执行器既定 1,500 MiB 准入门槛，因此尚未再次启动正式矩阵。不降低资源门槛，不以功能 smoke 替代完整60秒结果。

本记录只说明启动前环境故障与恢复，不改变第140轮协议、种子、三臂或主门槛。

## 后续原字节恢复与完成

内存恢复后，执行器首次进入正式计划，但三条工作道均在创建GH任务时因冻结投影SHA不匹配退出1；该批原件已完整移动至 `preflight_failure01/`，没有数值端点。进一步核对确认，Git对象中的登记SHA正确，普通Windows checkout把JSON从LF转换成CRLF。普通强制checkout未刷新文件，`checkout-index` 又遇到中文路径编码问题。

最终使用 `git -c core.autocrlf=false archive` 导出原字节，并只覆盖已恢复的必需目录；`.gitattributes` 为该目录补充 `-text` 以防止后续换行转换。三个代表GH投影的登记SHA全部通过，`ExposedExternalTask` 创建成功。随后在新的 `actual01` 完整执行24端点，三工作道退出0，9,315次独立复算最大差0。最终结果与负门槛见 `RESULTS.md`。
