# 固定非学习上下文的封存热图

非学习采集先固定十个既有开发日、搜索种子72319、纯ALNS轨迹的10秒与45秒父解、每父解两个40客资格池，共40个上下文。输入以 `collect_data01/manifest.json` 的pool_id为键，原父路线和池客户原ID保持不变。热图生成等待非学习采集及其原始数据独立审计完成，不反过来选择父解或资格池。

使用封存f0_r0、训练种子2000、1440更新、CPU JAX原模型。原 `locked.panel.load_models` 负责检查元数据、权重和训练身份；原 `locked.RepairProvider.heatmap` 构建16通道部分解输入并计算热图。热图为原101×101有向log-softmax矩阵，含仓库索引0，输出float64保存。未拟合、修改或替换模型权重。

输出 `heat_bank01/heatmaps.npz`，npz键与manifest的40个pool_id逐项相同；每值形状(101,101)。`heat_bank01/metadata.json`记录原模型身份、原训练几何、各上下文的几何/原ID/父事件与模型前向耗时。`heat_geometry_audit01.json`核对40上下文的几何均不属于原检查点training_tasks，特征schema及物理配置身份一致。另验证每个父解严格净效益、每池40客唯一且与原ID对应、每热图有限且行logsumexp为0。

在Linux私有新目录单物理核运行，实时检查可用内存、磁盘、所有现有作业及该核超线程兄弟负载。模型加载与40次前向的成本单列，不启动完整60秒求解矩阵。原模型、源码和原数据角色保持不变，18个保留确认日关闭。
