"""Rewrite machine-local absolute links (D:/PyCharm_/MASKCO-Main/...) to repo-relative ones.

Every tracked Markdown file that used a `D:/PyCharm_/MASKCO-Main/...` link target
renders as a dead link on GitHub (and leaks a local path besides), which is one
source of the "some links cannot be opened" report.  This tool rewrites markdown
link targets only:

    ](D:/PyCharm_/MASKCO-Main/<rest>)      ->      ](<relative path>)

Line references written as `path:12` become `path#L12`, which GitHub resolves for
code files and otherwise just opens the file.

It also reports, without changing anything, two classes of targets that will keep
failing after the rewrite:
  MISSING   the target does not exist in the working tree (archived or a typo);
  UNTRACKED the target exists locally but is not in git (gitignored / archived),
            so it is not published even though the link is now relative.

Usage:
    python -B -X utf8 tools/fix_local_links.py            # dry run
    python -B -X utf8 tools/fix_local_links.py --apply    # rewrite in place
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(\s*D:[\\/]+PyCharm_[\\/]+MASKCO-Main[\\/]+([^)\s]+?)\s*\)")
LINE_SUFFIX = re.compile(r"^(.*\.(?:py|md|csv|json|txt|cc|cpp|h|m|ps1|tex|log|ya?ml)):(\d+)$")


def git_paths(*args: str) -> list[str]:
    out = subprocess.run(["git", *args, "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [p.decode("utf-8") for p in out.split(b"\0") if p]


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    tracked = set(git_paths("ls-files"))
    total = 0
    missing: list[tuple[str, str]] = []
    untracked: list[tuple[str, str]] = []

    for rel_md in git_paths("ls-files", "*.md"):
        path = ROOT / rel_md
        text = path.read_text(encoding="utf-8")

        def repl(match: re.Match[str], path=path, rel_md=rel_md) -> str:
            nonlocal total
            rest = match.group(1).replace("\\", "/")
            suffix = ""
            line = LINE_SUFFIX.match(rest)
            if line:
                rest, suffix = line.group(1), f"#L{line.group(2)}"
            target = ROOT / rest
            total += 1
            if not target.exists():
                missing.append((rel_md, rest))
            elif rest not in tracked:
                untracked.append((rel_md, rest))
            rel = os.path.relpath(target, path.parent).replace(os.sep, "/")
            return f"]({rel}{suffix})"

        new = LINK.sub(repl, text)
        if apply and new != text:
            path.write_text(new, encoding="utf-8")

    print(f"links rewritten: {total}{'' if apply else ' (dry run)'}")
    for label, rows in (("MISSING", missing), ("UNTRACKED", untracked)):
        print(f"{label}: {len(rows)}")
        for src, dst in rows[:40]:
            print(f"  {label}  {src} -> {dst}")
        if len(rows) > 40:
            print(f"  ... {len(rows) - 40} more")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
