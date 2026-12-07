"""Collect environment metadata and publish references to this stopped campaign."""
import datetime as dt
import json
from pathlib import Path
import shlex
import time
import contextual_removal_transport as t

OUT=t.LOCAL
begin=time.perf_counter();c=t.connect()
try:
    code="import importlib.metadata as m,json,platform; from pathlib import Path; r=Path("+repr(t.REMOTE)+"); print(json.dumps(dict(python=platform.python_version(),platform=platform.platform(),versions={n:m.version(n) for n in ('numpy','scipy','jax','jaxlib','flax','optax','psutil')},collection='postrun metadata, same frozen Python environment; no numeric execution',exit=(r/'run.exit').read_text().strip())))"
    metadata=json.loads(t.execute(c,code));t.save(OUT/'environment_metadata.json',metadata)
finally:c.close()
summary=t.read(OUT/'summary.json');state=t.read(OUT/'campaign_state.json')
summary['environment_metadata']=metadata
summary['costs']['postrun_metadata_seconds']=time.perf_counter()-begin
summary['costs']['end_to_end_delivery_s']=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(state['budget_clock_start_utc'].replace('Z','+00:00'))).total_seconds()
summary['missing_measurements']=['individual failed resource-probe2 elapsed time','separate independent-audit stopwatch','exclusive GPU memory peak','per-task energy']
t.save(OUT/'summary.json',summary)
catalog=[]
for version in ('V1','V2'):
    fits=t.read(OUT/f'remote/outputs/{version}/fits.json')
    for case in ('r101','r201','rc101','rc201'):
        for arm in ('C','N','S'):
            entries=[r for r in fits if r['holdout']==case and r['arm']==arm]
            catalog.append(dict(version=version,target_case=case,arm=arm,ensemble='equal mean of two score*training-scale predictions',
                status='STOPPED_NOT_APPROVED_FOR_ONLINE',members=[dict(seed=r['seed'],scale=r['scale'],updates=r['updates'],
                    path=str(OUT/f'remote/outputs/{version}/models/{case}_{arm}_{r["seed"]}.npz')) for r in entries]))
t.save(OUT/'model_catalog.json',dict(models=catalog,inference_module=str(t.E/'scripts/static_profit/contextual_removal_model.py'),
    function='ensemble([(parameter_dict, training_scale),...], x[N,10,16], z[N,10], arm)',
    npz_parameter_keys=['w1','b1','w2','b2','w3','b3','w4','b4'],METHOD_FINAL_replaced=False))
readme=(OUT/'RESULTS.md').read_text(encoding='utf-8')
readme+='\n## 推理接口与环境\n\n`model_catalog.json`逐件列出V1/V2、目标实例、C/N/S及6100/6101两根的路径和训练侧尺度。参数键为w1/b1/w2/b2/w3/b3/w4/b4；`contextual_removal_model.ensemble`对两根分数乘各自训练尺度后等权平均。输入`x`为N×10×16，`z`为N×10。全部模型保留STOP身份，四个留出模型不是全数据重拟合的部署模型。\n\n'
readme+='同一服务器Python环境的运行后包元数据：'+json.dumps(metadata,ensure_ascii=False)+'。该读取不调用数值模型。\n'
readme+=f'\n交付端到端保守实耗{summary["costs"]["end_to_end_delivery_s"]:.1f}秒，低于8小时。第二次启动资源探测的独立耗时未捕获，保留null；其时间包含在端到端实耗内。\n'
(OUT/'RESULTS.md').write_text(readme,encoding='utf-8')
project=t.E/'项目当前状态.md';old=project.read_text(encoding='utf-8')
entry='> **状态条件化经济移除campaign：COMPLETE / STOP_CONTEXTUAL_REMOVAL_TWO_VERSION_RULE。** V1/V2相对随机的归档接受机会分别+0.952585/+0.234530U，正差实例2/4、1/4，均未过原离线门槛；按合同连续完成48拟合/19200更新及512补标签后停止，60秒开发/确认未启动。470个不同端点、18932条路线独立复算通过；81输出下载SHA、98载荷身份通过。METHOD_FINAL、12终点、基础16/5/4/4及旧STOP保持；本train-only实耗单列，validation新增0、正式测试关闭、监控PAUSED，无提交推送。[完整报告](results/static_delivery/contextual_removal_campaign_20261027/RESULTS.md)。\n\n'
if entry not in old:project.write_text(entry+old,encoding='utf-8')
state['delivery_ready']=True;state['delivery_end_to_end_seconds']=summary['costs']['end_to_end_delivery_s'];state['full_report']='RESULTS.md';t.save(OUT/'campaign_state.json',state)
print(json.dumps(dict(status='DELIVERY_READY',environment=metadata['versions'],end_to_end_seconds=summary['costs']['end_to_end_delivery_s'])))
