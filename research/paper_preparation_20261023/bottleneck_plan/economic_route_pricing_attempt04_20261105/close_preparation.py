"""Close the local preparation record without invoking the dispatcher."""
import datetime as dt
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def write(name, value):
    with (HERE / name).open('x', encoding='utf-8', newline='\n') as stream:
        if isinstance(value, str):
            stream.write(value)
        else:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')


def main():
    started = json.loads((HERE / 'preparation_started.json').read_text(encoding='utf-8'))
    acceptance = json.loads((HERE / 'LOCAL_ACCEPTANCE.json').read_text(encoding='utf-8'))
    if acceptance['tests_run'] != 7 or acceptance['errors'] or acceptance['failures']:
        raise RuntimeError('local acceptance incomplete')
    elapsed = (time.monotonic_ns() - started['started_monotonic_ns']) / 1e9
    if not 0 <= elapsed <= 600:
        raise RuntimeError('local preparation envelope exceeded')
    cumulative = 7017.930 + elapsed
    remaining = 39600 - cumulative
    effective = remaining - 35.188
    ledger = {
        'status': 'LOCAL_ACCEPTANCE',
        'authorization_status': 'PREPARED_NOT_AUTHORIZED',
        'remote_qualification': 'PENDING',
        'closed_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'engineering_actual_s': elapsed,
        'engineering_measurement': 'monotonic elapsed from preparation_started to local artifact closure; includes test and documentation preparation',
        'engineering_limit_s': 600,
        'historical_debit_s': 7017.930,
        'historical_preparation_actual_s': None,
        'historical_preparation_upper_debit_s': 2386,
        'historical_source': '../ssh_access_admission_20261105/activity_close.json',
        'total_limit_s': 39600,
        'cumulative_debit_s': cumulative,
        'remaining_total_s': remaining,
        'locked_unused_engineering_s': 35.188,
        'remaining_usable_s': effective,
        'future_stage_limit_sum_s': 30089.429,
        'unallocated_reserve_s': effective - 30089.429,
        'qualification_limit_s': 689.429,
        'remote_connections': 0, 'real_instances_read': 0, 'weights_loaded': 0,
        'numeric_launches': 0, 'active_scopes_created': 0,
        'tests_passed': 7, 'matrix_started': 0, 'matrix_total': 380,
    }
    disabled = {
        'enabled': False, 'status': 'PREPARED_NOT_AUTHORIZED',
        'entry': str(HERE / 'dispatch.py'),
        'tool_request': str(HERE / 'EXEC_TOOL_REQUEST_DISABLED.json'),
        'approval_file': str(HERE / 'authorization_attempt04_PENDING.json'),
        'authorization': 'AUTHORIZED_ECONOMIC_ROUTE_PRICING_ATTEMPT04_ONCE',
        'engineering_ledger': str(HERE / 'activity.json'),
        'checkpoint_id': 'f0_r0', 'train_seed': 2000, 'steps': 1440,
        'checkpoint_permission_object': '<catalog remote_directory>/checkpoint.json',
        'matrix': str(HERE / 'matrix_380_DISABLED.csv'),
        'matrix_rows': 380, 'role': 'train', 'fold': 0,
        'search_seeds': [8100, 8101], 'arms': ['B60', 'G', 'P', 'Z', 'ALNS60'],
        'remote_project': '/home/hzeng/project/MASKCO-Main',
        'remote_package': '/home/hzeng/project/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt04_20261105',
        'remote_output': '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_route_pricing_20261104/attempt04',
        'local_output': r'D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\results\static_delivery\economic_route_pricing_20261104\attempt04',
        'budget': ledger,
    }
    if Path(disabled['approval_file']).exists() or (HERE / 'execution_activity_attempt04.json').exists():
        raise RuntimeError('unexpected execution authorization or activity')
    report = f'''# attempt04 本地工程验收

状态：PREPARED_NOT_AUTHORIZED / LOCAL_ACCEPTANCE。远端资格PENDING。

7项针对性无数据验收全部通过；测试禁止真实网络连接。外部工作目录入口、预算传递、路径身份、连接失败、工作器非零退出、截止停止、打包失败和共用回收截止均由人工替身覆盖。既有矩阵、配方及定价、主问题、判定、回收算法文件保持与来源包一致。无真实实例、权重、前向、搜索或远端连接。

## 入口与权限

实际入口为[dispatch.py](dispatch.py)。未来一次调用的完整工具参数见[EXEC_TOOL_REQUEST_DISABLED.json](EXEC_TOOL_REQUEST_DISABLED.json)，连续指令见[CONTINUE_DISABLED.txt](CONTINUE_DISABLED.txt)。工具层必须require_escalated，使用D:\\AA_Py\\A_Anaconda\\python.exe；PowerShell字符串中的设置不能替代工具审批。当前未创建批准文件、执行活动、ACTIVE scope或正式数值输出目录。

远端使用POSIX绝对路径，attempt04与旧输出隔离。checkpoint许可对象为归档f0_r0目录下checkpoint.json，身份为2000种子、1440步。SSH_ACCESS_PASS仅支持通信路径可用；远端依赖、资源、checkpoint可读性及实际传输仍由获准后的唯一资格阶段判定。

## 费用

| 项目 | 秒 |
|---|---:|
| 历史扣账 | 7017.930 |
| 本次准备实测 | {elapsed:.3f} |
| 累计扣账 | {cumulative:.3f} |
| 总保护 | 39600.000 |
| 总剩余 | {remaining:.3f} |
| 旧工程未用额度，禁止转用 | 35.188 |
| 后续可用 | {effective:.3f} |
| 后续各阶段上限之和 | 30089.429 |
| 未分配余量 | {effective - 30089.429:.3f} |

精度及测量边界见[activity.json](activity.json)。历史准备实耗UNKNOWN保持；2386秒上界已包含在历史扣账中。资格池仅余689.429秒；打包、下载和报告共享1800秒。未来调度按实际新活动扣账，旧35.188秒不转入数值阶段。

## 失败回收与结论边界

首次失败、工作器退出码、回收失败分别保留；未创建远端输出时不伪造回收。已有远端原件时只确认自有工作器停止并回收，不恢复业务计算。下载、审计、费用闭合或判定不完整均为NOT_COMPLETE；完整后按原decision.py判断，不补种子或改门槛。

本地人工分支验收不能证明未来远端不会发生资源或工程故障。本次通过的具体范围为入口、预算及回收契约；远端资格仍待一次性实检。没有改变METHOD_FINAL、12份终点、16/5/4/4、旧STOP、正式测试关闭或监控PAUSED状态。
'''
    write('execution_DISABLED.json', disabled)
    write('README.md', report)
    write('RESULTS.md', report)
    write('activity.json', ledger)
    print(json.dumps(ledger, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
