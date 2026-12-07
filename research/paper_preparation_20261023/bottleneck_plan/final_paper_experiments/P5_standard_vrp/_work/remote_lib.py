# -*- coding: utf-8 -*-
"""远端 SSH/SFTP 助手库（本地）：供 MVMoE/RRNCO 集成工作的探查与验证脚本复用。

仅透传命令/文件；不修改作者资产。用法示例见同目录 remote_exec.py / remote_put.py。
"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport  # noqa: E402

# 关闭本地记录写入
transport.record = lambda *a, **k: None

# 远端 python 解释器与路径约定
REMOTE_PY = "/home/hzeng/envs/MASKCO_env/bin/python"
REMOTE_ASSETS = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets"
REMOTE_STD = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
REMOTE_METHODS = REMOTE_STD + "/external01/methods"


def connect():
    """建立 SSH 连接（复用项目 transport 的 connect 逻辑）。"""
    client, _ = transport.connect(ROOT / ".vscode/sftp.json")
    return client


def run(client, cmd, timeout=600, env=None):
    """执行远端命令，返回 (exit_code, stdout, stderr)。可设较长超时。"""
    if env:
        pre = " ".join("%s=%s" % (k, v) for k, v in env.items()) + " "
        cmd = pre + cmd
    _, out, err = client.exec_command(cmd, timeout=30)
    out.channel.settimeout(timeout)
    stdout = out.read().decode("utf-8", "replace")
    stderr = err.read().decode("utf-8", "replace")
    code = out.channel.recv_exit_status()
    return code, stdout, stderr


def run_py(client, code, python=REMOTE_PY, timeout=600):
    """以 base64 方式在远端执行一段 Python 代码（避免 shell 引号问题）。

    返回 (exit_code, stdout, stderr)。注意：远端 python 进程在 stdin/stdout 经
    SSH 通道传输时无命名管道问题（由 exec_command 通道承载）。
    """
    import base64

    payload = base64.b64encode(code.encode("utf-8")).decode("ascii")
    cmd = "%s -B -c \"import base64,sys;exec(base64.b64decode(sys.argv[1]))\" %s" % (
        python,
        payload,
    )
    return run(client, cmd, timeout=timeout)


def put(client, local, remote):
    """上传单个文件（保留字节内容）。"""
    with client.open_sftp() as s:
        s.put(str(local), remote)


def get(client, remote, local):
    """下载单个文件。"""
    with client.open_sftp() as s:
        s.get(remote, str(local))


def listdir(client, path):
    with client.open_sftp() as s:
        try:
            return s.listdir(path)
        except FileNotFoundError:
            return None
