# 交接说明：对比方法线当前状态与后续动作

> 生成：2026-10-13（对比方法线助手）。**交付物已完整**；唯一未落地的是用户批准的
> v2 全量重跑（把配对身份从「事后重配对证据」升级为「落盘 `formal_adjudication=true`」），
> 它正在后台运行，且**执行与验收已全部自动化**。

---

> ⚠️ **需要人类一次操作：目标轮次配额可能先于批次耗尽**（2026-10-13 21:18 实测）
> 本会话目标为 `roundsStarted 286 / maxGoalRounds 400` ⇒ **只剩约 114 轮**；
> 而实测轮次到达速度约 **1.3 min/轮**（观测：16 轮 / 21 min）⇒ 114 轮 ≈ **2.5 h** 的墙钟，
> 但批次还需 **≈18–22 h**（`lih` 2.5 h + CO-enriched 10–12 h + MAPT 5–6 h + 收口）。
> ⇒ **若不调整，轮次会先用尽，交付物还没生成**，目标会在「进行中」状态被终止。
> 用户此前已明确指示「继续完成受阻的目标 **增加轮次** 直到完对比方法」，但
> `update_goal(edit)` **要求顶层人类回合**，自动续跑轮里被系统拒绝
> （报错：`this goal operation requires a direct human turn on a top-level agent`），
> 所以我无法自行提高上限。
> **请在下一次人类回合执行一次**：把 `maxGoalRounds` 提到 **≈2500**
> （22 h ÷ 1.3 min/轮 ≈ 1010 轮，留 2× 余量）。之后无需其他干预 —— 批次与收口全自动。
> 另注（**2026-10-13 21:3x 更正，先前写得过于乐观**）：目标若被终止，**服务器侧**流水线仍会跑完
> （CO-enriched → MAPT → 采集 → 服务端 Markdown），`dataset.json` 也会落盘；
> **但 Excel、配图、6 道门禁汇总、冻结对账、README §2 文本这五样只由本地收口
> `_local_finalize.ps1` 产出** —— 本地守护进程若随会话消失，这五样**不会自动出现**。
> ⇒ **恢复办法（已补，幂等）**：等流水线确实收口后，手动跑一次
> `pwsh -NoProfile -File CC_Compare/tools/_local_finalize.ps1 -SkipWait`
> （新加的 `-SkipWait` 跳过「新鲜度」判定——否则事后启动的 watcher 会把早已写好的
> `收口完成` 当成陈旧而空等 72 h；但它**仍要求** after.log 里确实出现过 `收口完成`，
> 否则**拒绝执行**并 exit 2，以免生成陈旧/过早摘要。已实测：流水线未完成时它正确拒绝）。

---

## TL;DR（30 秒版；详细见 §0 及以后）

| 问题 | 答案 |
|---|---|
| 交付物在哪 | `CC_Compare/results/a1_compare_table/`：总表 **`A-v1对比方法总表.md` + `.xlsx`**、效用图 PNG、`dataset.json`、`README.md`、读表限定 |
| ⚠️ 磁盘上这份是哪个版本 | **目前是 v1 版渲染**（`dataset.json` 55 臂；「未适配」表里还列着 **4** 项，其中 `MAPT` / `CO-enriched-ML` 的条目**已过时** —— 两者现在都已适配，只是 v2 臂还没产出）。**收口会用 v2 版整体覆盖**（届时未适配只剩 `Learning-to-Delegate` / `PIP-constraint` 两项）。引用前先看 `dataset.json` 的 `generated_from` 与臂数 |
| 现在能引用吗 | **能，但要连带 `读表注意与已知限定.md`** —— 逐行限定（λ=3 全拒单、MAPT 弱介入、LIH/DeepACO 不可复现、共用权重、Δ 列的比较基线） |
| 什么在跑 | v2 正式批次：1003 的 **CO-enriched `pchgs` 两档**（`nopchgs` 两档已完成）；之后自动接 **MAPT ×2 → 采集 → 本地收口重出表**。另有一个**非破坏性**补救腿 `xf2_tfix`：等主流水线收口后把 6 个时间混淆臂重跑到**独立目录**（默认不进表，见 §0 的 01:5x 块）。3080 的 GPU 腿**已全部完成**（8/8 gate 已回传校验） |
| 卡在哪 | **纯算力**，无阻塞项。最长的一段是 CO-enriched（预算上限 40 h） |
| 预计还要多久 | **约 16–20 h**（2026-10-13 20:55 起算，估算依据见下）⇒ 交付物约在**次日 13:00–17:00** 自动落盘。依据：①CPU 腿——`cpuA` 只剩 `sgbs`×2（`symnco` 两档均已完成；`symnco_0` 实测 ≈19 min/档、`sgbs` v1 每档 ≈59–61 min），`cpuB` 的 `lih` 最慢（`lih_0` 实测 2.6 h，v1 同臂工作量 5.3 h）⇒ **cpuB ≈ 2–3 h，是 CPU 侧长杆**；②3080 `rrnco` 第 2 档（第 1 档实测 ≈48 min）；③CO-enriched：`nopchgs` 快、`pchgs` ≈13.6 min/天 ×40 天 ≈9 h/档（**同模式两档并行**跑）⇒ **≈10–12 h**；④MAPT：≈2.5–3 h/档、两档顺序 ⇒ **≈5–6 h**（上限 10 h）；⑤采集+收口为分钟级。⚠️ 这是**估算**：`lih` 的多线程争用与 CO-enriched 的 `pchgs` 段方差最大，实际以 `.done` 标记为准。**逐臂工作量（v1 `_f` 同臂实测，用于盯进度）**：`sgbs` 每档 ≈**59–61 min**、`symnco` 每档 ≈18 min、`lih` 每档 ≈**319–333 min（5.3–5.5 h）**；据此此刻 `cpuA` 只剩 `sgbs`×2（≈1–2 h），`cpuB` 只剩 `lih_51015`（`lih_0` 实测 2.6 h 墙钟 ⇒ 本档约 2.7 h，约 23:40 前后完成） |
| 跑完谁来做 | 全自动：服务器 `xf2_after` + `xf2_guard`（子腿早退补 ALLDONE，见下）+ 本地 `pwsh-54`（收口）、`pwsh-39`（GPU gate 回传）、`pwsh-37`（RRNCO C2 证据）。**无需人工干预** |
| 子腿早退了会怎样 | `_formal_v2_after.sh` 的 `wait_for` 只认 MARK 里的 `ALLDONE`，而 coenrich/mapt 脚本**跑到最后一行才写**它 ⇒ 早退会白等 40 h / 10 h。已加守护 `CC_Compare/tools/_xf2_guard.sh`（tmux `xf2_guard`，5 min 一次）：**会话消失 + 无 `--provider` 进程 + MARK 无 ALLDONE** 三条同时成立才补 `ALLDONE` 并留痕 `GUARD_FORWARDED_NO_ALLDONE`；`xf2_after` 会话消失则重新拉起（幂等）。 |
| 收口后还要人工改什么 | **只剩文档同步一处**：v2 后 `coenrich_*`/`mapt` 进表 ⇒ §2/§8/§10 散文里的「**13 个外部方法**」必须改。**注意两种可能值**：`coenrich_nopchgs` 与 `coenrich_pchgs` 在 `METHOD_META` 里是**两个 key** ⇒ 若两模式各占一行，计数变 **16**（学习型 14 + 求解器 2）；若按方法并成一行（取更好模式），计数变 **15**。这是**呈现口径的判断**，不要盲改。已做成机器门 `CC_Compare/tools/_doc_prose_check.py`（从权威生成器取数再核对散文；不一致 exit 2），它会直接告诉你该改成几。 |
| 怎么判断没跑偏 | 收口末尾会打印 **6 道门禁汇总**：`GATES_ALL_PASS` 或 `GATES_FAIL: <名字>`；另有收口前排演 `pwsh -File CC_Compare/tools/_rehearsal_prefinalize.ps1`（写临时位置，不碰交付物） |
| 已知未闭合项 | ①**两个**方法确认不可适配：`Learning-to-Delegate` / `PIP-constraint`（均为**机制**不匹配，非权重或环境问题；总表 §5 列了具体原因）；②R9 批次级冻结清单少两个 v2-only provider（只影响**批次级**对账，逐臂身份不受影响）；③**参与度证据已补齐（2026-10-14）**：`CO-enriched-ML` 原先是 13 个学习型方法里**唯一没有 `participation/*.json`** 的（根因：`COEnrichedMLProvider` 无 `_load()`，通用 harness `AttributeError`；且它是纯 NumPy，通用 torch C2 只能 `NOT_SUPPORTED`）。现已新增 `coenrich.json` + 专用 `coenrich_c2_swap.json`（换权重 → **40/40** 位置改变、Spearman **−0.368**、top-12 重合 **2**、`set_equal=True`），并在 `check_method_coverage.py` 加 **F 项**永久守卫（学习型方法必须有落盘参与度产物；纯 NumPy 实现必须有专用 C2），**双向均实测** |

---

## 0. 当前状态快照（2026-10-13 19:00 起，供交接/续跑）

> # ✅ 2026-10-14 04:4x：**v2 正式批次已收口，交付物已生成，本轮目标达成**
>
> **批次**：`xf2_after` 打印 `收口完成`（**恰好 1 次**）；`dataset.json` = **95 臂**（v1 为 55），
> 其中 `a1_ext_formal2` **40 臂**（含 CO-enriched ×4、MAPT ×2、GPU 腿 ×8、PyVRP 修复腿 ×2）。
> 四条腿 + 两条追加腿（CO-enriched、MAPT）**全部 `ALLDONE` 且 rc=0**。
>
> **交付物（`CC_Compare/results/a1_compare_table/`，2026-10-14 04:06 生成）**：
>
> | 文件 | 说明 |
> |---|---|
> | **`A-v1对比方法总表.xlsx`** (5 sheets) | **22 个数据行**：C1 基线 → ★ Ours（A3 / I3）→ 19 个对比方法按 p_c=0 降序，**同处一张表**（2026-10-14 按用户反馈重构；旧的「表尾 30 行 Ours 块」已删除）。其余主模型记录在「主模型与内部臂」sheet 并标注消融/重复运行 |
> | **`A-v1对比方法总表.md`** (73 KB) | 同内容的 Markdown 版 |
> | `A-v1对比方法效用图.png` (149 KB) | 效用配图 |
> | `dataset.json` (763 KB) | v2 采集结果（95 臂），表格的机器可复算来源 |
> | `TIMEOUT_SCAN.md` | 逐臂 `超时/天` 与 `最大单决策`（**6 个臂需带限定**） |
> | `V2批次结果.md` | 40 个 v2 臂的摘要 |
> | `README_SECTION2_paste.md` | §2 表体与派生量的可粘贴文本（文档同步用） |
> | `freeze_v2_end.json` | 服务端结束冻结快照（29 文件） |
>
> **门禁判定（收口脚本 + 后置门禁）**：
>
> | 门禁 | 结果 |
> |---|---|
> | `table_consistency`（MD vs Excel 逐列） | **PASS**（25 行 = 25 行，不一致字段 **0**） |
> | `method_coverage` | **PASS** —— **19/19 方法 key 齐**、未适配**恰好 2 项**、34 个需配对身份的正式臂**缺 `identity_verified` 0 个**、学习型参与度 **13/13 + 专用 C2** 齐备 |
> | `arm_provenance`（防静默回落 v1） | **PASS** |
> | `gpu_device`（8 臂实际 device 键） | **PASS**（全 `cuda`） |
> | `readme_numbers` | ✅ **PASS**（收口时是 FAIL，因为 README §2 还是 v1 数字；**文档同步后转绿**，现 40 项全 OK） |
> | `v1_v2_agreement` | ⚠️ **FAIL（按设计）**：4 个臂偏离，**全部**是 `超时/天 > 0` 的重搜索臂（`lih_51015` +219.2%、`sgbs_51015` +27.2%、`symnco_51015` +7.9%、`sgbs_0` +2.4%）⇒ 已在 §12 R10 / `读表注意与已知限定.md` §2.8 逐行限定 |
> | 后置门禁（`_post_finalize_check.ps1 -SkipWait`） | **`POST_FINALIZE_CHECKS_ALL_PASS`**（coverage / docprose / docrefs / readme 四道全 0） |
>
> **本次收口做的文档同步（人工判断部分）**：①§2 表体换成 v2 值并**新增 CO-enriched 两行与 MAPT 一行**；
> ②「外部方法数」**13 → 16**（学习型 14 + 求解器 2；CO-enriched 两模式**各占一行**）；
> ③「最好学习型外部」由 `RouteFinder 1266.2` 改为 **`sgbs` 1266.5，但与 `RouteFinder` 统计并列
> （差 0.3 ≪ CI ≈28，且 sgbs 带 12.0 超时/天）⇒ 如实写"并列"而非换赢家**；
> ④差值 `+311.7 → +311.4`；⑤外部方法 − C1 的范围 `−300~−795 → −403~−795`（最好者 OR-Tools −403.1）；
> ⑥`check_readme_numbers.py` 的 8 个 v1 期望值**有意**更新为 v2（并新增 coenrich/mapt 共 6 项）。
>
> **仍未闭合（不影响交付，可选）**：`xf2_tfix` 正在把 6 个时间混淆臂重跑到**独立目录**
> `results/a1_ext_formal2_timingfix/`（**默认不进表**）。是否替换需先比对超时表再显式决定；
> 采用流程见 §0 的 01:5x 块第 (4) 条。**当前交付物不依赖它。**

