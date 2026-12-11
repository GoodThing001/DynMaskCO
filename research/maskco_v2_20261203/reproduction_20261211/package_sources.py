"""Assemble source, inputs, and installed dependency snapshots from qualification traces."""
import argparse
import csv
from importlib.metadata import distributions
import json
from pathlib import Path
import shutil
import subprocess


SOURCE_SUFFIXES = {
    ".py", ".json", ".yaml", ".yml", ".npz", ".npy", ".so", ".pt", ".pth", ".ckpt",
    ".class", ".jar", ".cpp", ".cc", ".h", ".hpp", ".java", ".xml", ".toml",
    ".txt", ".md", ".pdf", ".csv", ".pkl", ".pckl", ".gz",
}
EXPERIMENT = "_maskco_v2_20261208"
EXPLICIT_TREES = (
    "all_panels_20261210", "final_external_20261210_attempt03", "round165_reference/main01",
    "round165_combined/main01", "round165_road/main01", "round165_road/cap_main01",
    "external_scale01", "single_table_20261210",
    "round142_round157/bundle/research/maskco_v2_20261203/round142",
    "round142_round157/bundle/research/maskco_v2_20261203/round153",
    "round142_round157/bundle/research/maskco_v2_20261203/round154",
    "round142_round157/bundle/research/maskco_v2_20261203/round155",
)
ROOT_FILES = {
    "all_panels_20261210": ("external.py", "existing_road.py", "cap_run.py", "cap_seed.py", "pricing.py",
                           "road_runtime.py", "panel.json", "roads.npz", "RichRouting.java", "pom.xml", "athens.so",
                           "athens.cpp"),
    "final_external_20261210_attempt03": ("economic_or.py", "legacy.py", "legacy_final.py", "panel.json", "run.py"),
    "single_table_20261210": ("batch60_entry.py", "legacy60_entry.py", "recovery60_entry.py", "input_entry_catalog.json"),
}


def copy_file(source, project, dest):
    target = dest / source.relative_to(project)
    if source.is_file() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=True)


def copy_directory(directory, output):
    shutil.copytree(directory, output, symlinks=False, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))


def read_traces(dirs):
    paths = set()
    for directory in dirs:
        for item in directory.glob("*.inputs.json"):
            paths.update(map(Path, json.loads(item.read_text(encoding="utf-8"))))
    return paths


def frozen_layout(project, dest):
    for module in list(dest.rglob("project_paths.py")):
        if module.parent.name != "scripts" or module.parent.parent.name != "C-VRP_Cold-chainVehicleRoutingProblem":
            continue
        workspace = project / module.parents[2].relative_to(dest)
        scripts = workspace / "C-VRP_Cold-chainVehicleRoutingProblem/scripts"
        for name in ("comparison_methods", "comparison_methods_v2", "static_profit"):
            folder = scripts / name
            if folder.is_dir():
                (dest / folder.relative_to(project)).mkdir(parents=True, exist_ok=True)
                for file in folder.rglob("*.py"):
                    copy_file(file, project, dest)
        upstream = workspace / "MASKCO_code"
        for name in ("models", "training", "helpers", "modules", "decoding"):
            folder = upstream / name
            if folder.is_dir():
                (dest / folder.relative_to(project)).mkdir(parents=True, exist_ok=True)
                for file in folder.rglob("*.py"):
                    copy_file(file, project, dest)
        for name in ("LICENSE", "LICENSE.md", "README.md"):
            copy_file(upstream / name, project, dest)


