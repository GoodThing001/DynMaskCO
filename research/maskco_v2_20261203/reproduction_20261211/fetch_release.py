"""Retrieve the two reproduction archives through the project's registered host connector."""
import argparse
import json
from pathlib import Path, PurePosixPath
import sys
import time


HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "source": "DynMaskCO-CC_source_data.tar.gz",
    "deps": "DynMaskCO-CC_linux_deps.tar.gz",
}


def fetch(sftp, remote, destination):
    size = sftp.stat(str(remote)).st_size
    partial = destination.with_suffix(destination.suffix + ".part")
    if destination.exists():
        if destination.stat().st_size != size:
            raise ValueError(f"Existing archive has the wrong length: {destination}")
        return
    position = partial.stat().st_size if partial.exists() else 0
    if position > size:
        raise ValueError(f"Partial archive exceeds the release file size: {partial}")
    block = 32768
    print(f"{destination.name}: {position:,}/{size:,} bytes", flush=True)
    with sftp.file(str(remote), "rb") as source, partial.open("ab") as output:
        while position < size:
            requests = [(i, min(block, size - i)) for i in range(position, min(size, position + 64 * block), block)]
            for chunk, (_, expected) in zip(source.readv(requests), requests, strict=True):
                if len(chunk) != expected:
                    raise OSError("Unexpected short read from archive")
                output.write(chunk)
                position += len(chunk)
            if position % (512 * 2**20) == 0 or position == size:
                print(f"{destination.name}: {position:,}/{size:,} bytes", flush=True)
    partial.rename(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", choices=ARCHIVES)
    parser.add_argument("--directory", type=Path, default=HERE / "release")
    parser.add_argument("--wait-ready", type=int, default=0, help="Seconds to wait for packaging to finish")
    args = parser.parse_args()
    sys.path.insert(0, str(HERE.parent / "round163"))
    import host
    receipt = json.loads((HERE / "remote_run.json").read_text(encoding="utf-8"))
    release = PurePosixPath(receipt["directory"]) / "release"
    args.directory.mkdir(parents=True, exist_ok=True)
    with host.connect() as client, client.open_sftp() as sftp:
        receipt_name = "catalog_source.exit" if args.archive == "source" else "deps.exit"
        limit = time.monotonic() + args.wait_ready
        while True:
            try:
                sftp.stat(str(release / receipt_name))
                break
            except FileNotFoundError:
                if time.monotonic() >= limit:
                    parser.exit(2, "Archive packaging has not finished.\n")
                time.sleep(10)
        with sftp.file(str(release / receipt_name), "r") as status:
            if status.read().strip() != b"0":
                raise ValueError("Archive is not finalized")
        name = ARCHIVES[args.archive]
        fetch(sftp, release / name, args.directory / name)


if __name__ == "__main__":
    main()