> ### ⚠️ 2026-10-14 01:5x 实测（**取代**本块原先的 23:4x 版本）：6 个臂带显著超时，v1↔v2 有 4 个偏差
>
> `cpuA`+`cpuB` 全部 `ALLDONE` 后重跑 `_scan_timeouts.py` 与 `check_v1_v2_agreement.py`：
>
> **（1）需要带超时/超预算限定的臂 = 6 个**（`_local_finalize.ps1` 会把这份扫描写成
> `TIMEOUT_SCAN.md`，README §12 R10 的散文名单收口时要同步扩到 6 个）：
>
> | 臂 | 档 | `超时/天` | `最大单决策(s)` | 超限倍数 |
> |---|---|---|---|---|
> | **`lih_51015`（最严重）** | 主档 | **54.225** | **50.79** | **5.1×** |
> | `lih_0` | p_c=0 | 25.35 | 54.35 | 5.4× |
> | `sgbs_0` | p_c=0 | 12.025 | 16.04 | 1.6× |
> | `sgbs_51015` | 主档 | 9.075 | 15.81 | 1.6× |
> | `symnco_51015` | 主档 | 0.225 | 21.50 | 2.2× |
> | `symnco_0` | p_c=0 | 0.075 | 17.40 | 1.7× |
>
> 其余 24 臂 `超时/天 = 0.0`、`最大单决策 ≤ 6.76 s`。⇒ `lih_51015` 有 **约 28% 决策超时**
> （54.2 ÷ ~194 决策/天）且单决策最长 **50.79 s**（协议上限 10 s 的 **5 倍**）。
>
> **（2）v1↔v2 逐臂一致性 = 26/30**，4 个偏差**全部落在上表的重搜索臂上**：
>
> | 臂 | v2 | v1 | 相对偏差 |
> |---|---|---|---|
> | `lih_51015` | **−335.15** | −105.01 | **+219.2%** |
> | `sgbs_51015` | −52.81 | −72.51 | +27.2% |
> | `symnco_51015` | −76.05 | −82.60 | +7.9% |
> | `sgbs_0` | 1266.49 | 1236.48 | +2.4% |
>
> **要如实写的两件事**：①`lih_51015` 偏 219% 与它 **54.2 超时/天** 完全一致 ⇒ 判定为**时间混淆**，
> 不是模型差异；②`lih_0` 的效用在数值上与 v1 一致，但它 **25.35 超时/天、最长 54.35 s**，
> 仍是**协议超标** —— 「数值一致」**不能**证明计时干净（这正是 R10 的原始教训，此处再验一次）。
> ③`symnco_51015` 只有 0.225 超时/天却偏 7.9% ⇒ 该偏差**不能全部**用超时解释，与
> `v2_baseline_verdict.md` 的「均值稳定但**逐日不可复现**（`max|Δday|` 达 233.6）」同根因。
> **引用这 6 臂时必须连带 `超时/天` 与 `最大单决策`**。
>
> **（3）完整性风险（交付前必须处理）**：`sgbs_0` v2 = **1266.49** 与 `routefinder_0_f` = **1266.2**
> 只差 **0.3**，而 CI 半宽约 **±28** ⇒ 「最好的学习型外部方法是谁」两者**并列**。若 `sgbs` 因这
> 0.3 抢到「最好学习型外部」，README §2/§8/§10 的「高出最好的**学习型**外部方法
> （RouteFinder 1266.2）**+311.7**」就会换人 —— **正确写法是「`sgbs` ≈ `RouteFinder`（差 0.3 ≪ CI），
> 且 `sgbs` 带 12.0 超时/天而 RouteFinder 为 0」，不是宣称换了赢家**。
> `_doc_prose_check.py` 会在极值换人时直接 FAIL，逼出这次人工判断。
>
> **（4）已排队的补救（非破坏性）**：机器负载已从 **152 降到 ~23**，具备重跑干净数字的条件。
> 已起服务器 tmux 会话 `xf2_tfix`（`CC_Compare/_formal_v2_timingfix.sh`），**先等主流水线收口**
> 再按影响大小串行重跑这 6 个臂（`sgbs_0 → sgbs_51015 → lih_51015 → lih_0 → symnco_51015 →
> symnco_0`，`--workers 4`）。**关键**：结果写进**独立目录** `results/a1_ext_formal2_timingfix/`，
> **绝不碰** `a1_ext_formal2/`（采集器只扫 `formal2`/`a05e`/`extra` 三组 ⇒ timingfix 默认**不进表**）。
> ⇒ 是否采用是**显式的、可复核的**后续动作：先比对两边的超时表与效用，再决定替换与重采集。
> 即使这条腿失败或只跑完一半，**已有交付物不受任何影响**。

> ### ✅ 2026-10-14 03:11：MAPT 第 1 档完成并核验（**推翻了「预算不可行」的旧结论**）
>
> `DONE_mapt_0 0`，实测 **≈57 min/档**（旧头注估 2.5–3 h/档，且更早的过时测量曾据此判
> 「单决策 ≈10 min、一条 40 天臂 ≈1300 h、无法产出有效臂」——**该结论已作废**）。
> 第 1 档（p_c=0）核验：**util = 1215.40**、**`超时/天 = 0.0`**（**留在 10 s 预算内**）、
> `identity_verified=true`、`problems=[]`、`formal_adjudication=true`、`n_paired=40`、`hfr=1.0`。
> ⇒ **MAPT 是协议干净、可裁决的正式臂**，不是「已适配但超预算」。
> 第 2 档（主档）正在跑。**注意**：`_formal_v2_after.sh` 第 61–65、80 行仍留着
> 「40.6 s/次、≈1300 h、默认不跑」的**过时注释**（与 `_formal_v2_mapt.sh` 顶部已更正的口径矛盾）；
> 该文件**正在执行中不能改**，待其收口后再修正注释（不改任何行为）。

> ### ✅ 2026-10-14 02:14：CO-enriched-ML **四臂全部完成**，MAPT 已自动接上
>
> `coenrich.done` 写出 `ALLDONE`，`a1_ext_formal2/` 达 **34 臂**，`after.sh` 进入 `[4/5] MAPT 腿`。
> 负载降到 ~23 后这一段比原估快得多（原估 `pchgs` ≈9–10 h，实测 **约 2 h**）。
>
> | 模式 | 档 | 效用 | `超时/天` | 身份/裁决 |
> |---|---|---|---|---|
> | `nopchgs`（纯学习排序） | p_c=0 | **1234.49** | 0.0 | `identity_verified=true`、`problems=[]`、`formal_adjudication=true`、`n_paired=40`、`hfr=1.0` |
> | `nopchgs` | 主档 | **−74.26** | 0.0 | 同上 |
> | `pchgs`（+官方 PC-HGS 优先级生成器） | p_c=0 | **1230.51** | 0.0 | 同上 |
> | `pchgs` | 主档 | **−80.49** | 0.0 | 同上 |
>
> **两点必须写进结论**：
> ①**`+PC-HGS` 没有帮助，甚至略差**：p_c=0 上 `pchgs 1230.51 < nopchgs 1234.49`（**−3.98**），
> 主档 `−80.49 < −74.26`。⇒ 在这个任务上「让 ML-CO 预测层单独排序」比「叠加官方优先级生成器」更好；
> 由于差量远小于 CI 半宽，**正确表述是「两者无显著差异，且没有证据支持 +PC-HGS 更好」**，
> 不能说成「pchgs 更差」。
> ②**两模式都 `超时=0`** ⇒ 不触发 README §12 R3 的「超预算只留纯排序」兜底，四臂**都是可裁决的正式臂**。
> 但呈现上要注意：`coenrich_nopchgs` 与 `coenrich_pchgs` 在 `METHOD_META` 里是**两个 key**，
> 若各占一行则「外部方法数」= **16**（学习型 14 + 求解器 2）；若按方法并成一行（取更好模式）
> 则为 **15**。这是**呈现口径的判断**，收口后 `_doc_prose_check.py` 会指出实际该写哪个数。
>
> ### ✅ 2026-10-14 02:26：**真实 v2 数据排演**通过（`_rehearsal_prefinalize.ps1`，rc=0）
>
> 在 MAPT 还没跑完时，用**真实 v2 数据**把收口链完整走了一遍（只写临时位置，不碰交付物）：
>
> | 环节 | 结果 |
> |---|---|
> | 服务端采集 | **93 臂**（v1 为 55）；结果行 method key **18 个**，只差 `mapt` |
> | **未适配清单** | **恰好 2 项** = `Learning-to-Delegate` / `PIP-constraint` ✅（v1 版残留的 CO-enriched/MAPT 两条已消失） |
> | 表一致性（MD vs Excel 逐列） | **MD 24 行 = Excel 24 行，不一致字段 0** |
> | 臂来源批次（防静默回落 v1） | **PASS**：每档都命中 `a1_ext_formal2`/`a1_ext_a05e`，或属已声明的 v1-only 规则臂 |
> | 方法覆盖 | **FAIL 仅 3 条，全部是「`mapt` 还没有结果行」**；**32 个需配对身份的正式臂 → 缺 `identity_verified` 0 个** ✅；**参与度 13/13 + 专用 C2 齐备** ✅（F 项在真实数据上成立） |
> | GPU 设备口径 | **PASS**：8 臂齐全且实际 `device` 键都是 `cuda`（`rrnco` 实测 `mean_timeouts` 0.21 / 0.19） |
> | 配图 / v2 摘要 | rc=0（v2 摘要 **38 个 v2 臂**） |
>
> ⇒ 收口链**除 MAPT 外全部为绿灯**，说明「缺陷 J/K/L 一类『判据结构性不可能通过』」没有复发。
> **收口后必须做的一件事**：`_doc_prose_check.py` 会算出新的「外部方法数」——
> 因为 `coenrich_nopchgs` 与 `coenrich_pchgs` 是两个 key 且**各占一行**，该数将从 **13** 变成
> **16**（学习型 14 + 求解器 2）。散文应写成「**16 个外部方法**（其中 CO-enriched-ML 两种模式各占一行）」，
> 而不是含糊的 15/16。这属于 **人工判断**（是否把两模式并成一行），机器门只负责把不一致逼出来。

> **怎么读这份文件（2026-10-13 21:3x 加注）**：本节的「验证过程 / 缺陷叙事」与
> **`README.md` §13.3（缺陷 A–L）有意部分重复** —— 那边是**权威的缺陷全貌**（含成因、证据、
> 修复与验证），这边保留的是**与当前状态/待办直接相关的条目**。
> ⇒ **要读某个缺陷的完整来龙去脉，请直接看 `README.md` §13.3**；本文件中凡是「见 README §13.3
> 缺陷 X」的，都是指那条。同理，**逐行数字限定看 `读表注意与已知限定.md`**、
> **方法参与度证据看 `模型参与证据.md`** —— 本文件不重复它们的全部内容。


**§3 验收清单进度**：1 污染判定 ✅ PASS ｜ 2 冻结对账 ✅ drift=1（仅 `ordering_providers.py`）｜
3 身份与裁决 ✅（`attention_0` 实测 `source_stable=true`、`formal_adjudication=true`×3、
`identity_verified=true`）｜ 6 MAPT 放行档位 = 实跑档位 ✅ ｜ 7 采集顺序守卫 ✅ ｜
8 参与度缺口清零（MAPT 的 C2 已补齐 ⇒ **强 9 / 中 2 / 弱 0**）✅ ｜ 9 v1↔v2 逐臂门禁 ⚠️ **26/30**（4 臂偏差，全部可由实测超时解释；见下文 01:5x 更新块）｜
10 GPU 腿身份复验 ✅ **PASS**（新臂 `mvmoe_0`：`identity_verified=true`、三哈希与基线逐字节相同、
`formal_adjudication=true`×3、`device=cuda`、`util=1257.67` 与 v1 同臂**逐位一致**）。

