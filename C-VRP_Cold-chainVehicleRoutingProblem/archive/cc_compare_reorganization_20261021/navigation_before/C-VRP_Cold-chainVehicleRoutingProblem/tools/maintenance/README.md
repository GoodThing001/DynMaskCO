# 工作区维护

[organize_workspace_20261021.py](organize_workspace_20261021.py)是本次一次性整理的准备、迁移和核验工具。prepare与apply拒绝覆盖已有计划或重复应用。

在扩展根目录复核：

```powershell
python -B tools/maintenance/organize_workspace_20261021.py verify
```

它检查原件备份、17份迁移结果、72项科研封存、两个历史恢复ZIP、19项原位保护记录、未触碰的算法文件以及导航链接。不会运行训练或历史报告生成，也不会提交或推送。

[整理报告](../../results/workspace_organization_20261021/README.md) · [原件恢复说明](../../archive/workspace_organization_20261021/README.md)
