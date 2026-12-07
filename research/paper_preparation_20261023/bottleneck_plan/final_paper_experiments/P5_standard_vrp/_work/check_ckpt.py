# -*- coding: utf-8 -*-
"""远端探查：各环境是否已装 rl4co/torchrl/tensordict/lightning；读取 RRNCO 检查点元信息。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402

PROBE = (
    "import importlib, sys; "
    "info = {}; "
    "info['py'] = sys.version.split()[0]; "
    "for m in ['torch', 'torchrl', 'tensordict', 'lightning', 'rl4co']: "
    "    try: "
    "        mod = __import__(m); info[m] = getattr(mod, '__version__', 'ok') "
    "    except Exception as e: info[m] = None; "
    "print(info)"
)


def main() -> int:
    client = connect()
    try:
        for env in ["MASKCO_env", "nexco", "rlnn", "rlnn_mamba", "a1_ext", "cc_compare", "cdmamba"]:
            py = "/home/hzeng/envs/%s/bin/python" % env
            code, out, err = run(client, py + " -B -c " + repr(PROBE), timeout=180)
            print(env, "->", out.strip()[-200:])
        # RRNCO checkpoint 元信息（不依赖 lightning）
        ckpt = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/RRNCO/checkpoints/rcvrptw/epoch_199.ckpt"
        code = (
            "import torch; "
            "ck = torch.load(%r, map_location='cpu', weights_only=False); "
            "print('top_keys', list(ck.keys())); "
            "hp = ck.get('hyper_parameters', {}); "
            "print('hp_keys', sorted(hp.keys())); "
            "print('hparams', hp.get('hparams', hp)); "
        ) % ckpt
        code2, out2, err2 = run(client, "/home/hzeng/envs/MASKCO_env/bin/python -B -c " + repr(code), timeout=300)
        print("RRNCO_CKPT:", out2.strip()[-2000:])
        if err2.strip():
            print("RRNCO_CKPT_ERR:", err2.strip()[-800:])
        # MVMoE checkpoint 元信息
        ckpt_m = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/MVMoE/pretrained/mvmoe_4e_n100/epoch-5000.pt"
        code_m = (
            "import torch; "
            "ck = torch.load(%r, map_location='cpu', weights_only=False); "
            "print('top_keys', list(ck.keys())); "
            "sd = ck.get('model_state_dict', {}); "
            "keys = sorted(sd.keys()); "
            "print('n_keys', len(keys)); "
            "print('first', keys[:6]); "
            "print('decoder_keys', [k for k in keys if 'decoder' in k][:20]); "
            "print('has_dense_or_moe', any('dense_or_moe' in k for k in keys)); "
            "print('has_multi_head_combine_moe', any('multi_head_combine_moe' in k for k in keys)); "
            "print('has_embedding_depot_experts', any('embedding_depot.experts' in k or 'embedding_depot.router' in k for k in keys)); "
            "print('has_layers_0_feedForward_experts', any('layers.0.feedForward' in k for k in keys)); "
            "print('problem', ck.get('problem')); "
        ) % ckpt_m
        code3, out3, err3 = run(client, "/home/hzeng/envs/MASKCO_env/bin/python -B -c " + repr(code_m), timeout=300)
        print("MVMoE_CKPT:", out3.strip()[-2000:])
        if err3.strip():
            print("MVMoE_CKPT_ERR:", err3.strip()[-800:])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
