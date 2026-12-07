"""Export author policy tensors and copy the original inference modules."""
from pathlib import Path
import json
import shutil
import sys

import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MODEL = ROOT / "CC_Compare/models"


def main():
    shutil.copyfile(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_gpu_v3/gpu_masks.py",
                    HERE / "neural_mask_oracle.py")
    rf = MODEL / "RouteFinder"
    ca = MODEL / "CaDA"
    sys.path.insert(0, str(rf))
    rf_checkpoint = ROOT / "CC_Compare/checkpoints/RouteFinder/100/rf-transformer.ckpt"
    rf_full = torch.load(rf_checkpoint, map_location="cpu", weights_only=False)
    rf_state = {key.removeprefix("policy."): val for key, val in rf_full["state_dict"].items() if key.startswith("policy.")}
    rf_full["hyper_parameters"]["policy"].load_state_dict(rf_state, strict=True)
    sys.path[:0] = [str(ca / "100"), str(ca)]
    ca_checkpoint = (ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/archive/cc_compare_reorganization_20261021/"
                     "legacy/CC_Compare/CaDA/100/result/2024-1121-1355/checkpoint-300.pt")
    ca_full = torch.load(ca_checkpoint, map_location="cpu", weights_only=False)
    cases = (
        ("RouteFinder", rf, rf_checkpoint, rf_state,
         [p.relative_to(rf) for p in (rf / "routefinder").rglob("*.py")]
         + [Path("configs/experiment/main/rf/rf-transformer-100.yaml"), Path("LICENSE")]),
        ("CaDA", ca, ca_checkpoint, ca_full["model_state_dict"],
         [Path(p) for p in ("100/model.py", "100/config.yaml", "utils/__init__.py", "utils/utils.py", "utils/functions.py")]),
    )
    for method, source, checkpoint, weights, files in cases:
        path = HERE / "neural_assets" / method
        path.mkdir(parents=True, exist_ok=True)
        for f in files:
            target = path / f
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / f, target)
        torch.save(weights, path / "policy.pt")
        restored = torch.load(path / "policy.pt", map_location="cpu", weights_only=True)
        assert set(restored) == set(weights) and all(torch.equal(restored[k], v) for k, v in weights.items())
        pin = json.loads((source / "SNAPSHOT_PROVENANCE.json").read_text(encoding="utf8"))
        doc = dict(method=method, upstream=pin["repo"], commit=pin["commit"],
                   original_checkpoint=checkpoint.relative_to(ROOT).as_posix(),
                   original_checkpoint_epoch=rf_full["epoch"] if method=="RouteFinder" else ca_full["epoch"],
                   included_tensors=len(weights), author_checkpoint_parameters_verified=True)
        (path / "provenance.json").write_text(json.dumps(doc, indent=2), encoding="utf8")
        print(method, len(weights), (path / "policy.pt").stat().st_size)


if __name__ == "__main__":
    main()