> **冻结对账为何仍是 drift=1（2026-10-14 01:5x 复核）**：冻结清单共 **29 个文件**，**全部**位于
> `C-VRP_Cold-chainVehicleRoutingProblem/scripts/`（`cc_compare/tools/` 下的工具**一个都不在清单内**）。
> 本轮修的工具（`_sftp_put.py` / `_sftp_get.py` / `verify_provider_participation.py` /
> `check_method_coverage.py` / `_doc_prose_check.py` / `_xf2_guard.sh`）**整批都不进冻结清单**
> ⇒ 对账结果与修工具前**完全一致**，唯一变化仍是 `ordering_providers.py`（v2 专用 provider 接线，
> 见 R9）。这样「我改了工具」和「冻结链被动过」就不会被混为一谈。

**进行中（纯算力，无需干预）**：
- 1003：`cpuA`（attention ✅ / deepaco ✅ / omnivrp ✅ 已完成两档 → 还有 pomo/symnco/sgbs）、
  `cpuB`（lih，最慢）、**`PyVRP` 修复腿 ✅ 已完成**（`MASKCO_env`/pyvrp 0.11.3 重跑，
  实测 `p_c=0` **909.22** / 主档 **−569.78**，与 v1 的 909.2 / −569.8 逐位一致，
  `identity_verified=true` ⇒ 缺陷 D 的空臂已彻底修好）。
- 3080：**顺序** GPU 腿 `mvmoe ✅ → routefinder 跑中 → cada → rrnco`（串行是为内存安全，见 README §13.3 缺陷 G）。

**守候进程**：服务器 `xf2_after`（已用修好绝对路径的脚本重启；等 cpuA/cpuB → CO-enriched(2×2)
→ MAPT(2) → 服务端采集）与 `xf2_pyvrpfix`；本地 `pwsh-26`（3080 编排：等 4 个 `.done` → 回传
8 个 `gate.json`）、`pwsh-35`（收口：**新鲜度守卫** → 等齐 8 个 GPU gate → 服务端重采集 → 渲染 +
门禁）、`pwsh-37`（等 RRNCO C2 产物并回传）、**`pwsh-39`（GPU gate 增量回传，带逐字节校验）**。

**2026-10-13 20:0x–20:1x 的早期核验（都在收口之前，等于把验收项提前一天做）**：
- **缺陷 I（已被拦截，未造成后果）**：GPU 腿 gate 回传链**必然全灭** —— 本地
  `results/a1_ext_formal2/` 目录不存在、`Copy-Item` 不建父目录、`_sftp_put.py` 因本地文件缺失
  再失败，而 `$ErrorActionPreference='Continue'` 把两次失败**都吞掉**。若未拦截：8 个 gate
  到不了 1003 → 收口白等 24 h 超时 → 4 个 GPU 方法按 `GROUP_RANK` **静默回落 v1 臂**，
  仅 `check_arm_provenance.py` 一天后才报。新增
  `tools/_gpu3080_copyback.ps1`（增量 + 建父目录 + **从 1003 读回大小逐字节校验** + 明确 PASS/FAIL）
  并把编排第 4 步委托给它。详见 README §13.3 缺陷 I（含我自己在新脚本里又犯的
  「路径前缀重复」同族错误，同样被首轮实测抓到）。
- **✅ 8/8 个 GPU gate 已带校验落到 1003（最终 `COPYBACK_PASS`；本段保留当时的 7/8 作为过程记录）**（`mvmoe/routefinder/cada/rrnco` × 2 档）：回传后本地文件与 1003 端 `stat` 大小**逐字节一致**
  （26,765–27,012 B）。注：`pwsh-39` 是**增量**回传，所以 `rrnco_0` 一落盘就被搬走了 ——
  原（有缺陷 I 的）实现会干等最后一个臂。
- **✅ 验收项 10 已实测 8/8**（`check_gpu_device.py`）：八个臂全部按实际启动键记为 cuda
  （`provider_device` 用于三个 provider 面，**rrnco 按其实际启动键 `rrnco_device`**），
  `mean_timeouts` 0.19–0.21（设备口径修正 §13.2 在 v2 真实数据上成立）。
- **✅ 验收项 3（身份与裁决）已逐臂实测**：`check_arm_gate.py` 逐臂 →
  `source_stable=true`、`formal_adjudication=true ×3`、`_pairing_identity.identity_verified=true`、
  `problems=[]`、`hfr=1.0`；gate 内新基线可见（cond_hist `p_c=0` = **1710.55**，主档 633.98）。
  外部臂效用与 v1 **逐位相同**：mvmoe 1257.67；routefinder 1266.19 / −26.06；
  cada 1157.00 / −190.25；**rrnco 1235.43**。
- **✅ 验收项 9（v1↔v2 逐臂对账）已多次复跑，末次 24/24 PASS**（2026-10-13，在 1003 上跑
  `check_v1_v2_agreement.py`）：**`PASS: 24 个臂与 v1 逐位/同量级一致；0 个为 v2 新增（无 v1 对照）`**
  —— 覆盖 attention / cada / deepaco / mvmoe / omnivrp / ortools / pomo / pyvrp / routefinder /
  **rrnco_0** / **symnco_0** / rule×6 等全部已落盘臂（数字随新臂落盘递增：23/23 → **24/24**）。
  这道门禁专门抓「`rc=0` + `timeouts=0` + 身份合格
  但臂其实是空的」那类缺陷（缺陷 D 的 PyVRP 空臂就是这样被抓出来的），因此**新臂一落盘就复跑**
  是有意义的，而不是只在收口跑一次。
- **✅ 收口前全链排演（缺陷 J 就是这样抓到的）**：把服务端 `collect_compare_table.py` 跑到
  `/tmp/rehearsal_dataset.json`（**不碰交付物**）→ 回传本地 → 渲染进临时目录，得到 80 臂 /
  25 个正式臂 / 19 个身份合格。由此发现 **缺陷 J：两个判定器的「全部正式臂都合格」判据
  结构性不可满足**（6 个纯规则臂按设计没有身份块）⇒ 修复前 ①标题永远显示不出「落盘正式裁决」、
  ②`render_v2_summary.py` 总判定**永久 FAIL**。修复后同一排练数据下：
  #1–#6 全 PASS（#3/#4 = `19/19 臂通过；另有 6 个纯规则臂无身份块（设计如此）`），
  #7 缺 freeze 快照 / #8 缺 coenrich+mapt —— 两项都是真实待办，收口后应转 PASS。
  详见 README §13.3 缺陷 J。**结论：这类「判据永远不可能通过」的缺陷只有靠真实数据排练才能暴露，
  不能只在收口时跑第一次。**
- **✅ 排演已扩展到覆盖收口链的「其余渲染步骤」**（2026-10-13 20:39 实测通过）：
  原先只跑 `collect → render_compare_table → 门禁`，**漏了 `render_compare_figure.py` 与
  `render_v2_summary.py`** —— 而收口是 table → figure → … → summary 顺序执行，
  任一步在新数据集形状（19 方法 / 新增参数量列 / 新 arm key）上崩溃，都会让收口
  **在门禁之前**中断、交付物里既没表也没图。现 `_rehearsal_prefinalize.ps1` 五步全跑：
  **`figure` rc=0（PNG 132,074 B 落盘）**、**`v2_summary` rc=0**、`table_consistency` 0 不一致、
  `method_coverage` 的 E 项 `正式臂 21 个 → 缺 identity_verified 0；纯规则臂豁免 6`。
  同轮 `arm_provenance` 如实报出**仍有 7 档落在 v1**（`lih`/`sgbs`/`symnco` 各 2 档 +
  `rrnco_51015`）、`gpu_device` 只剩 `rrnco_51015` 缺 —— 与真实待办一致。
- **✅ 缺陷 K 已修并验证 —— 一个合法主模型臂此前被静默丢掉**（2026-10-13 20:5x）：
  `filter_main_model` 判「是否 20260926 开发集」时用的是**目录名子串**，于是
  `results/a1_a1_formal_40_1004_171907/gate.json`（实测 `seeds.gate=20260926`、
  `source_stable=True`、contract=`e25a12104b20c3ea`＝新基线同源）被整 gate 剔除，连带丢掉
  **`a1_rollout`：p_c=0 util = 1312.6、超时 0.00/天 —— 比任何外部方法都高**（最好外部 1266.2），
  以及 `a1_consensus`（42–46 次超时/天，污染）。修复：①采集器为每个 `main_model` 条目采
  `dev_seed`（真实 seed），渲染器优先按它判、旧数据回退目录名；②新增
  `unlisted_main_model_arms()`，把「开发集里有、但没进 Ours/内部臂节」的臂**连 utility 与
  超时**渲染成 §0 顶部告警表（超时>0 直接标「超时污染，只能作诊断」），并给出「新臂请登记
  `MAIN_MODEL_ARMS`」的指引；③`a1_rollout` 加入 `MAIN_MODEL_ARMS`（合法 ⇒ 应可见），
  `a1_consensus` 有意不加但**在告警表里可见**（不静默）。**真实数据验证**：重采集后
  199/199 条目带 `dev_seed`，`a1_rollout` → 20260926（3 条），渲染后进 §0/§3
  （p_c=0 **1312.6 [1292.0, 1332.2]、超时 0.00**）。详见 README §13.3 缺陷 K。
  新增只读探针 `tools/_probe_gate_meta.py`（打印 gate 的真实 seeds/年份键/各档 arms/identity）。
- **✅ 预判并核过一道容易误读的收口门禁：`check_readme_numbers.py` 在 v2 重出表后**应当仍然 PASS**
  （2026-10-13 20:4x，读源码 + 对当前 dataset 逐项核）：它的 12 项期望值里，
  ①`C1 cond_hist` 两项写的是 **1703.7 / 631.4**，正是 `baseline_arms` 的值，而采集器的
  `--baseline` **默认仍是 `a1_c1rr2_reveal_40`**（实测 `baseline_arms` = 1703.7439 / 631.4096，
  `generated_from.baseline = a1_c1rr2_reveal_40`）⇒ 重出表后这两个数**不会变**；
  ②其余各项（RouteFinder 1266.2 / OR-Tools 1300.7 / PyVRP 909.2 / `rule λ2` 1403.3 与 180.6 /
  CaDA 1157.0 / MVMoE 1257.7）都是**绝对效用**，而 v1↔v2 已实测 **23/23 逐位一致** ⇒ 也不会变；
  ③Ours 那项读 `main_model` 里 `model_bin` 含 `pretrained` 的臂，**本轮不重跑主模型** ⇒ 不变。
  **结论：收口时这一步预期 `不一致条目: 0`（rc=0）**，不要因为「README 里写着 1703.7 而 gate 里
  是 1710.55」就顺手去改 README —— 那个差是**有意**的（README/Δ 列用 c1rr2 作比较基线，
  各臂 gate 内用新基线 c1fresh 裁决），已在 §0 标题与 `读表注意与已知限定.md` §3.3 写明。
- **✅ 修掉收口输出里一个会读反的列（缺陷 L，2026-10-13 20:5x）**：收口脚本原先打印
  `repaired_vs_baseline.cond_hist.formal_adjudication`，但 `_pair()` **从不产出**该键 ⇒
  那一列**恒为 `None`**，读起来像「这些臂没有正式裁决」—— 与事实**相反**（v2 正是为了拿到
  `formal_adjudication=true`）。修复：采集器新增逐臂 `gate_adjudication`（读 gate 内
  `<arm>_minus_cond_hist` 的 `formal_adjudication`/`identity_verified`/`n_paired`），收口脚本改打印它、
  并把「本表另以 c1rr2 重配对」的 `re_paired_adjudicable` **分列**显示，两个口径不再混。
  **真实数据实测**：27 个正式臂里 `gate_formal_adjudication=True` **21 个**、`None` **6 个**
  —— 那 6 个正是纯规则臂（缺陷 J 同源），学习型臂全部 `identity_verified=True`、`n_paired=40`。
