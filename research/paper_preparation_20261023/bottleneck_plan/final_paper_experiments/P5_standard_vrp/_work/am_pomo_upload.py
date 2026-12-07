# -*- coding: utf-8 -*-
'''上传 AM 与 POMO 作者仓库代码 + 两个权重到远端 ext_repos/。

保持相对路径：
  ext_repos/AttentionModel/...            （本地 AttentionModel 仓库内容）
  ext_repos/POMO/README.md                （POMO 仓库顶层说明）
  ext_repos/POMO/NEW_py_ver/...           （本地 CC_Compare/POMO/NEW_py_ver 内容）

排除：.git/.gitignore 之外的无关文件（images、*.ipynb、历史适配目录 a1_accept_v1、
非本任务权重（AM pretrained 除 cvrp_100 外、POMO TSP 权重）、jpg、测试数据 pt）。
上传后远端 sha256sum 核验关键文件。用法：python -B am_pomo_upload.py
'''
import hashlib
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
EXT_REPOS = P5 + '/ext_repos'

AM_LOCAL = ROOT / ('C-VRP_Cold-chainVehicleRoutingProblem/archive/'
                   'cc_compare_reorganization_20261021/legacy/CC_Compare/AttentionModel')
POMO_LOCAL = ROOT / ('C-VRP_Cold-chainVehicleRoutingProblem/archive/'
                     'cc_compare_reorganization_20261021/legacy/CC_Compare/POMO')
POMO_NEW = POMO_LOCAL / 'NEW_py_ver'


def is_excluded(rel_parts, exclude_dirs, exclude_suffixes):
    '''按相对路径片段判断是否排除。'''
    for d in exclude_dirs:
        if d in rel_parts:
            return True
    name = rel_parts[-1]
    for suf in exclude_suffixes:
        if name.endswith(suf):
            return True
    return False


def collect(local_root, exclude_dirs, exclude_suffixes):
    '''收集要上传的 (本地路径, 相对路径) 列表（相对路径用 '/' 连接）。'''
    items = []
    for p in sorted(local_root.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(local_root)
        parts = rel.parts
        if is_excluded(parts, exclude_dirs, exclude_suffixes):
            continue
        items.append((p, '/'.join(parts)))
    return items


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def mkdirs(sftp, remote_dir):
    '''逐级创建远端目录（捕获 OSError）。'''
    parts = remote_dir.split('/')
    cur = ''
    for part in parts:
        if not part:
            cur = '/'
            continue
        cur = cur + '/' + part if cur and cur != '/' else (cur + part if cur else '/' + part)
        try:
            sftp.mkdir(cur)
        except OSError:
            pass  # 已存在或父目录不存在（父目录已在上一轮创建）


def main():
    # AM 排除清单：images / ipynb / 历史适配目录 / 其他任务权重
    am_excl_dirs = {'images', 'a1_accept_v1', '__pycache__', '.git'}
    # pretrained 下只保留 cvrp_100：其它任务子目录逐一列出
    am_pretrained_others = {p.name for p in (AM_LOCAL / 'pretrained').iterdir()
                            if p.is_dir() and p.name != 'cvrp_100'}
    am_items = collect(AM_LOCAL, am_excl_dirs | am_pretrained_others, {'.ipynb'})

    # POMO 排除清单：旧 notebook 版本 / 历史适配目录 / TSP 权重 / jpg / 测试数据 pt
    pomo_excl_dirs = {'OLD_ipynb_ver', 'a1_accept_v1', '__pycache__', '.git',
                      'TSP',  # 整个 TSP 目录（本任务只接 CVRP；TSP 权重 16MB*多份，无关）
                      }
    pomo_excl_files = {'vrp100_test_seed1234.pt', 'latest-train_score.jpg'}
    pomo_items = []
    for p, rel in collect(POMO_NEW, pomo_excl_dirs, {'.jpg'}):
        if p.name in pomo_excl_files:
            continue
        pomo_items.append((p, rel))

    n_am, n_pomo = len(am_items), len(pomo_items)
    print('待上传：AM %d 个文件，POMO(NEW_py_ver) %d 个文件' % (n_am, n_pomo))

    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        with client.open_sftp() as sftp:
            mkdirs(sftp, EXT_REPOS)
            for dst_root, items in ((EXT_REPOS + '/AttentionModel', am_items),
                                    (EXT_REPOS + '/POMO/NEW_py_ver', pomo_items)):
                for local, rel in items:
                    dst = dst_root + '/' + rel
                    d = dst.rsplit('/', 1)[0]
                    mkdirs(sftp, d)
                    sftp.put(str(local), dst)
            # POMO 仓库顶层 README.md
            sftp.put(str(POMO_LOCAL / 'README.md'), EXT_REPOS + '/POMO/README.md')

        # 远端核验关键文件
        check_files = [
            EXT_REPOS + '/AttentionModel/pretrained/cvrp_100/epoch-99.pt',
            EXT_REPOS + '/AttentionModel/pretrained/cvrp_100/args.json',
            EXT_REPOS + '/AttentionModel/eval.py',
            EXT_REPOS + '/AttentionModel/utils/functions.py',
            EXT_REPOS + '/AttentionModel/problems/vrp/problem_vrp.py',
            EXT_REPOS + '/AttentionModel/problems/vrp/state_cvrp.py',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/POMO/result/saved_CVRP100_model/checkpoint-30500.pt',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/POMO/CVRPEnv.py',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/POMO/CVRPModel.py',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/POMO/CVRPTester.py',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/POMO/test_n100.py',
            EXT_REPOS + '/POMO/NEW_py_ver/CVRP/CVRProblemDef.py',
            EXT_REPOS + '/POMO/NEW_py_ver/utils/utils.py',
        ]
        print('=== 远端 sha256sum 核验 ===')
        for f in check_files:
            try:
                out = transport.remote_exec(client, 'sha256sum ' + f)
                print(out.strip())
            except Exception as exc:  # noqa: BLE001
                print('缺失/失败:', f, exc)

        print('=== 本地对应 sha256 ===')
        for f, local in (
                (check_files[0], AM_LOCAL / 'pretrained/cvrp_100/epoch-99.pt'),
                (check_files[1], AM_LOCAL / 'pretrained/cvrp_100/args.json'),
                (check_files[2], AM_LOCAL / 'eval.py'),
                (check_files[3], AM_LOCAL / 'utils/functions.py'),
                (check_files[4], AM_LOCAL / 'problems/vrp/problem_vrp.py'),
                (check_files[5], AM_LOCAL / 'problems/vrp/state_cvrp.py'),
                (check_files[6], POMO_NEW / 'CVRP/POMO/result/saved_CVRP100_model/checkpoint-30500.pt'),
                (check_files[7], POMO_NEW / 'CVRP/POMO/CVRPEnv.py'),
                (check_files[8], POMO_NEW / 'CVRP/POMO/CVRPModel.py'),
                (check_files[9], POMO_NEW / 'CVRP/POMO/CVRPTester.py'),
                (check_files[10], POMO_NEW / 'CVRP/POMO/test_n100.py'),
                (check_files[11], POMO_NEW / 'CVRP/CVRProblemDef.py'),
                (check_files[12], POMO_NEW / 'utils/utils.py'),
        ):
            print('%s  %s' % (sha256_file(local), f))
    finally:
        client.close()


if __name__ == '__main__':
    main()
