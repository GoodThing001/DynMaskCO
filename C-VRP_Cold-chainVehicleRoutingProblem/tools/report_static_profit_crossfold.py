"""Create the completed descriptive report and explicit formal-readiness checklist."""
import csv
import json
import statistics
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E


def main():
    out=E/'results/static_delivery/algorithm_crossfold_20261021'
    audit=json.loads((out/'crossfold_audit.json').read_text(encoding='utf-8'))
    assert audit['status']=='COMPLETE_AUDITED_DEVELOPMENT_PANEL'
    rows=list(csv.DictReader((out/'paired_differences.csv').open(encoding='utf-8-sig')))
    conclusions=[]
    for fold in range(4):
        group=[r for r in rows if int(r['fold'])==fold]
        for method in ('alns','vns'):
            values=[float(r['base_minus_'+method+'_U']) for r in group]
            conclusions.append(dict(fold=fold,contrast='base-minus-'+method,n=len(values),
                mean_U=statistics.mean(values) if values else None,wins=sum(x>1e-7 for x in values),
                ties=sum(abs(x)<=1e-7 for x in values),losses=sum(x< -1e-7 for x in values)))
    readiness=[
        dict(item='72项冻结与780项只读源码',status='PASS',detail='独立SHA核验；不改模型、原数据、几何、物理参数和评价器'),
        dict(item='本轮固定配方与折内角色',status='PASS_WITH_EXCLUDED_DEVIATION',detail='dev17训练精度偏差已排除；新dev20恢复default训练/highest推理，旧失败及额外预算不退款'),
        dict(item='141次开发求解和独立审计',status='PASS' if not audit['failures'] else 'FAILURES_RETAINED',detail='47个本折validation实例×3方法，包含复用折0基础版4例；非正式外层测试'),
        dict(item='独立于基础适配版的改进方法',status='MISSING',detail='当前拟提出方法与基础适配版相同，尚无独立改进方法；D未被证实有效'),
        dict(item='冻结假设/方法清单差异',status='UNRESOLVED',detail='原计划拟提出方法优于基础适配版的假设目前缺少独立处理，正式测试前须具体修订并另行锁定'),
        dict(item='历史数据可见性与推断身份',status='UNRESOLVED',detail='四组几何均已开发可见；重新训练和角色门禁不能恢复未见数据身份；需要明确条件性推断范围或真实独立外部验证的新协议'),
        dict(item='ALNS基线资格',status='SAME_OBJECTIVE_FIXED_FRAMEWORK_ONLY',detail='固定官方框架、原生同目标算子和60秒有效incumbent；单配置不证明最优调参或SOTA强度'),
        dict(item='VNS强基线资格',status='NOT_ESTABLISHED',detail='当前实现为随机四邻域严格改进，未具备文献对应完整VND/扰动复现证据；保留历史vns身份与负结果'),
        dict(item='资源与总实测时间',status='PASS_WITH_LIMITATIONS',detail='单逻辑CPU求解，神经单GPU，原始资源/计时记录；共用服务器，采样峰值为下界；折0历史神经完整加载及峰值缺失，不能补造'),
        dict(item='正式方法与检查点锁',status='NOT_READY',detail='需要独立改进方法、全部消融清单、实际源码/依赖/精度/教师规则与每折检查点清单在正式测试前封存'),
        dict(item='正式10次训练与测试矩阵',status='NOT_STARTED',detail='正式101—110种子及outer-test仍关闭；不能把本轮单开发种子成绩充当正式结果')]
    summary=dict(status='COMPLETED_DEVELOPMENT_REFERENCE_NOT_FORMAL_METHOD_FREEZE',contrasts=conclusions,
        independent_proposed_method=None,formal_ready=False,readiness=readiness)
    (out/'readiness.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    lines=['# v3固定配方跨折开发结果','',
        '这是单个开发种子1000、四个已有可见几何上的描述性验证，不是正式外层测试。尚无独立改进方法；D仍是候选。',
        '', '|折/验证几何|方法|净效益U|品质价值损失U|距离km|制冷U|车辆数|可行率|失败/缺失率|实测秒|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    names={0:'C2',1:'R',2:'RC',3:'C1'}
    for r in audit['fold_summary']:
        vals=[r[k] for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','feasible_rate','failure_or_missing_rate','total_measured_s')]
        lines.append('|'+str(r['fold'])+'/'+names[r['fold']]+'|'+r['method']+'|'+'|'.join('缺失' if x is None else f'{x:.4f}' for x in vals)+'|')
    lines+=['','|几何等权宏平均|净效益U|车辆数|实测秒|','|---|---:|---:|---:|']
    for r in audit['geometry_macro']:lines.append(f"|{r['method']}|{r['net_benefit_U']:.4f}|{r['used_vehicles']:.3f}|{r['total_measured_s']:.6f}|")
    lines+=['','|折|基础版减比较方法|平均差U|胜/平/负|','|---|---|---:|---|']
    for r in conclusions:lines.append(f"|{r['fold']}|{r['contrast']}|{r['mean_U']:.4f}|{r['wins']}/{r['ties']}/{r['losses']}|")
    lines+=['','固定配方的跨几何稳定性必须逐折判断，宏平均正收益不代表每折或每例都赢。未按本轮结果追加训练、参数或模块。',
        '', '逐实例、1/10/60秒、分解与差值见 `per_instance.csv`、`anytime.csv`、`paired_differences.csv`；独立路线时刻、品质与金额详见 `independent_route_details.json`。',
        '', '训练记录：每折1440步，教师数120/54/162，对应等效遍历12/26.666667/8.888889；实际耗时、检查点、加载/预热和采样内存见 `crossfold_audit.json` 的training及jobs。',
        '', 'dev17误用highest训练，退出130、无验证结果，检查点和日志保留且排除；折1按两次尝试保守计2/12。修正为原dev09的default训练，推理highest。其余折与所有经典方法无事后选参。',
        '', 'dev17额外失败尝试的实测时长与采样峰值单列于审计的excluded_nonconforming_attempt；不摊入成功训练的吞吐量。折0历史单模型训练时长缺失，不把包含多模型的dev09总上限充当其训练耗时。',
        '', '严格预算只接纳60秒内完成硬约束和独立审计的候选。越界原子操作和收尾审计不算有效搜索收益，但计入总实测时间；加载/训练集预热单列，原始实例解析/评价器构建和序列化在求解时钟外。',
        '', '当前ALNS与原生VNS是同目标固定配置比较。ALNS框架固定不等于充分调优；VNS为随机四邻域改进，尚不能认定为完整强VNS复现。OR-Tools/PyVRP距离目标成绩没有混入。',
        '', '共享服务器资源门槛不等于全机独占。采样RAM/显存为观察峰值；折0历史神经峰值缺失。ALNS原框架可能记录exp溢出警告，保留原日志，不能据此声称已修改上游；所有计入的目标和路线仍须有限且独立重算。',
        '', '正式就绪清单：','']
    for r in readiness:lines.append(f"- **{r['status']}：{r['item']}**。{r['detail']}。")
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(contrasts=conclusions,formal_ready=False),ensure_ascii=False))


if __name__=='__main__':main()