- **✅ 交付目录做了一次「陈旧/游离文件」卫生审计**（2026-10-13 20:5x）：目录 **16** 项逐条归类为
  ①当前文档（`README.md`/`NEXT_STEPS.md`/`模型参与证据.md`/`读表注意与已知限定.md`）
  ②当前产物（总表 MD/Excel、`dataset.json`、效用图 PNG）③冻结快照（`freeze_v2_start/mid/check/3080`）
  ④`participation/`（11 份参与度证据）⑤**已隔离**的陈旧文件
  `V2批次结果.STALE_premature_1727.md`（名字自带 STALE，且 README §13.3 有记录）—— 无游离文件。
  另发现并处理一处**时间戳层面的不自洽**：效用图 PNG 的 mtime（12:47）**早于**它依赖的
  `dataset.json`（13:39），即图可能对应更早一版数据。已用**当前 `dataset.json` 重渲染**确认一致
  （体积同为 129.00 KB ⇒ 内容本就一致，此前只是时间戳看起来可疑）。收口会重出全部产物，
  此步只是让「此刻磁盘上的交付物」自洽，避免中途查看时被误导。
- **✅ 收口链现在给出「一句话总判定」，且该段已做运行时验证**（2026-10-13 20:5x）：
  此前 `_local_finalize.ps1` 的 6 道门禁只把输出 `Select-Object -Last N` 打出来、**完全忽略
  exit code** —— 无人值守交付时 FAIL 很容易被淹没（本批已出现两次「看着正常其实报错」：
  缺陷 J 的判据永不成立、缺陷 L 的列恒为 `None`）。现每道门禁捕获 `$LASTEXITCODE` 并汇总为
  `GATES_ALL_PASS` / `GATES_FAIL: <名字>`。已**实测该段**（而非只做语法检查）：
  `rc=0` 与 `rc=3` 两种情形都正确捕获（含 `| Select-Object` 管道情形），总判定行正确点名失败门禁。
  另注：**改动脚本不影响已在运行的实例** —— 发现这一点后已把仍在空等的收口守候重启为 `pwsh-46`
  （`pwsh-35` 内存里是旧版，会照旧打印恒 `None` 的那一列）。
- **✅ 修掉汇总里的一个「假绿灯」：远端门禁的退出码原先恒为 0**（2026-10-13 21:1x）：
  `tools/_srv.py` 的 CLI **从不传递远端退出码**（无 `sys.exit`），于是收口里
  `$GATES['v1_v2_agreement'] = $LASTEXITCODE` 拿到的永远是 0 ⇒ **1003 上那道门禁 FAIL 时，
  我新加的汇总反而会写 PASS**（正是「加了汇总却给出假绿灯」这一类）。已新增 `run_rc()`
  （`recv_exit_status()`）并让 CLI 以远端 rc 退出；**`run()` 返回类型保持 `str`**（~30 个工具依赖它）。
  实测：远端 `exit 0`→rc 0、`exit 5`→rc 5、`run()` 仍返回含输出的 `str`。README §11.1 已记录。
- **⚠️ 交付主表的结构已于 2026-10-14 按用户反馈重构**（原先的记录保留在下方，仅作历史）：
  现在的「性能总表」= **C1 基线 1 行 → ★ Ours 2 行（A3 / I3）→ 19 个对比方法按 p_c=0 降序**，
  共 **22 个数据行**（原为 52 行）。用户的三点反馈及对应修复：
  ① 「Ours 不该单独成块铺在表尾」→ Ours 与基线**同一张表**，A3 紧跟 C1、I3 紧贴 A3；
  ② 「我们模型怎么有那么多行结果，不是应该只有一个最终结果吗」→ 根因是渲染粒度错了：
     旧版为**每一条 (gate × 档位) 记录**出一行（3 配置 × 3 次重复运行 × 3 档 = 27 行 + 内部三臂 = 30 行），
     那是**消融与重复运行**、不是结果。现在主表只出 **A3 / I3 两行**（档位并成列），
     其余全部移入「主模型与内部臂」sheet 并在首列标注 `★ 是（主表 Ours 行）` /
     `否（消融 / 重复运行 / 内部臂）`；
  ③ 「表格空了那么多空没填」→ 空单元占比 **41% → 13%**：删掉填充率极低的
     `权重(MB)`(27%) / `最大单决策s`(31%) / `fallback%`，并把三处重名的 `CI下界/CI上界`
     改成带档位的列名。列数 32 → 28。
  ⚠️ 交付 Ours 行**钉在冻结开发集那一次运行上**（gate 名含 `20260926`），避免把 0930/10001 的
  重复运行混进同一次交付（B 组三次分别为 1582.0 / 1577.9 / 1569.4）。
- **历史记录（旧版「表尾 Ours 块」格式，2026-10-13 20:4x 实测；已被上面的结构取代）**：
  Excel「性能总表」共 30 数据行 + 表头；外部/规则方法在前 → 空行分隔
  → 一行分区标题 → Ours 块 12 行收尾。
  Ours 块按档位覆盖 3 / 6 / 3 行；列式与参考表的对齐及一处有意省略（FLOPs）见
  `读表注意与已知限定.md` §2.6。
- **✅ 3080 GPU 腿**全部**跑完并带校验回传：`COPYBACK_PASS`（8/8，逐字节一致）**
  （2026-10-13 21:01，`pwsh-39`）：`mvmoe / routefinder / cada / rrnco` 各两档，
  文件大小 26,765–27,016 B；`sequential.done` 与 `rrnco.done` 均已落盘。
  （同轮 `pwsh-26` 用**旧**内联逻辑重跑了第 4 步：因 `pwsh-39` 已建好本地目标目录，它成功**重复上传**了
  7 个臂、并在尚未 stage 的 `rrnco_51015` 上**报错退出** —— 恰好再次印证缺陷 I 的诊断，且无害。）
- **✅ 验收项 11（RRNCO 原生面 C2 权重因果）已补齐 —— 本批最后一个开放验收项关闭**
  （2026-10-13 20:59，3080）：`RRNCO_C2_DONE … ok=True device=cpu`，
  产物 `participation/rrnco.json`（+`.md`）已回传本地。实测：
  C2 = ✅ DONE（替换 `_policy` **4,290,252** 参数）、**`order_changed_by_weights=True`**
  （与随机权重 39/40 位置不同、Spearman 0.256、first-12 重合 6/12）；守恒 C1 覆盖全池 ✅、
  C3 vs EDD 37/40（Spearman 0.378）、B6 `ordering_same=True`/`hash_same=True` ✅、B3 确定性 ✅；
  ckpt sha256 `b1ff3191ee2f28c1` 与附录 A 同一文件一致；`access_face=native-solver`/`in_registry=False`
  已在产物中显式标注。**顺带解决口径疑问**：C2 的 `replaced_params` 与总表 `参数量(M)` 用的
  4.290252 M **完全相等** ⇒ 两口径在 RRNCO 上一致。台账已回填第 12 行、§1.1 改为
  **强 10 / 中 2 / 弱 0**、适用范围声明不再排除 RRNCO。
  **过程如实记录**：首次两次尝试**都秒退且零产物** —— ①`verify_*.py` 的熔断用了
  `signal.SIGALRM`（**Windows 无此属性**）；②`conda run` 自身抛 `NativeCommandError`/ERROR REPORT。
  已修：按平台能力启用熔断 + 改用**环境直连解释器**
  `D:\anaconda\envs\cc_compare\python.exe`（实测 py3.11.17 / torch 2.11.0+cu128）。
  两次失败都是**响的**（`.done` 留 `rc=1 ok=False`），未产出假证据。
- **✅ 目标第 (4) 项的「成品形态」已实测核过**（2026-10-13 21:0x，用**真实采集**的 85 臂数据集渲染）：
  MD §5 与 Excel「未适配方法」sheet 均**恰好 2 行**（`Learning-to-Delegate` / `PIP-constraint`），
  三列齐全（方法 / **不可适配的具体原因** / 依据文档），原因写的是**机制层面**的理由
  （L2D：回归目标是 HGS 子问题距离、规模 n≥500 而 A-v1 可见客户 ≤90；PIP：单车辆 TSPTW/TSPDL，
  env 里 `num_vehicles`/`vehicle_id`/`capacity` 出现 0 次），并明确写出
  「MAPT 与 CO-enriched-ML **不在此列**（已适配）」。⇒ 不是「跑不通就丢进未适配表」，
  而是**机制不匹配 + 可加载性证据**都给了。
  （过程小插曲：我第一遍只打印了该节前 7 行、恰好停在表头分隔线上，误以为**表是空的**；
  展开全节后确认 2 行俱在 —— 记录在此以免后人重犯同样的误读。）
- **✅ 追加腿（CO-enriched / MAPT）前置条件已在权威副本上逐项实测**（2026-10-13 20:4x，
  在 1003 上直接查，不靠本地副本）：`scripts/evaluation/ordering_providers.py` 第 33–36 行
  **注册表两行都在**（`coenrich → COEnrichedMLProvider`、`mapt → MAPTProvider`）；
  CO-enriched 重训权重在位（`artifacts_a1/a1_weights.npz` + `a1_model_struct.json`）；
  PC-HGS 生成器在位且**可执行**（529,960 B，`-rwxrwxr-x`）；新身份合格基线在位
  （`results/a1_c1fresh_reveal_40/gate.json`，388 KB）。⇒ `xf2_after` 等 cpuA/cpuB 结束后
  可直接开跑，不会出现「跑到一半才发现注册表缺行/权重缺失」这类白等。
  另：CO-enriched 的 1 天探针实测 `rc=0 / util=1175.29 / timeouts=0 / hfr=1.0`（09:14 UTC），
  证明该 runner 路径本身可用。
  **并已对「即将落盘的臂名」做映射单测**（2026-10-13 21:2x）：`method_key()` 对
  `coenrich_nopchgs_{0,51015}` / `coenrich_pchgs_{0,51015}` / `mapt_{0,51015}` /
  `sgbs_{0,51015}` / `lih_51015` / `symnco_51015` **10/10 全部命中**预期的 method key，
  且都在 `METHOD_META` 内、`params_m` 非空（CO-enriched 0.00055 M、MAPT 1.437187 M 等）
  ⇒ 这些臂落盘后会被正常采集与渲染，**不会因命名映射问题被静默丢掉**。
- **cpuA 逐臂墙钟（实测，用于判断后续是否异常）**：attention ≈8 min/档、deepaco ≈16 min/档、
  omnivrp ≈6–9 min/档、pomo ≈36 min/档（`pomo_0` 20:04 完成、`pomo_51015` 20:35 完成）。
  **cpuA 剩余顺序**：`symnco`（跑中）→ `sgbs`，各两档。
  **cpuB 的 `lih` 是最慢的**：`lih_0` 已跑 **≈2.1 h**（`--workers 6`，CPU 时间 ≈13 h ⇒ 多线程）。
  注意 v1 的 `elapsed_total_s` 不能当墙钟（见本节 RRNCO 那条更正）。
- **✅ 核过「两条 CPU 腿一定会给 ALLDONE」这个推进前提**（2026-10-13 20:5x）：`xf2_after` 的
  第 1 步是等 `gpu/cpuA/cpuB/cpuC` 四个标记里的 `ALLDONE`，若某个 driver 结束时没写它，
  `wait_for` 会**空等 2400×60 s（40 h）**。实测两个 driver 的末行都是
  `echo ALLDONE >> "$MARK"`（`_formal_v2_cpuA.sh` / `_formal_v2_cpuB.sh`），
  且现有 `.done` 内容确实是逐臂 `DONE_<method> <rc>` 的追加格式 ⇒ 到点会正常收尾。
  **⚠️ 别把「安静」当「卡死」——`xf2_after` 的等待循环每 20 次迭代才打印一行**
  （每次迭代 ~60 s ⇒ **约 20 min 一行**，实测：21:31 时日志里最后一行是「第 140 次检查」，
  而 `after.log` 的 mtime 比当前时间早 **947 s ≈ 15.8 min**，仍在打印窗口内）。
  ⇒ 只要 mtime 不过期（< ~20 min），循环就是在正常轮询；**不要**因为「十几分钟没有新行」而重启它
  （重启会截断 `after.log`，并触发上面第三个运维坑的新鲜度守卫逻辑）。
