#!/usr/bin/env python3
"""Update the README TODO list based on TODO comments in the dev branch.

Baseline policy:
- Parse the current README's "Complete TODO List" section as the baseline.
- Compute changed files between origin/main and the checked-out dev HEAD.
- For every changed .py file, replace that file's baseline entries with the
  TODO comments found in the dev working tree.
- Deleted files and files that no longer contain TODO comments are removed.
- New files and newly added TODO comments are added.
- Entries are kept in file-path lexicographic order, then ascending line number.
"""
import os
import re
import subprocess
import sys
from collections import defaultdict

README = "README.md"
HEADING = "### 📝 Complete TODO List"
ENTRY_RE = re.compile(r"^- \[ \] \*\*(.+?):(\d+)\*\* - (.*)$")
# Matches an actual TODO marker inside a Python comment, e.g.
#   # TODO: text
#   # TODO(author): text
#   # TODO (author) text
TODO_RE = re.compile(r"#.*?\bTODO\b\s*:?\s*(.*)$")


def extract_todos(path):
    """Return [(line_number, text)] for every TODO comment in *path*."""
    todos = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for lineno, line in enumerate(fh, 1):
                match = TODO_RE.search(line)
                if not match:
                    continue
                text = match.group(1).strip()
                # Drop trailing comment punctuation only when it is an empty
                # placeholder such as "# TODO:" -> ignore empty entries.
                if not text:
                    continue
                todos.append((lineno, text))
    except FileNotFoundError:
        pass
    return todos


def split_readme(text):
    lines = text.split("\n")
    heading_index = None
    for i, line in enumerate(lines):
        if line.strip() == HEADING:
            heading_index = i
            break
    if heading_index is None:
        raise SystemExit("Could not find README heading: " + HEADING)

    end_index = None
    for j in range(heading_index + 1, len(lines)):
        if lines[j].startswith("## "):
            end_index = j
            break
    if end_index is None:
        raise SystemExit("Could not find end of TODO section")

    entries = []
    for line in lines[heading_index + 1:end_index]:
        match = ENTRY_RE.match(line.strip())
        if match:
            entries.append((match.group(1), int(match.group(2)), match.group(3)))
    return lines, heading_index, end_index, entries


def changed_python_files():
    """Return [(status, old_path, new_path)] for .py files changed main..dev."""
    subprocess.run(
        ["git", "fetch", "--no-tags", "origin", "main:refs/remotes/origin/main"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    proc = subprocess.run(
        ["git", "diff", "--name-status", "origin/main...HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    changes = []
    for raw in proc.stdout.splitlines():
        if not raw.strip():
            continue
        parts = raw.split("\t")
        status = parts[0]
        if status[0] in ("R", "C"):
            old_path, new_path = parts[1], parts[2]
        else:
            old_path = new_path = parts[1]
        if old_path.endswith(".py") or new_path.endswith(".py"):
            changes.append((status[0], old_path, new_path))
    return changes


def main():
    if not os.path.isdir(".git"):
        raise SystemExit("Not inside a git repository")

    with open(README, "r", encoding="utf-8") as fh:
        text = fh.read()

    lines, heading_index, end_index, entries = split_readme(text)

    # Group baseline entries by file path.
    by_file = defaultdict(list)
    for path, lineno, description in entries:
        by_file[path].append((lineno, description))

    changes = changed_python_files()
    print("Changed Python files (main...dev):")
    for status, old_path, new_path in changes:
        print("  ", status, old_path, "->", new_path)

    for status, old_path, new_path in changes:
        if status == "D":
            by_file.pop(old_path, None)
        elif status == "A":
            by_file[new_path] = extract_todos(new_path)
        elif status in ("R", "C"):
            by_file.pop(old_path, None)
            by_file[new_path] = extract_todos(new_path)
        else:  # M or T
            by_file[new_path] = extract_todos(new_path)

    new_entries = []
    for path in sorted(by_file.keys()):
        for lineno, description in sorted(by_file[path], key=lambda item: item[0]):
            new_entries.append(f"- [ ] **{path}:{lineno}** - {description}")

    new_lines = lines[: heading_index + 1] + [""] + new_entries + [""] + lines[end_index:]
    new_text = "\n".join(new_lines)

    if new_text == text:
        print("README TODO section already up to date")
    else:
        with open(README, "w", encoding="utf-8") as fh:
            fh.write(new_text)
        print("README TODO section updated")

    # Self-remove this workflow and script so the final tree only differs by
    # the README update.
    for rel_path in [
        ".github/workflows/update_todo_readme.yml",
        ".github/scripts/update_todo_list.py",
    ]:
        try:
            os.remove(rel_path)
            print("Removed", rel_path)
        except FileNotFoundError:
            pass
    for rel_dir in [".github/scripts", ".github/workflows", ".github"]:
        try:
            os.rmdir(rel_dir)
        except OSError:
            pass


if __name__ == "__main__":
    main()
