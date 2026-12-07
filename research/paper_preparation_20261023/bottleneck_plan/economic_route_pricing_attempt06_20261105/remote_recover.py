"""One remote evidence pack for the authorized worker's recovery callback."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if not (out / "worker.exit").is_file():
        raise RuntimeError("worker exit has not been confirmed")
    progress = out / "progress.json"
    if progress.is_file() and json.loads(progress.read_text(encoding="utf-8")).get("phase") != "closed":
        raise RuntimeError("worker final progress has not been saved")
    destination = out / "recovery" / "evidence.zip"
    if destination.exists(): raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p != destination)
    manifest = {p.relative_to(out).as_posix(): digest(p) for p in files}
    with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(out).as_posix())
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
    (out / "recovery" / "archive_receipt.json").write_text(json.dumps({
        "status": "PACKED", "files": len(files), "archive_sha256": digest(destination),
        "archive_bytes": destination.stat().st_size}) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__": raise SystemExit(main())