- **✅ 修掉一处会误导人工干预的「文档 vs 实测」矛盾（MAPT 头注）**（2026-10-13 20:5x）：
  `CC_Compare/_formal_v2_mapt.sh` 的头注仍写着「**默认不要跑本脚本**」，并据
  `order()` ≈ **40.6 s/次** 推出「单决策 ≈10 分钟、一条 40 天臂 ≈1300 h、**无法产出有效臂**」。
  该 40.6 s 是**已被取代**的测量（未限线程 + `full` 档 `n_frame_eval=32/n_phantom=14`）；
  现行默认 `config=fast` 实测 **0.536 s/次** ⇒ 单决策 0.50 s × ≤15 辆 ≈ **7.6 s ≤ 10 s**，
  与本仓库 `NEXT_STEPS` §3 第 6 项、`模型参与证据.md` §2.1 的更正一致。而
  `RUN_ARM_APPROVED` marker 确实存在 ⇒ **编排会跑这两档**。矛盾的实际风险：任何人先读那个头注，
  都可能据此**主动取消 MAPT 臂**（把「已批准要产出的正式臂」当成「不可行、应跳过」）。
  已按实测重写头注（保留历史口径说明 + 更正依据 + 预算/兜底），并在 1003 上 `bash -n` 复核
  `SYNTAX_OK`；**只改注释，执行段逐行未动**（`set -u`→`ALLDONE` 段保持一致），两处副本已同步。
- **⚠️ 发现一处**真实的**数据质量伪影（已定位、已写进读表限定，**收口时门禁会如实报 FAIL**）**
  （2026-10-13 21:2x，由 v1↔v2 逐臂门禁抓出）：**`symnco_51015` 效用 v2 = −76.05 vs v1 = −82.60
  （偏差 7.9%）**。定位结论：**不是方法/权重差异，是 CPU 争用导致的超时** —— 两版配置完全相同
  （同 ckpt、同 `provider_device=cpu`、同 `workers=6`、同 `time_limit=10`、`source_stable=True`、
  `hfr=1.0`、`fail_counts={}`），差的是耗时：单次 `order()` **0.050 s → 0.703 s（14×）**、
  `max_decide_s` **1.87 s → 21.50 s（击穿 10 s 预算）**、`mean_timeouts` **0.0 → 0.225（9 天）**。
  即本轮 `cpuA`(6 workers) 与 `cpuB` 的 `lih`(6 workers，多线程) 并发所致。
  ⇒ **引用该行必须同时报 `超时/天=0.225`** 并注明受争用影响（已写入 `读表注意与已知限定.md` §2.8）。
  **因此收口时 `v1_v2_agreement` 门禁会显示 FAIL —— 这是预期且已解释的**，结论里要写明，
  不要读成「批次坏了」。未在收口前重跑的原因：`lih` 未结束 + `xf2_after` 会自动接 CO-enriched
  ⇒ 现在重跑只会再次争用；该臂仍**可裁决**（hfr=1.0、无 fail），只是数字需带超时限定。
  其余 **24 个已落盘臂在门禁中全部一致** ⇒ 属**孤立**伪影。
  **补充（同日 21:2x 全臂耗时扫描 `tools/_scan_timeouts.py`，把范围查清了）**：受影响的是
  **3 个臂**，其余 **24 个 `超时/天=0.0` 且 `最大单决策 ≤6.76 s`**：
  | 臂 | 档位 | 超时/天 | 最大单决策(s) | v1 数值对账 |
  |---|---|---:|---:|---|
  | `lih_0` | p_c=0 | **25.35** | **54.35** | 通过（1215.0 vs 1213.8）**但 v1 同臂超时=0** |
  | `symnco_51015` | 主档 | 0.225 | 21.50 | ✗ 偏离 7.9% |
  | `symnco_0` | p_c=0 | 0.075 | 17.40 | ✓ 通过 |
  ⚠️ **方法论结论：数字对账不能替代耗时扫描** —— `lih_0`/`symnco_0` 数值都「通过」了，
  却分别有 25.35 / 0.075 次超时（`lih` 容差本就是 25%，因其跨次不可复现）。
  ⇒ 已把 `_scan_timeouts.py` **接入收口链**，收口会产出 **`TIMEOUT_SCAN.md`**（哪些行必须带超时限定，
  一眼可见）；已写入 `读表注意与已知限定.md` §2.8 与 README §12 R10。
  **并且收口的门禁汇总现在会自己解释这个 FAIL**（2026-10-13 21:3x 加）：当
  `v1_v2_agreement` 非零时，汇总会紧接着打印
  「已知例外：`symnco_51015` 的偏离已定位为 CPU 争用（非方法/权重差异）—— 见 §2.8 / R10；
  引用该行须同时报 `超时/天`」⇒ **无人值守时看到 `GATES_FAIL` 也不会被误读成「批次坏了」**。
- **⚠️ 待办（收口后再做，现在**故意不改**）：`CC_Compare/_formal_v2_after.sh` 的第 61–65 行与第 80 行
  仍带同一套过时口径**（「MAPT 默认不跑 / 单次 order()≈40.6 s / ≈1300 h / 超预算」）。
  执行逻辑没问题（marker 存在 ⇒ 走 `if` 分支真跑），只是注释与 else 分支的理由文本过时，
  且与已更正的 `_formal_v2_mapt.sh` 头注**不一致**（将来若 marker 缺失，SKIP 理由会写成
  「超预算」而非「未批准」）。**为什么现在不改**：`xf2_after` 正在**运行**这个脚本，
  而 **bash 是按增量读脚本**的 —— 改动正在运行的脚本体有让运行实例读到错位命令的风险
  （与 PowerShell「改文件不影响已在运行的实例」**正好相反**，两种陷阱都踩过）。
  ⇒ 正确做法：等 `xf2_after` 结束（或至少等它跑过第 4 步）后再改这两处注释。
- **✅ 逐臂源码封存已实测覆盖「方法 provider 本身」**（2026-10-13 20:5x，对 7 个已落盘 v2 臂逐臂查）：
  每个臂的 `_identity.source_sha256` 都有 **13 个文件**（rrnco 14 个，多两个适配器），
  且**包含该臂自己的 provider 模块**（`cada_provider.py` / `mvmoe_provider.py` /
  `routefinder_provider.py` …）＋ `ordering_providers.py` ＋ `rrnco_accept_replanner.py`
  ＋ `solver_accept_replanner.py`；全部 `source_stable=True` 且 **start==end 逐键相等**
  ⇒ 「用当前磁盘版本冒充实际加载版本」这个缺口在**逐臂层面**是封住的（与 `_ordering_seal_files`
  的 `provider_file(args.provider)` 一致）。
- **⚠️ 如实登记一个**汇总层面的**缺口（不影响上一条的结论）**：批次级冻结清单
  `record_freeze_v2.py::FILES` 只有 **29 个**文件，且**早于两个 v2 才有的 provider** ——
  `MAPT_code/a1_accept_v1/mapt_provider.py` 与 `CO-enriched-ML/a1_accept_v1/coenrich_provider.py`
  **都不在里面**。后果：**批次级**的起止漂移对账（`freeze_v2_start.json` vs `_end.json`）
  不会发现这两个文件中途被改；但它们的臂**各自**仍会自封（上一条已实测），故逐臂身份不受影响。
  **本次刻意不把它们补进清单**：`freeze_v2_start.json` 已按 29 键落盘，而收口对账是
  `d=[k for k in a if a[k]!=b.get(k)]`（**只遍历 start 的键**），此刻加键会让 end 快照多出
  两个「对账时被静默忽略」的文件 —— 比不补更糟。**下一次批次应在启动前就把它们加进 `FILES`**。

**剩余待办**：新臂 identity 复验 → CO-enriched → MAPT → 收口 → 各门禁 → 总表重出
（含 `rule_valuee λ=3` 全拒单脚注、MAPT 弱介入限定，见 `读表注意与已知限定.md`）→ 文档同步（§3 第 4/5 项）。

**并行补测（2026-10-13 20:00 起，不占用 1003 算力）**：RRNCO **原生 solver 面**的 C2
（权重因果）证据 —— 台账 §开头表格登记的最后一个已知缺口。新增
`CC_Compare/tools/verify_rrnco_c2.py`（**复用** `verify_provider_participation.py` 新抽出的
`probe_provider`，只替换 provider 构造为
`RRNCOPreferenceProvider(BackendConfig(...))`，即与
`rrnco_accept_replanner.RRNCOAcceptReplanner.__init__` 同一条加载路径）；
3080 侧守候脚本 `_gpu3080_rrnco_c2.ps1` 已启动（**当前 PID 15848**，日志
`C:\Users\zh\gpu3080_logs\rrnco_c2.log`；首版 PID 13836 已替换为带回落的一版）：
先按**同一口径** `--device cpu` 单线程跑 n_pool=40/seed=7；因 8 个正式臂全部走 cuda、
RRNCO 的 CPU 解码路径**从未被臂验证过**，若 cpu 那一轮拿不到 `order_changed_by_weights`
则自动改用 `--device cuda`（臂验证过的路径）重跑一次，并在日志里记下**是哪个 device 产出的证据**。
为什么放 3080：1003 正跑 v2 正式批次（每决策 10 s 硬时限），纪律禁止加 CPU 负载；
3080 的 `rrnco` 是串行驱动最后一个方法，`rrnco.done` 一出现该机即空闲。
落地后需回填：台账 §1 表加 RRNCO 行 + §1.1 计数 + §2「缺口已清零」措辞，
并核对 C2 的 `replaced_params` 与总表 `参数量(M)` 列 rrnco 的 **4.290 M**
（后者数 state_dict、前者数 `policy.parameters()`，口径不同必须写明）。

**已知代价（如实）**：GPU 腿因 ①共享文件不一致（缺陷 F）②重启未清干净导致 OOM（缺陷 G）
共重启两次，故该腿比原计划晚约 1.5 h 起算；结果不受影响（每次都是从零重跑、身份干净）。

---

## 1. 当前已交付且已验证

| 产物 | 说明 |
|---|---|
| `A-v1对比方法总表.xlsx` | 5 sheet；性能总表 31 行 × 31 列（含权重(MB) 列与表末「★ Ours」块） |
| `A-v1对比方法总表.md` | 同内容 Markdown（§0 Ours 摘要 / §1 主表 / §2 C1 基线 / §3 主模型 / §4 臂明细 / §5 未适配） |
| `A-v1对比方法效用图.png` | 左=效用（p_c=0 与主档）+ C1 参考线；右=相对 C1 的配对差 95% CI |
| `dataset.json` | 55 臂（34 终版）+ 199 条主模型臂 + 9 条基线臂摘要 |
| `模型参与证据.md` | 逐方法参与度台账：**11 个 provider 型方法 强 9 / 中 2 / 弱 0**（另有 CO-enriched-ML 强、RRNCO 原生面 C2 补测中，见 §0 剩余待办） |
| `README.md` | §1–§12：口径、身份、复核台账、证据强度与使用限制、论文表述建议、验收清单、风险登记 |
| `participation/*.json` | 11 个方法的权重替换/未来扰动/确定性实测证据 |
| `freeze_v2_start.json` / `smoke_arm_pairing_gate.json` | 启动冻结快照 / 配对可行性实测证据 |

**已通过的独立核验**：55/55 臂重算 vs 自报值（<1e-6）；MD vs Excel 0 不一致；
README 12 项头条数字 0 不一致；合同/数据身份与旧臂逐位相同；2 天小样配对
`identity_verified=true` + `formal_adjudication=true`；批次中途冻结对账仅 1 个预期文件变化。

---

## 2. 正在运行（三班守候，均无人值守）

| 组件 | 触发条件 | 动作 |
|---|---|---|
| 服务器 tmux `xf2_launch` | 已启动 | 跑新 C1 基线（3 臂 × 3 档 × 40 天） |
| 服务器 tmux `xf2_after` | 四腿 `.done` 全含 `ALLDONE` | 幂等接线 → 跑 CO-enriched 4 臂（**上限 40 h**）→ MAPT 2 臂（需 marker；**上限 10 h**）→ 采集 → 服务端 Markdown |
| 本地 `pwsh-6`（`tools/_baseline_watch.ps1`） | 新基线 gate 落盘 | 打印 identity/超时 + 与 c1rr2 逐日对账（**污染判定**） |
| 本地 `pwsh-7`（`tools/_local_finalize.ps1`） | 服务端打印「收口完成」 | 结束冻结快照 + 漂移对账 → 重出 MD/Excel/图 → 跨格式与 README 数字校验 → **`V2批次结果.md`（含 §4 自动 PASS/FAIL 验收判定）** |
| 服务器 `xf2_cpuA/cpuB/cpuC` | 基线完成后由 `xf2_launch` 自动拉起 | CPU 腿方法 × 2 档 |
| 服务器 `xf2_gpu` | 不再跑实活 | **已改为 no-op**（只写 `ALLDONE`，编排等待逻辑不变）；GPU 腿整体搬到 3080（见 §5） |
| 3080 GPU 腿（本地编排 `tools/_gpu3080_orchestrate.ps1`） | ① 新基线 gate 落盘 ② `cc_compare` env **功能性**就绪（`ENVOK`） | 在**空闲** RTX 3080 Ti 上跑 routefinder / cada / mvmoe / rrnco × 2 档（**全部 cuda**），完成后把 8 个 `gate.json` 回传到 1003 的 `results/a1_ext_formal2/<tag>_{0,51015}/` |

