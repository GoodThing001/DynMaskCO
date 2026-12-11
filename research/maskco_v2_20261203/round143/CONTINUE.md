# 第143轮开发消融执行记录

七个失利日的现有轨迹分析见 [DIAGNOSIS.md](DIAGNOSIS.md)。本轮只以10个原开发配送日执行 [单因素配对消融](PROTOCOL.md)。私有 Linux 目录为 `/home/hzeng/project/MASKCO-Main/_maskco_v2_20261208/round142_development143`，只从第142轮的开发部署复制运行资产。两日五臂10个短程端点已通过独立复算，包含1,944个记录状态与22,421条路线。

正式150个端点已单次完成。15个物理核运行30个区组，每区组五臂在同一核串行，入口会话 `maskco_v2_round142_r143` 已退出。实际资源、退出和回收分别见 [启动回执](linux_formal_launch01.json)、[正式回执](linux_formal_final01.json) 与 [回收回执](linux_return01.json)。独立轨迹审计和本地150终点复算均已完成。见 [结果](RESULTS.md)。
