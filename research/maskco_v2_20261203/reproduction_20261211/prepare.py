"""Install the bundled Python dependencies and relocate the frozen source tree."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess


def interpreter_layout(binary):
    probe = ("import sys,sysconfig,json; print(json.dumps([list(sys.version_info[:3]),"
             "sysconfig.get_path('purelib')]))")
    return json.loads(subprocess.check_output([str(binary), "-s", "-B", "-c", probe], text=True))


def install(base, expected, snapshot, output):
    version, _ = interpreter_layout(base)
    if list(version[:2]) != list(expected[:2]):
        raise SystemExit(f"{base}: Python {expected[0]}.{expected[1]} is required")
    subprocess.run([str(base), "-B", "-m", "venv", "--without-pip", str(output)], check=True)
    binary = (output / "bin/python").absolute()
    _, destination = interpreter_layout(binary)
    def install_file(source, target):
        try:
            os.link(source, target)
        except OSError:
            shutil.copy2(source, target)
    shutil.copytree(snapshot, destination, symlinks=True, dirs_exist_ok=True, copy_function=install_file)
    return str(binary)


def relocate(source, target, former):
    source, target = source.resolve(), target.resolve()
    shutil.copytree(source, target, symlinks=True)
    for p in target.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".json"):
            initial = p.read_bytes()
            moved = initial.replace(former.encode(), target.as_posix().encode())
            if moved != initial:
                p.write_bytes(moved)


def prepare(source, working, python310, python311, reuse_installed=None):
    source, working = source.resolve(), working.resolve()
    working.mkdir()
    meta = json.loads((source / "bundle.json").read_text(encoding="utf-8"))
    project = working / "project"
    relocate(source / "frozen_project", project, meta["original_project_root"])
    if reuse_installed:
        registry = json.loads(reuse_installed.read_text(encoding="utf-8"))
        primary, recent, engine = (registry[k] for k in ("primary_python", "recent_python", "engine_python"))
        primary_overlay, engine_overlay = (registry[k] for k in ("primary_overlay", "engine_overlay"))
    else:
        primary = install(python310, (3, 10), source / "python_deps/py310", working / "py310")
        recent = install(python311, (3, 11), source / "python_deps/py311", working / "py311")
        engine = recent
        primary_overlay, engine_overlay = (str(source / f"python_deps/{k}") for k in ("primary_overlay", "engine_overlay"))
    state = dict(primary_python=primary, recent_python=recent, engine_python=engine,
                 primary_overlay=primary_overlay, engine_overlay=engine_overlay)
    if not reuse_installed:
        state.update(forbid_original=meta["original_project_root"],
                     allow_bundle=str(source), allow_work=str(working))
    (working / "environment.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(project / meta["experiment_root"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--python310", default=shutil.which("python3.10"))
    parser.add_argument("--python311", default=shutil.which("python3.11"))
    args = parser.parse_args()
    if os.name != "posix" or not args.python310 or not args.python311:
        parser.error("Use Linux with CPython 3.10 and 3.11")
    prepare(args.bundle, args.work, args.python310, args.python311)


if __name__ == "__main__":
    main()