**已内置的实测预期（便于判断是否卡住）**：纯排序 CO-enriched ≈1–2 min/天（1 天探针 util 1191.3、timeouts 0）；+PC-HGS ≈13.6 min/天（util 1175.3、timeouts 0）⇒ 约 9 h/臂；MAPT `config=fast` 单决策 3.8–7.6 s
（pool 30/90）⇒ 约 2.5–3 h/档；GPU 腿受他人 89% 占用影响，预计 20–30 h。
**另：`results/a1_ext_formal2/<臂>/` 目录只在**该臂完成**（写出 `gate.json`）时才出现** ——
所以目录个数是**完成计数**、不是「已启动数」；`ls | wc -l` 停在某个数上意味着「有几臂已完成」，
而不是「卡住了」。（2026-10-13 21:3x 实测确认：`symnco_51015` 完成时目录数才 26→27；
`sgbs_0` 仍在跑 ⇒ 尚无 `sgbs*` 目录。）

> ⚠️ **RRNCO 是这条腿里最慢的一个，而且它的日志看不出进度 —— 不要误判为卡死**
> （2026-10-13 20:2x–20:4x 实测）
> - **日志为什么是空的**：脚本用 `conda run -n cc_compare python …`，而 conda 4.12 会**捕获**
>   子进程输出、直到该命令结束才回吐；同时每个方法**只在两档都写完后**才写 `rrnco.done`
>   （但 `rrnco_0/gate.json` 在该档结束时就落盘了）。⇒ 「无输出 = 无进展」不成立。
> - **怎么判断真的在跑**：看 3080 上 4 个 worker 的 CPU 时间是否在涨 ——
>   实测 4 个进程在 40 min 内各累计 **≈2000–2100 s CPU**（≈85% 单核常驻），WS 各 ≈1.54 GB。
>   **RRNCO 是 CPU-bound（GPU 利用率仅 8%）**，不是 GPU 打满。
> - **✅ 实测结论（已跑完第一档）**：tier 1（`p_c=0`）于 **19:45:39 → ≈20:33（约 48 min）**
>   以 `rc=0` 完成，`rrnco_0/gate.json` 已落盘：`adjudicable=true`、`hard_feasible_rate=1.0`、
>   `fail_counts={}`、`mean_timeouts=0.0`、**`_pairing_identity.identity_verified=true`、
>   `problems=[]`、`formal_adjudication=true ×3`**、**`rrnco_accept` util = 1235.4321662609
>   与 v1 `rrnco_0_f` 逐位相同**；gate 内新基线 cond_hist = 1710.5536 与其它臂一致；
>   `solver_meta`：7761 次 `order()`、`mean_solve_time_s=1.043`、**`max_decide_s=2.687 ≤ 10 s`**、
>   `n_fail=0`；`_identity.source_stable=true` 且 7 个共享源哈希齐全
>   （`scenario_saa.py=36e08e06…`，即缺陷 F 的修复在 rrnco 臂上同样成立）。
> - **⛔ 更正一条我自己写错的预期**：先前我按 `elapsed_total_s`（20919–22160 s）估「≈5.6–6.2 h/档」
>   —— **错**。该字段是**逐日 `elapsed_s` 的求和（= 总工作量），不是墙钟**：
>   tier 1 实测 `elapsed_total_s=8266.9 s`，而 40 天逐日 `elapsed_s` 各约 155–252 s（合计正是 8266 s），
>   墙钟只有 **≈48 min**（`--workers 4` ⇒ 墙钟 ≈ 工作量/4）。**不要把 `elapsed_total_s` 当墙钟用。**
>   按此口径，两档合计约 **1.5 h**，收口侧 24–30 h 的等待窗口绰绰有余。
> - **可优化但本次不动**：rrnco 单 worker 仅 ≈1.5 GB、机器当时剩 21.6 GB，`--workers 4` 偏保守
>   （串行驱动是为缺陷 G 的内存安全设的，主要针对 provider 面那些 torch 模型）。中途重启会白丢进度，
>   故**不改**，仅记录供下次调参。
> - **进程角色（2026-10-13 20:5x 用 `wmic process get ProcessId,ParentProcessId,Name` 实测）**：
>   驱动父进程是**所有 4 个 worker 的父**（本例 PID `11380`），它自身 CPU 只 ≈0.3 s（只做编排与
>   最后汇总）；4 个 worker 才是吃 CPU 的（各 ≈1.4 GB / 数千秒）。**因此「某个 worker 的 CPU 计数
>   冻结」不等于卡死** —— 那只是它先做完了自己那份（静态分块下很常见），另外几个还在跑、
>   父进程仍存活即正常。判断真卡死要看：**是不是 4 个 worker 全部冻结且长时间不产出
>   `gate.json`**，而不是只看某一个。
> - **⚠️ 更常见的「看起来卡住」其实来自 GPU 串行（2026-10-13 20:5x tier 2 实测）**：4 个 worker
>   共享一张卡，**推理会互相排队** ⇒ 任一时刻通常只有 **1 个** worker 在动，另外 3 个 CPU 计数
>   **长时间冻结**（实测连续数轮：`26480` 在涨、`17180/21420/23036` 冻在 2069/2099/2017），
>   同时 `nvidia-smi` 显示 util 从 8% 跳到 **39%**。这正是**正常形态**，不要据此重启。
>   ⇒ 含义：对推理受限的这段，`--workers 4` **并不会带来 4× 吞吐**（有效并行度接近 1），
>   下次要么减少 worker 以省内存、要么给 worker 各自一张卡。
> - **若要干预，先知道「重跑 tier 2 是无损的」**：`rrnco_0/gate.json` 已落盘，而
>   `rrnco_51015/` **尚不存在** ⇒ 单独重跑第 2 档**不会丢掉任何已完成结果**（只需重跑
>   `_gpu3080_rrnco.cmd` 的第 2 条命令）。**介入门槛**（避免无谓重启，缺陷 G 的教训）：
>   ①4 个 worker **全部**冻结 **且** ②`nvidia-smi` util 长时间回到 ~0% **且** ③无
>   `rrnco_51015/gate.json` / 无 `rrnco.done`，**三条同时成立**才考虑重跑。
>   在此之前：本档**不在关键路径上** —— 关键路径是 `cpuB/lih` → CO-enriched → MAPT；
>   `pwsh-39` 的等待窗口 30 h、收口侧 GPU 门禁窗口 24 h（且从「收口完成」才开始计时），余量充足。

进度查看：`bash CC_Compare/tools/_batch_status.sh`、
`bash CC_Compare/tools/_progress_dump.sh`（逐日耗时）。

---

## 3. 批次完成后的动作（按 README §11 验收清单）

1. ✅ **污染判定 = PASS（已完成，2026-10-13 18:25）**：新基线 9/9 档**全部通过**，超时全面低于
   c1rr2（cond_hist `p_c=0`：0.80 次/天 vs 阈值 7.04），且身份（`contract`/`data`/`B`）与 c1rr2
   **逐字节同源**。完整对账见 **`v2_baseline_verdict.md`**。该文件同时记录两条**必须随总表一起读**
   的事实：(a) **均值稳定但逐日不可复现**（`max|Δday|` 最高 233.6，而 `|Δmean| ≤ 6.81`，正负抵消；
   根因是 10 s 硬预算下的耗时抖动）⇒ 只能比聚合量 + 逐日 cluster bootstrap CI；
   (b) **新基线本身略优**（超时更少 ⇒ 同档均值 +2.6~+6.8）= 基线平移，不改变结论，但会
   让「臂 vs 新基线」的差比「臂 vs c1rr2」小约 2–7，需在表注说明。
2. ✅ **冻结对账（已提前实测，不必等到收口）**：在批次**进行中**重录一次
   （`record_freeze_v2.py → freeze_v2_check.json`）并与 `freeze_v2_start.json` 对比：
   **29 个冻结文件，drift = 1**，唯一变化正是
   `C-VRP_.../scripts/evaluation/ordering_providers.py`（有意的 coenrich/mapt 接线；
   该接线发生在 **13:43**，而四条腿 **18:25** 才启动，因此各臂启动/结束时哈希的都是同一份
   已接线文件，`source_stable` 不受影响）。其余 **28 个文件（含全部 7 个
   `SHARED_SOURCE_FILES`）逐字节未变** ⇒ 各臂身份链成立。
   收口时 `_local_finalize.ps1` 会再录 `freeze_v2_end.json` 做最终确认。
   附注：本轮对 1003 的上传（`_formal_v2_*.sh`、`tools/*.py`）**都不在这 29 个文件里**，
   故既不会造成冻结漂移，也不会影响在跑臂的 `source_stable`。
3. ✅ **身份与裁决（已在首个落盘的 v2 臂上实测通过，2026-10-13 18:33）**：
   `results/a1_ext_formal2/attention_0/gate.json` 实测
   `source_stable=true`、**`formal_adjudication=true`×3 档**、
   `_pairing_identity.identity_verified=true` 且 `problems=[]`；`config` 里
   `baseline_from=results/a1_c1fresh_reveal_40/gate.json`（新身份合格基线）、
   `provider_device=cpu`（CPU 腿本应如此）。⇒ **v2 的核心目的**（把配对从「事后重配对证据」
   升级为「落盘 `formal_adjudication=true`」）**已在真实臂上闭环**；其余各臂按同一路径逐条核。
   ⚠️ 同一个 gate 里 `rrnco_device` 仍写着 `"cuda"`（尽管该臂是 `--solver ordering`）——
   那是**未使用的默认值**，已实测确认；故 device 判定必须按**实际命令行对应的键**取值
   （`tools/check_gpu_device.py` 即如此，`tools/check_arm_gate.py` 可打印单臂全部关键字段）。
4. **本地重出表**（若 `_local_finalize.ps1` 未跑）：`collect_compare_table.py` → `render_compare_table.py`
   → `render_compare_figure.py` → `check_table_consistency.py` → `check_readme_numbers.py`
   → `check_arm_provenance.py`（**新增**：确认每档都命中 `a1_ext_formal2`，防 v2 未生效而混入
   v1 的 CPU 设备口径）→ `check_method_coverage.py`（**新增**：方法覆盖守卫，见下）→
   `render_v2_summary.py`。
   📌 **方法覆盖守卫（2026-10-13 新增，`tools/check_method_coverage.py`）**：把目标第 (1)/(4) 项
   的「**没有方法被静默丢掉**」变成机器可查 —— A 正向（每个 `CC_Compare/` 方法目录都必须有归宿：
   结果行或「未适配」清单）、B 不自相矛盾（结果行 ∩ 未适配 = ∅，正是 2026-10-13 修掉的那类缺陷）、
   C 19 个预期 method key 齐全、D 内部三臂在 `baseline_arms`、附「未适配」依据文档真实存在且写了具体原因。
   **实测两条路径都验过**：(a) 对**旧的** `dataset.json`（v2 前）如实报 FAIL —— 缺
   `coenrich_nopchgs/coenrich_pchgs/mapt` 且旧清单的 `reason` 为空（即该守卫确实能抓到已知陈旧）；
   (b) 对**模拟 v2 收口后**的数据集报 PASS（`结果行 19 / 未适配 2 / 预期 19`）；另外用一份人为
   制造「`mapt` 同时在结果行与未适配表」的数据集验证 B 项会 FAIL。同口径检查也已内联进
   `render_v2_summary.py` 的 §4 自动判定表（第 3 行）。
   ✅ **未适配清单已修正（对应目标第 4 项「如实记录不可适配项及原因」）**：collector 原先把
   `MAPT / CO-enriched-ML / Learning-to-Delegate / PIP-constraint` **四个**一并硬编码进
   「不可适配 / 未适配」清单，而 MAPT 与 CO-enriched-ML 现在**已适配、且会产出正式臂** ——
   这会让同一方法**既出现在结果行、又出现在「未适配」表**里，自相矛盾。
   已改为只列**真正接不上**的两项，并把「原因」从「见某某文档」升级为**表内直写具体机制原因**：
   - **Learning-to-Delegate**：回归目标 = HGS 子问题距离、规模 n≥500，而 A-v1 单决策可见客户 ≤90；
     资产本身可加载（3/3 strict，MAE 0.071–0.138），缺的是可迁移到「接单」决策的语义。
   - **PIP-constraint**：单车辆 TSPTW/TSPDL，其 env 定义里 `num_vehicles`/`vehicle_id`/`capacity`
     出现 **0 次**，没有车队维度可对接 A-v1 的 15 车决策；43/48 个 `.pt` 可加载，
     但「单车辆 → 多车辆」这一步接不上。
   关键点：这两项**不是**权重/环境问题（资产都能加载），而是**机制**问题 —— 这个区分必须在表里写明。
   MD §5 与 Excel sheet「未适配方法」已同步为「方法 | 不可适配的具体原因 | 依据文档」三列，
   并已用临时 `_smoke_dataset.json` + `_smoke_render/` 做端到端实测（随后清理，不污染交付目录）。
   📌 **引用数字前必读**：`读表注意与已知限定.md`（本目录）——逐行限定（`rule_valuee λ=3` 全拒单、
   MAPT 弱介入、LIH/DeepACO 不可复现、POMO/SGBS/Omni-VRP 共用权重）、必须同时报告的量
   （`mean_timeouts`/`hard_feasible_rate`/设备）、以及与基线有关的两条（逐日不可复现、基线平移）。
   📌 **新增「参数量(M)」列（2026-10-13）**：对齐参考表（AEGIS-CD 风格）的列式。数值**全部实测**：
   11 个 torch provider 取自 `participation/<m>.json → C2_random_weights.replaced_params`；
   `rrnco` 用 `tools/param_count.py <ckpt> --bridge` 直接数 state_dict（**4,290,252 / 4.290 M**，
   需 `PYTHONPATH=<repo>/CC_Compare/RRNCO` 且套 torchrl 旧类名别名桥接）；
   `coenrich` = NumPy MLP 权重元素数（**550**）；经典求解器与规则臂无学习参数（显示 —）。
   ⚠️ 该列依赖 collector 里新增的 `PARAMS_M`，而**现有 `dataset.json` 是旧 collector 产物**
   ⇒ 必须在收口重采集后才会显示（`_local_finalize.ps1` 已含服务端重采集步骤）。
   附带修好一处**校验器脆弱点**：`check_table_consistency.py` 原先按**写死下标**取列，
   插入新列后把「原生约束」当成 util0、报出 21 处假 MISMATCH；已改为**按表头名定位列**，
   并同步修正主表 + Ours 块（MD 17 列 / Excel 32 列）在两种数据规模下均 **0 不一致**。
