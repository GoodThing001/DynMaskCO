"""把本地权重文件（.ckpt/.pt/.pth、ckpts-*.zip）去重后上传到 5090 服务器。

不进入 GitHub 的二进制权重（单文件 >100 MB 会被拒）用这种方式留档：
    远端根目录 /home/hzeng/project/MASKCO-Main/_weights_20261208/
    <原相对路径>                          —— 正式路径下的唯一副本
    from_bverify_pinned/<原相对路径>       —— 只存在于 _bverify_pinned 副本里的文件

用法：python -B tools/upload_weights_sftp.py [--apply]
"""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SFTP = json.loads((ROOT / ".vscode" / "sftp.json").read_text(encoding="utf-8"))
REMOTE_ROOT = "/home/hzeng/project/MASKCO-Main/_weights_20261208"
EXT = {".ckpt", ".pt", ".pth", ".npz"}
MIN_BYTES = 1_000_000


def sha256(path: Path, buf: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def collect() -> list[Path]:
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        parts = Path(dirpath).parts
        if ".git" in parts:
            continue
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "site-packages"}]
        for fn in filenames:
            low = fn.lower()
            ext = os.path.splitext(low)[1]
            if ext not in EXT and not (low.startswith("ckpts-") and low.endswith(".zip")):
                continue
            p = Path(dirpath) / fn
            try:
                if p.stat().st_size < MIN_BYTES:
                    continue
            except OSError:
                continue
            out.append(p)
    return out


def rank(p: Path) -> tuple[int, int]:
    rel = str(p.relative_to(ROOT)).replace("\\", "/")
    in_pin = "_bverify_pinned" in rel
    return (1 if in_pin else 0, len(rel))


def main() -> int:
    apply = "--apply" in sys.argv
    files = collect()
    by_size: dict[int, list[Path]] = {}
    for p in files:
        by_size.setdefault(p.stat().st_size, []).append(p)

    uniques: list[tuple[Path, str, int]] = []
    dupes = 0
    for size, group in by_size.items():
        seen: dict[str, Path] = {}
        for p in sorted(group, key=rank):
            try:
                digest = sha256(p)
            except OSError:
                continue
            if digest in seen:
                dupes += 1
                continue
            seen[digest] = p
            uniques.append((p, digest, size))

    total = sum(s for _, _, s in uniques)
    print("weight files=%d duplicates=%d unique=%d upload=%.2f GiB"
          % (len(files), dupes, len(uniques), total / 1024**3), flush=True)
    for p, _, s in sorted(uniques, key=lambda x: -x[2])[:20]:
        print("  %9.1f MB %s" % (s / 1048576, p.relative_to(ROOT)), flush=True)
    if not apply:
        return 0

    import paramiko

    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(SFTP["host"], port=SFTP.get("port", 22), username=SFTP["username"],
                password=SFTP["password"], timeout=30)
    sftp = cli.open_sftp()

    def mkdirs(remote: str) -> None:
        parts = remote.strip("/").split("/")
        cur = ""
        for part in parts:
            cur += "/" + part
            try:
                sftp.stat(cur)
            except IOError:
                sftp.mkdir(cur)

    manifest = []
    done = 0
    for p, digest, size in sorted(uniques, key=lambda x: x[2]):
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        remote = posixpath.join(REMOTE_ROOT, rel)
        try:
            st = sftp.stat(remote)
            if st.st_size == size:
                print("skipped (already there) %s" % rel, flush=True)
                manifest.append({"path": rel, "sha256": digest, "bytes": size,
                                 "remote": remote, "ok": True, "skipped": True})
                continue
        except IOError:
            pass
        mkdirs(posixpath.dirname(remote))
        try:
            sftp.put(str(p), remote, confirm=True)
        except Exception as exc:  # noqa: BLE001
            print("FAILED %s: %s" % (rel, exc), flush=True)
            manifest.append({"path": rel, "sha256": digest, "bytes": size, "ok": False})
            continue
        done += size
        manifest.append({"path": rel, "sha256": digest, "bytes": size,
                         "remote": remote, "ok": True})
        print("uploaded %6.1f%% %8.1f MB %s" % (100.0 * done / total, size / 1048576, rel),
              flush=True)

    out = ROOT / "tools" / "_weights_upload_manifest.json"
    out.write_text(json.dumps({"remote_root": REMOTE_ROOT, "files": manifest},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for m in manifest if m["ok"])
    print("done: %d/%d uploaded, manifest=%s" % (ok, len(manifest), out), flush=True)
    sftp.close()
    cli.close()
    return 0 if ok == len(manifest) else 1


if __name__ == "__main__":
    raise SystemExit(main())
