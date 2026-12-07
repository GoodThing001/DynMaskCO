# 50/60 条件开发分支

准备状态 PREPARED_CONDITIONAL。数值启动0，服务器连接0。共享父目录 authorization.json 的18000秒总预算与2026-11-15T13:03:50Z截止。

E0使用C55、LABELLED及原扩展重插；EJECTION使用C50、LABELLED及原扩展重插，再追加最多2秒SWAP。两臂均截止于原搜索起点+60秒，ALNS为60秒。自定义pilot_worker.py按臂设置骨干时间、源状态资格及历史偏移，stage_plan.py从本目录复制该worker。

开发矩阵为11个XTW几何、种子13400/13401、三臂，共66单元。阶段上限6000秒，工作器5388秒（600加载、66×68单元、300后审计），外壳5448秒，资格180、回收300、观察汇报72。全局另保留200秒关账。

启动入口为本目录dispatch.py dev。入口须先满足父dev/summary.json为COMPLETE且STOP_DEVELOPMENT，父schedule_screen/probe/summary.json为COMPLETE、SCHEDULE_SCREEN_COMPLETE、selected=S50且全部exploratory_selection_checks为真，local_acceptance.json为PASS，全局剩余至少6200秒。

门槛为相对ALNS几何均值≥25 U且至少8/11改善；相对E0均值≥15 U且至少6/11改善、最差≥−25 U。种子内先平均，再对几何等权。通过标记RUN_CONFIRMATION，失败STOP_DEVELOPMENT。本目录包含dev及有条件confirm矩阵。

人工clock验收10项PASS，验证E0保持55、EJECTION为50、统一60秒截止、偏移与源资格、迟到拒绝、自定义worker包装及66单元预算绑定。local_plan为仅本地组包的证据。

## 条件独立确认

50秒分支开发 COMPLETE 且 RUN_CONFIRMATION 后，使用 n153/157/162/167/172/176/181/186/190/195 十个封存几何、种子13500/13501、三臂，共60单元。E0保持55秒骨干、候选50秒骨干、ALNS60秒。候选源文件须逐字节等于本目录dev已提交版本。

确认阶段上限5520秒，工作器4980秒（60×68+600加载+300后审计），外壳5040秒、资格180、回收300，全局另预留200秒。核心严格请求940,000,000，四池合计943,364,000，前向尝试600,002。

确认入口为dispatch.py confirm。激活检查读取同目录dev/summary.json及confirm_acceptance.json，所需全局余额至少5720秒。确认门槛为相对ALNS均差≥25 U、至少7/10改善、几何整簇bootstrap 95%描述区间下界>0；相对E0均差≥15 U、至少6/10改善、最差≥−25 U。

本方案为50秒条件分支的两种子确认版本。父目录55秒开发分支若通过，仍使用其原三种子、90单元确认配方。confirm_acceptance.json记录8项人工clock、映射和预算验收，真实新几何评价及候选生成均为0。