def frozen_sources(project, dest, recorded, remote_run):
    origin = project / EXPERIMENT
    for path in recorded:
        if path.is_relative_to(project) and not path.is_relative_to(remote_run) and path.suffix in SOURCE_SUFFIXES:
            copy_file(path, project, dest)
    for directory in EXPLICIT_TREES:
        source = origin / directory
        available = sorted(source.iterdir())
        for path in available:
            allowed = path.name in ROOT_FILES[directory] if directory in ROOT_FILES else path.suffix in (".py", ".cpp", ".so")
            if allowed or path.name.startswith("RichRouting") and path.suffix == ".class":
                copy_file(path, project, dest)
    for directory in ("round165_kernel/medium01", "round165_kernel/scales01"):
        for path in (origin / directory).glob("strict*.so"):
            copy_file(path, project, dest)
    java = origin / "all_panels_20261210/java_deps"
    copy_directory(java, dest / java.relative_to(project))
    for file in ("CC_Compare/configs/SOURCE_PINS.json", "CC_Compare/configs/methods.json"):
        copy_file(project / file, project, dest)
    frozen_layout(project, dest)
    # Retain licenses located alongside third-party source snapshots.
    for path in recorded:
        if path.is_relative_to(project) and not path.is_relative_to(remote_run) and path.suffix == ".py":
            for directory in path.parents:
                if directory == project:
                    break
                for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING", "NOTICE"):
                    copy_file(directory / name, project, dest)


def site_packages(python):
    return Path(subprocess.check_output(
        [python, "-s", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], text=True
    ).strip())


def freeze_python(site, selected, dest, scope):
    roots = {p.relative_to(site).parts[0] for p in selected if p.is_relative_to(site) and p != site}
    records = []
    for distribution in distributions(path=[str(site)]):
        top = set(distribution.read_text("top_level.txt").split()) if distribution.read_text("top_level.txt") else set()
        files = distribution.files or []
        members = {f.parts[0] for f in files if len(f.parts) and f.parts[0] not in ("..", ".")}
        if not (members | top) & roots:
            continue
        metadata_dir = getattr(distribution, "_path", None)
        for path in members | top | ({metadata_dir.name} if metadata_dir else set()):
            if path.endswith((".pth", ".egg-link")):
                continue
            roots.add(path)
        records.append((scope, distribution.metadata["Name"], distribution.version))
    dest.mkdir(parents=True, exist_ok=True)
    for name in sorted(roots):
        source = site / name
        if source.is_dir():
            copy_directory(source, dest / name)
        elif source.is_file() and name not in ("sitecustomize.py", "usercustomize.py"):
            shutil.copy2(source, dest / name)
    return records


def stage(project, remote_job, output, trace_dirs, overlay_only=False):
    project, remote_job, output = project.resolve(), remote_job.resolve(), output.resolve()
    output.mkdir()
    recorded = read_traces(trace_dirs)
    spec = json.loads((remote_job / "qualification/configuration.json").read_text(encoding="utf-8"))
    main = Path(__file__).resolve().parent
    for name in ("run_case.py", "run_suite.py", "prepare.py"):
        shutil.copy2(main / name, output / name)
    frozen_sources(project, output / "frozen_project", recorded, remote_job)
    environments = {
        "py310": site_packages(spec["primary_python"]),
        "py311": site_packages(spec["recent_python"]),
        "primary_overlay": Path(spec["primary_overlay"]),
        "engine_overlay": Path(spec["engine_overlay"]),
    }
    packages = []
    for scope, folder in environments.items():
        destination = output / ("python_deps/" + scope)
        if scope.endswith("_overlay"):
            copy_directory(folder, destination)
            packages.extend((scope, d.metadata["Name"], d.version) for d in distributions(path=[str(folder)]))
        elif not overlay_only:
            packages.extend(freeze_python(folder, recorded, destination, scope))
    with (output / "python_packages.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("layer", "distribution", "version"))
        writer.writerows(sorted(set(packages)))
    (output / "bundle.json").write_text(json.dumps(dict(original_project_root=str(project), experiment_root=EXPERIMENT),
                                                    indent=2), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("remote_job", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("traces", type=Path, nargs="+")
    p.add_argument("--overlay-only", action="store_true")
    a = p.parse_args()
    stage(a.project, a.remote_job, a.output, a.traces, a.overlay_only)


if __name__ == "__main__":
    main()
