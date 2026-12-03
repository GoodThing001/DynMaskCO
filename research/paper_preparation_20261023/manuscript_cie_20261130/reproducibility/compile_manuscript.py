"""Compile the manuscript and bibliography with an existing TeX installation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "overleaf"
BUILD = ROOT / "build"


def main():
    BUILD.mkdir(exist_ok=True)
    texbin = Path(sys.argv[1])
    env = os.environ.copy()
    env["PATH"] = str(texbin) + os.pathsep + env["PATH"]
    env["BIBINPUTS"] = str(SOURCE) + os.pathsep
    env["BSTINPUTS"] = str(SOURCE) + os.pathsep
    engine = str(texbin / "pdflatex.exe")
    command = [engine, "-interaction=nonstopmode", "-halt-on-error", "-output-directory=" + str(BUILD), "main.tex"]
    jobs = [(command, SOURCE), ([str(texbin / "bibtex.exe"), "main"], BUILD),
            (command, SOURCE), (command, SOURCE), (command, SOURCE)]
    for index, (args, cwd) in enumerate(jobs):
        run = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=180)
        output = run.stdout + run.stderr
        (BUILD / f"compile_{index}.log").write_bytes(output)
        if run.returncode:
            print(output.decode("utf8", errors="replace")[-5000:])
            raise SystemExit(run.returncode)
    shutil.copyfile(BUILD / "main.pdf", ROOT / "MaskCO_CIE_Manuscript.pdf")
    print("Manuscript and bibliography compiled")


if __name__ == "__main__":
    main()