5. **文档同步**：README §2 主结果、§8 证据强度、§10 论文表述；工作包 §5/§7。
   **收口后必须逐条处理（已把可机械化的部分做成门禁，剩下的列成清单）**：
   - ✅ **§2 主表的 34 个数值现已全部机器核对**（2026-10-13 扩充 `check_readme_numbers.py`：
     原先只核 12 个 ⇒ myopic/POMO/SGBS/Attention/RRNCO/Sym-NCO/Omni-VRP/DeepACO/LIH/λ3
     各档值**可以静默变旧**；现覆盖 §2 全部 16 行 ×（p_c=0 + 主档），当前 `不一致条目: 0`）。
   - ✅ **「§2 该写什么」也已机械化**（2026-10-13 新增 `tools/print_readme_section2.py`）：
     从 `dataset.json` 直接打印**可粘贴**的 §2 文本 —— C1 基线行、主表行（按 p_c=0 降序、
     列式与 §2 一致）、派生差值、以及必须人工判断的 4 项提示。**收口后只跑这一条命令即可重出 §2**：
     `python CC_Compare/tools/print_readme_section2.py --data CC_Compare/results/a1_compare_table/dataset.json`
     ⇒ 即使会话提前结束，「重出 §2」也不再依赖人工推导。
   - ⚠️ **该工具首版曾算出两个错数**（若直接粘贴会污染 README），已修正并**用 README 现有数字回归验证**：
     ① 把经典求解器（OR-Tools 1300.7）也算成「外部」⇒ 报 `Ours−最好外部 = +277.3`；
        正确口径是**学习型**外部（RouteFinder 1266.2）⇒ **+311.7**（与 README 一致）；
     ② 「Ours − C1」用了 C1 **基线** 1703.7 ⇒ −125.8；而 README 用的是**该 gate 内**配对差
        （`main_comparison.maskco_minus_cond_hist`，对该 gate 自己的 cond_hist 1694.7）⇒ **−116.7**。
     现工具**两个口径都打印并分别标注**，且注明「勿混用」。这类「从数据生成文本」的工具必须
     拿现有文档回归对拍，否则会静默引入错数。
   - ⚠️ **仍需人工判断的项**（工具会在 D 段列出来）：方法条数（工具已算，进表后重跑即可）、
     「最好的学习型外部方法」是谁、Ours 行来源 gate、以及 §8/§10 的表述类改动。
   - §8 证据强度：台账已回填 RRNCO 行、改为 **强 10 / 中 2 / 弱 0**（本文件与
     `模型参与证据.md` 已同步，见上）；§10 论文表述中「13 个外部与规则对照」同①。
6. ✅ **MAPT 放行（已静态核验「批准的档位 = 实际要跑的档位」）**：`RUN_ARM_APPROVED` 存在
   （2256 B），故两档臂会跑，上限 10 h。`mapt_provider.py:74` 是
   `os.environ.get('MAPT_PROVIDER_CONFIG', 'fast')` ⇒ **默认 `fast`**，`_CFG['fast']`
   = `n_frame_eval=8, n_phantom_vehicles=0, cpu_threads=4`，类默认 `deterministic=True,
   use_tsp=True`——与 marker 批准的 5 项**逐项一致**；`_formal_v2_mapt.sh` 不设
   `MAPT_PROVIDER_CONFIG`，所以不会退化成 `full`（这正是「批准档位 vs 实跑档位」必须核的那类缺口，
   与 3080 上 `--provider-device` 被写成 cpu 同源）。
   预算依据：`device=cpu`（实测比 cuda 快：0.50 vs 0.91 s@pool90/f8），0.50 s/次 × 15 辆 =
   **7.6 s ≤ 10 s** 协议上限；开销 ≈2.5–3 h/档 ⇒ 5–6 h，落在 10 h 上限内。
   **必须随该数字一起报的代价**（marker 明载）：模型只决定排序**前 ~3 位**、其余尾部由 EDD 补全
   ⇒ 该臂实质是「EDD + 模型决定前 ~3 位」的**弱介入**，**不要**当作「MAPT 方法能力」证据；
   `n_phantom_vehicles=0` 与训练分布（15 辆）不一致；桥接不感知 TW/冷链预算/品质（由外层
   certify + C0 evaluator 强制）；value 特征上线后被中和（常数 20）；dev reward 对照**两侧都有**
   （按服务率模型胜 36.4% vs 26.9%；按 reward 最终 ckpt 负 871.0 vs 951.1、best ckpt 正 1144.4）。
7. ✅ **采集顺序守卫（已加进 `_local_finalize.ps1`）**：`_formal_v2_after.sh` 只等 1003 侧的
   `gpu/cpuA/cpuB/cpuC` 四个 marker，而 **`gpu.done` 是空操作**（GPU 腿已搬到 3080），
   3080 的 gate 由本地 `_gpu3080_orchestrate.ps1` 独立回传。⇒ 存在「服务端 `[5/5]` 采集
   早于回传」的竞态，会让 mvmoe/routefinder/cada/rrnco **静默回落到 v1 臂**（GROUP_RANK 关系），
   总表混入旧设备口径。实测该窗口很大（CO-enriched 18–20 h + MAPT 5–6 h ≈ 25 h 缓冲），
   但交付关键路径不留「很可能没事」：收口后**先等齐 8 个 `<tag>_{0,51015}/gate.json`，
   再重跑一次服务端 `collect_compare_table.py`，最后才下载 `dataset.json` 并渲染**。
   任一步失败都会打印 `GPU_GATES_TIMEOUT`，不会静默出表。
8. ✅ **参与度证据缺口已清零（2026-10-13 实跑，非计划）**：`模型参与证据.md` 原先唯一的
   `NOT_SUPPORTED` 是 **MAPT 的 C2（权重替换）**——根因是 `MAPTProvider._policy` 是官方
   `PointerTransformerPolicy` **wrapper**、不是 `nn.Module`，而脚本只扫描一层。
   `find_torch_models` 改为两层受限递归后**实跑通过**：
   `C2 权重替换 DONE`（`_policy.transformer`，替换 **1,437,187** 个参数）、
   **`order_changed_by_weights=True`**（36/40 位置变化、Spearman 0.623、first-12 重合 9/12，
   且 `set_equal_real_rand=True` ⇒ 集合仍覆盖、只是**次序**变了，属真实排序因果）。
   叠加既有 B6 `ordering_same=True` / B3 清缓存确定性 / C1 覆盖全池 / C3 vs EDD 39/40
   ⇒ MAPT 满足「强」档全部判据，由「中」升为「**强**」。
   **台账分布：11 个 learned provider 中 强 9 / 中 2 / 弱 0**（中档仅 DeepACO、LIH，
   二者清缓存两次调用不一致 = 确定性不成立）；另有 CO-enriched-ML 维持「强」。
   产物 `participation/mapt.json`（含 `order_changed_by_weights=True`）。
   **顺带更正耗时口径**：单次 `order()` = **0.536 s**，而非旧文 40.6 s——旧值来自
   「未限线程 + `full` 档（n_frame_eval=32、n_phantom_vehicles=14）」，现行默认 `config=fast`
   快约两个数量级，与 §8 的 **7.6 s ≤ 10 s** 预算自洽。本次用
   `OMP/MKL_NUM_THREADS=1 + --threads 1` 单线程跑，未与在跑臂抢核。
9. ✅ **v1↔v2 逐臂对账门禁（新增，已进 `_local_finalize.ps1`）**：`tools/check_v1_v2_agreement.py`
   对每个 v2 臂找同名 v1 终版臂（`a1_ext_extra/<name>_f`，求解器走 `a1_ext_a05e_<method>`），
   比较**本臂**逐档 utility：确定性方法容差 ±2.0（覆盖基线平移），LIH/DeepACO 因**跨次不可复现**
   放宽到 25% 相对差；v1 不存在的新臂（coenrich_*/mapt_*）报 `NEW` 而不判失败。
   **为什么必需**：PyVRP 空臂（README §13.3 缺陷 D）的 rc=0、`mean_timeouts=0`、
   `hard_feasible_rate=1.0`、`source_stable=true`、`formal_adjudication=true` **全部合格**，
   只有与 v1 同臂（909.2 / −569.8）对照才暴露 p_c=0 恰好 = 0.00。已在已落盘的 9 个臂上实跑：
   `attention_0/51015`、`ortools`（3 档）、6 个规则臂 **全部 OK**，
   `PASS: 9 个臂与 v1 逐位/同量级一致`。
10. ✅ **GPU 腿身份复验 = PASS（2026-10-13 实测通过）**：重启后的首个新臂
   `a1_ext_formal2_3080/mvmoe_0/gate.json` 实测 **`source_stable=true`**、
   `contract=e25a12104b20c3ea` / `data=8767a03d787c0e0f` / `meta=72a805fd5bc0b2b7`（与基线**逐字节相同**）、
   **`_pairing_identity.identity_verified=true`（`problems=[]`）**、**`formal_adjudication=true`×3 档**、
   `provider_device=cuda`，且 `ordering_accept util=1257.67`（**非 0.00 ⇒ 不是空臂**）。
   **并与 v1 同臂逐位一致**：v1 `a1_ext_extra/mvmoe_0_f` 的 `ordering_accept` 也是 **1257.67**
   （`to/day=0.0`、`hfr=1.0`）—— 只是它的 `identity_verified=False`
   （`reason=baseline_identity_missing`）。
   ⇒ 两个结论：(a) 共享文件修复**恢复了跨机行为一致**；(b) v2 相对 v1 **只升级了身份链、没有改变行为**。
   **背景（缺陷 F）**：首轮四臂 `identity_verified=False`（`problems=['shared_source_sha256_mismatch']`），
   根因是 3080 源码从**本地工作区**推的，而本地对 `scenario_saa.py` 落后 1003
   （1003=36e08e06，本地/3080=4e47b99f），**7 个共享文件里只有它不同**；
   已从 1003 拉取正确文件、推到 3080（核实哈希=36E08E06）、清干净进程、清空输出与 marker、
   用**顺序**驱动重跑（README §13.3 缺陷 G 记录了重启未清干净导致的 OOM）。
   **仍待**：其余 7 个 GPU 臂落盘后同样过 `check_arm_gate.py` / `check_gpu_device.py` /
   `check_v1_v2_agreement.py` 三道门禁。
   教训：**「本地副本」≠「权威副本」**——涉及冻结/共享文件时必须以 1003（或显式指定的一端）
   为基准，并用 `dump_tree_hashes.py` / `dump_shared_source.py` 做全量哈希比对。
