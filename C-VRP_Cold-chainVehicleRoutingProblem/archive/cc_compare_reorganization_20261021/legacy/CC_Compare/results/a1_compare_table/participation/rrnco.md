### rrnco

- checkpoint: `CC_Compare/RRNCO/checkpoints/rcvrptw/epoch_199.ckpt`
- n_pool=40（不可见节点 60），load 5.41s，单次 order()（清缓存）2.224s
- C1 覆盖全池: True
- **C2 权重替换**: DONE（['_policy']，替换 4290252 个参数）
- **C3 与 EDD 不同位置**: 37 / 40，Spearman=0.378
- **C2 与随机权重不同位置**: 39，Spearman(o_real,o_rand)=0.2559099437148218，first12 重合=6，**order_changed_by_weights=True**
- B6 未来扰动: ordering_same=True, subproblem_hash_same=True
- B3 确定性（清缓存两次）: True
- 接入面: **native solver**（`--solver rrnco`，不在 `_REGISTRY`）；ckpt sha256 `b1ff3191ee2f28c1`
