from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
CAMPAIGN=HERE.parent/"maskco_distance_slot_20261119"
PREVIOUS=HERE.parent/"maskco_masked_reconstruction_20261118"/"run01"
sys.path.insert(0,str(CAMPAIGN))
import control


def run():
    base=control.read(PREVIOUS/"checkpoints.json")["f0_r0"]
    balanced=PREVIOUS/"recovered"/"train_0"
    files={"base_f0_r0":{**base["files"],"checkpoint.json":base["metadata_sha256"]},
           "balanced_f0_r0":{**control.read(balanced/"checkpoint/checkpoint.json")["files"],
                             "checkpoint.json":control.read(balanced/"completion.json")["checkpoint_metadata_sha256"]}}
    src={"base_f0_r0":base["remote_directory"],"balanced_f0_r0":control.read(HERE/"archive_close.json")["balanced_weight_location"]}
    remote=control.PROJECT+"/archive/maskco_and_strong_20261119/checkpoints.tar"
    with control.connect() as client:
        job=control.observe(client)
        if job["exit"] is None:
            raise RuntimeError("A timed experiment is still running")
        script=(HERE/"checkpoint_tar.py").read_text(encoding="utf8")
        result=json.loads(control.remote_python(client,script+"\nprint(json.dumps(archive_verified("+repr(remote)+","+repr(src)+","+repr(files)+")))"))
    (HERE/"server_checkpoint_archive.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(result["archive"],len(result["verified_members"]),result["bytes"])


if __name__=="__main__":
    run()