11. ⚠️ **已知缺口（如实登记，非阻塞）：RRNCO 没有「权重参与」证据**。`模型参与证据.md` 的
   C1/C2/C3 harness 按 `--provider/--provider-class` 装载权重，而 **RRNCO 是原生 solver**
   （`--solver rrnco`，不在 `_REGISTRY`），故它**不在**「强 9 / 中 2 / 弱 0」那 11 个 provider 里。
   需要另写一个针对 `dcc_rh_v4/rrnco_backend.py` 的 C2（加载 `epoch_199.ckpt` 策略 → 按 std
   扰动权重 → 重跑同一子问题 → 比较返回排序）。**当前未做**。不影响 RRNCO 臂的**身份与可裁决性**
   （那由 `pairing_identity` 与 `formal_adjudication` 保证），只影响「模型是否真的在起作用」这一条
   证据强度；引用 RRNCO 时不要与他人并列声称「已验证权重因果」。
   **可行性已勘（2026-10-13）**：入口明确——`RRNCOPreferenceProvider(config).order(sp)` 返回客户真实
   id 的偏好排序（`rrnco_backend.py:454`），权重替换可只针对其内部策略网络。但 `order(sp)` 的输入是
   **`sp`（SubProblem）**，而 SubProblem 必须由 `dcc_rh_v4/subproblem.py` 从公共
   `DecisionView` 构造（不是 `verify_provider_participation.py` 那种 mock 子问题）⇒ 该 C2 需要一个
   **能造出合法 `DecisionView` 的小驱动器**（可复用 `dcc_rh_v4/tests/testutil.py` 的 duck-typed
   view 与 `test_late_reveal_integration.py` 的真实 `StrictOnlineEnv` 路径）。
   ⇒ 属**中等工作量**（约 3–5 步），故本轮**不顺手做**：它对交付物的**有效性**无影响，
   只补一条证据；优先把算力留给主链（腿 → CO-enriched → MAPT → 采集 → 出表）。

---

## 4. 重跑命令速查

```bash
# 全量重启批次（幂等）
bash CC_Compare/_formal_v2_start.sh
# 追加腿单独跑
bash CC_Compare/_formal_v2_coenrich.sh
# 收口（会自己等四腿完成）
tmux new -d -s xf2_after 'bash CC_Compare/_formal_v2_after.sh > /tmp/xformal_v2/after.log 2>&1'
```

---

## 5. 3080 GPU 腿：启动前拦截到的两个缺陷（2026-10-13）

用户指示「把 GPU 腿整体搬到 3080」后，**在真正启动之前**逐项核对，拦下两个会让总表失真的缺陷
（完整记录见 `README.md` §13.2）：

**缺陷 1（设备口径）**：生成的 4 个臂脚本把所有 provider 都写成 `--provider-device cpu`，
而 v1 这条腿的**终版（`_f`）臂八档全部是 cuda、`mean_timeouts=0.00`**（`tools/check_gpu_device.py`
实测；routefinder/cada/mvmoe 看 `provider_device`，rrnco 看 `rrnco_device`）。
`CC_Compare/setup_envs.sh:18-22` 也明确要求这些方法「必须 CUDA torch」。
⇒ v2 若用 cpu 就是**无理由偏离 v1 口径**，且 10 s 预算是硬约束，provider 因设备退化而超时
等于主动削弱最强外部臂（RouteFinder）。故 4 个 provider 在 v2 统一走 **cuda**，逐臂照旧报告
`mean_timeouts`。

⚠️ **读数陷阱（已固化成工具）**：`results/a1_ext_extra/` 下同名方法有**两套**臂——非 `_f`
（更早、已被取代）与 `_f`（终版、总表实际使用）。**只有 `_f` 是正式口径**：非 `_f` 的
`cada_0`/`cada_51015` 记的是 `provider_device=cpu`、`mean_timeouts=7.60/32.74`（本地副本），
**不**代表 v1 终版。另：cada 的 gate 里 `provider_device=cpu` 与另一处 `cuda`（别处默认值）
同时存在，判定必须按**实际使用的键**取值，不能只搜「出现过 cuda」。

**缺陷 2（驱动面）**：`--provider rrnco` **根本无法启动**。RRNCO 不在
`ordering_providers.py::_REGISTRY`（只有 10 项），`CC_Compare/RRNCO/a1_accept_v1/` 下只有原生
driver `run_formal_rr.sh`，真实口径是 `--solver rrnco --rrnco-ckpt ... --rrnco-device cuda`。
写成 `--provider rrnco` 会直接 `SystemExit: unknown --provider`。

**根因（旧 env 为何是 CPU 版）**：`tools/_setup_cc_gpu_3080.cmd` 先装 `torch==2.4.1+cu121`，
紧接着 `pip install rl4co==0.6.0` —— rl4co 要求的 torch 更高，pip 直接把 CUDA torch 换成 PyPI 的
CPU build（日志实锤 `Successfully installed … torch-2.14.1 …` / `cuda False`）。
**修正**：新建 `cc_compare`（py3.11 + `torch==2.11.0+cu128` + `rl4co==0.6.0`），对齐 1003 的
`/home/hzeng/envs/cc_compare`（该路径即 1003 这条腿的权威解释器）。

**修正后的启动链**（全部就绪，等基线）：
1. `tools/_setup_cc_compare_3080.cmd`（**先 CUDA torch 后 rl4co**，末尾强制校验 `cuda.is_available()`）；
2. `tools/gen_gpu3080_scripts.py` 双模板 → `tools/_gpu3080/_gpu3080_{mvmoe,routefinder,cada,rrnco}.cmd`
   （provider 面 3 个 + RRNCO 原生面 1 个，全部 cuda）；
3. `tools/_gpu3080_orchestrate.ps1`：等基线 → 等 `ENVOK`（`tools/_check_cc_compare.cmd`
   功能性门禁，**不用** `.done` 标记——建环境脚本无论成败都会写它）→ 清旧 `.done` → WMI 并行起 4 个
   → 等 4 个 `.done` → 8 个 `gate.json` 回传到 1003；
4. 预检已通过：4 个 checkpoint（51.6/20.1/41.3/15.3 MB）、`rrnco_accept_replanner.py`、
   `dcc_rh_v4/rrnco_guided_adapter.py`、`dcc_rh_v4/rrnco_backend.py`、`rrnco` 包、
   3080 版 `ordering_providers.py`（含 mvmoe/routefinder/cada 三项）均在位；
   3080 = 16 核，4 方法 × `--workers 4` 与核数匹配。

**运维坑（会浪费大量时间，务必记住）**：**`conda run` 会捕获子进程的 stdout/stderr 并在其退出时
才一次性吐出**——所以一个 5–10 分钟的 `pip download` 与「卡死」在日志上**完全同形**。本次因此
误判过一次「卡住」并重启。凡需要实时观测的 3080 长任务，一律用
**`conda run --no-capture-output`**（`tools/_setup_cc_compare3.cmd` 即是修正版；带 `-v` 可看到
`Downloading torch-2.11.0+cu128 ... (2753.1 MB)` 这种逐行进度）。
另注：外部臂的 driver（`run_a1_external_accept.py`）**只在结束时打印一次报告**、不写逐日进度文件，
因此臂运行期的存活判断要靠 `nvidia-smi` 利用率与 python 进程 CPU 时间，不能指望日志滚动。

**第二个运维坑：pip 的单流下载会静默卡死，用 curl 代替。** 实测同一台 3080 上：

| 通道 | 实测速率 | 2.75 GB 需要 |
|---|---|---|
| `pip install torch==2.11.0+cu128`（`--index-url .../cu128`） | **0 字节/多分钟**（卡死） | — |
| `curl` 从 `download.pytorch.org`（`-C -` 可续传） | **10.2 MB/s** | ≈4.5 min |
| `mirrors.aliyun.com/pytorch-wheels`（同一个 whl，Content-Length 完全一致） | **0.29 MB/s** | ≈2.5 h |

⇒ 结论：**这台机器到大 wheel 的 pip 下载不可靠，但那不是带宽问题**。可行做法是
`tools/_setup_cc_compare5.cmd`：用 curl（`-L -C - --retry 5 --retry-all-errors
--speed-time 60 --speed-limit 300000`，外层再套 15 次续传循环）**先落到本地文件并校验字节数
（`2753148611`）**，再 `pip install --no-cache-dir <本地 whl>`。阿里云镜像虽同名同大小但太慢，
不要用。

**第三个运维坑：收口 watcher 会被「陈旧的 收口完成」骗到，已加新鲜度守卫。**
`_local_finalize.ps1` 原先只 `tail -3 after.log | grep 收口完成`。但 `after.log` 在流水线重启时被
`>` **截断重写**，watcher 若在截断前读到上一轮遗留的最后几行，就会**立刻误判流水线已完成**，
继续走完整条收口链并写出一份「全 FAIL」的 `V2批次结果.md`。
**2026-10-13 实际踩到**：17:27 生成的那份摘要判定「v2 臂未采集 = FAIL / 缺 freeze 快照 = FAIL、
总判定 FAIL」，而四条腿 **18:25** 才启动——该文件是**完全陈旧的**，却是一份会被当真的交付物。
**处置**：(1) 把该文件改名为 `V2批次结果.STALE_premature_1727.md` 留证（收口时会重新生成正确的
`V2批次结果.md`）；(2) 给 watcher 加**新鲜度守卫**——只认 `after.log` 的 mtime **大于 watcher
启动时刻**的 收口完成，否则打印「忽略陈旧的 收口完成」并继续等（已实测：mtime 1791887189 <
start 1791887816 → 正确拒绝；脚本 `Parser::ParseFile` 语法自检 PARSE_OK）。
**教训**：任何「盯日志关键字」的守护进程都要防陈旧匹配，否则会在重启边界上产生**看起来权威的
错误结论**。

**第四个运维坑：万一 `xf2_after` 会话没了（服务器重启 / 误杀），恢复是幂等的一条命令。**2026-10-13 21:2x 实测确认两个恢复入口都在且路径正确（`cd` 到仓库根 + 仓库根相对路径，符合
本文件 §13.3 那次全家族扫描的结论）：
- **只挂了收口编排** → `bash CC_Compare/_formal_v2_after_start.sh`（幂等：kill 再 new `xf2_after`，
  日志写 `/tmp/xformal_v2/after.log`）。⚠️ 它会用 `>` **截断** after.log —— 这正是上面第三个坑
  存在的原因（收口 watcher 的新鲜度守卫会正确地把旧 `收口完成` 判为陈旧并继续等）。
- **腿也要重跑** → `bash CC_Compare/_formal_v2_legs_only.sh`（幂等，已各臂写好 `.done` 时不会重复算）。
- 注意：**收口编排只等 1003 侧四个 marker**，GPU 腿的 8 个 gate 由本地 `_gpu3080_copyback.ps1`
  独立回传 —— 重启编排**不会**重新搬 gate，但 `_local_finalize.ps1` 会先等齐 8 个再采集，
  所以即使 gate 后到也不会混入口径。
  **✅ 顺带核过一处关键耦合（2026-10-13 21:4x）**：本地收口整条链的**触发条件**是
  「`after.log` 里出现 `收口完成`」。实测 `_formal_v2_after.sh` 的**最后一行**（第 115 行）正是
  `echo "== 收口完成；本地执行 render_compare_table.py 重出表格 =="`，与 `_local_finalize.ps1`
  的 `-match '收口完成'` **逐字匹配** ⇒ 触发链完好。（这类「等一个字符串、而对方改了字」的耦合
  一旦断掉，本地收口会**静默空等 72 h**，所以值得单列一条核验。）
  **附：怎么正确数「有几个收口进程」**（2026-10-13 21:3x 实测踩到自己的误报）：
  用 `Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*_local_finalize*" }`
  会**多报** —— ①它会把**harness 的包装 pwsh** 也算进来（包装进程的 `-Command` 文本里含脚本路径），
  ②**查询进程会匹配自己**（过滤串出现在自己的命令行里）。实测「3 个」其实只有 **1 个**真身
  （真身的命令行形如 `pwsh.exe -NoProfile -File CC_Compare\tools\_local_finalize.ps1`，
  且父进程是包装 pwsh）。⇒ 判定重复应当**按父子结构与 `-File <脚本>` 精确匹配**，
  不要因为一个子串计数就误判有僵尸进程而去杀重启（那是无谓 churn）。
