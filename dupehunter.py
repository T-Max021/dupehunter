"""dupehunter: find duplicate files by content and free up disk space.

Fast: files are grouped by size first, then by a hash of the first 64 KB,
and only then fully hashed. Most files are ruled out without reading them.

Usage:
    python dupehunter.py PATH [PATH ...]             # report duplicates
    python dupehunter.py PATH --min-size 1MB          # ignore small files
    python dupehunter.py PATH --json report.json      # save a report
    python dupehunter.py PATH --delete --yes          # keep one copy, send the rest to a trash folder
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

__version__ = "1.0.0"
CHUNK = 1 << 16  # 64 KB
TRASH_NAME = "_dupehunter_trash"
UNITS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}


def parse_size(text: str) -> int:
    t = text.strip().upper().replace(" ", "")
    for unit in ("GB", "MB", "KB", "B"):
        if t.endswith(unit):
            return int(float(t[: -len(unit)]) * UNITS[unit])
    return int(t)


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def file_hash(path: Path, first_chunk_only: bool = False) -> str:
    h = hashlib.blake2b(digest_size=20)
    with path.open("rb") as f:
        if first_chunk_only:
            h.update(f.read(CHUNK))
        else:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    return h.hexdigest()


def walk(roots: list[Path], min_size: int = 1, skip_hidden: bool = True):
    seen: set[tuple[int, int]] = set()
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames
                           if d != TRASH_NAME and not (skip_hidden and d.startswith("."))]
            for name in filenames:
                if skip_hidden and name.startswith("."):
                    continue
                p = Path(dirpath) / name
                try:
                    st = p.stat()
                except OSError:
                    continue
                if not p.is_file() or p.is_symlink() or st.st_size < min_size:
                    continue
                key = (st.st_dev, st.st_ino)
                if st.st_ino and key in seen:  # same file reached twice (hard link / overlapping roots)
                    continue
                seen.add(key)
                yield p, st.st_size


def _regroup(groups, keyfn):
    out = []
    for group in groups:
        buckets: dict[str, list[Path]] = defaultdict(list)
        for p in group:
            try:
                buckets[keyfn(p)].append(p)
            except OSError:
                continue
        out.extend(b for b in buckets.values() if len(b) > 1)
    return out


def find_duplicates(roots: list[Path], min_size: int = 1, skip_hidden: bool = True) -> list[list[Path]]:
    """Return groups of identical files, biggest wasted space first."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    for p, size in walk(roots, min_size, skip_hidden):
        by_size[size].append(p)
    groups = [g for g in by_size.values() if len(g) > 1]
    groups = _regroup(groups, lambda p: file_hash(p, first_chunk_only=True))
    groups = _regroup(groups, file_hash)
    for g in groups:
        g.sort(key=lambda p: (len(str(p)), str(p)))  # shortest path first = the one we keep
    groups.sort(key=lambda g: g[0].stat().st_size * (len(g) - 1), reverse=True)
    return groups


def wasted(groups: list[list[Path]]) -> int:
    return sum(g[0].stat().st_size * (len(g) - 1) for g in groups)


def move_to_trash(groups: list[list[Path]], trash: Path) -> int:
    """Keep the first file of each group; move the others into `trash` (reversible)."""
    moved = 0
    log = []
    for g in groups:
        for dup in g[1:]:
            target = trash / f"{moved:05d}_{dup.name}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dup), str(target))
            log.append({"original": str(dup), "trash": str(target), "kept": str(g[0])})
            moved += 1
    if log:
        (trash / "restore-log.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return moved


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dupehunter", description="Find duplicate files by content.")
    p.add_argument("paths", nargs="+", type=Path, help="folders to scan")
    p.add_argument("--min-size", default="1B", help="ignore files smaller than this, e.g. 100KB, 1MB")
    p.add_argument("--include-hidden", action="store_true", help="also scan hidden files and folders")
    p.add_argument("--json", type=Path, metavar="FILE", help="write the report as JSON")
    p.add_argument("--delete", action="store_true",
                   help=f"keep one copy, move the rest to a '{TRASH_NAME}' folder")
    p.add_argument("--yes", action="store_true", help="don't ask before --delete")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)

    roots = [r.expanduser().resolve() for r in args.paths]
    for r in roots:
        if not r.is_dir():
            print(f"error: {r} is not a folder", file=sys.stderr)
            return 2

    groups = find_duplicates(roots, parse_size(args.min_size), not args.include_hidden)
    if not groups:
        print("No duplicates found.")
        return 0

    for i, g in enumerate(groups, 1):
        print(f"\n[{i}] {len(g)} copies x {human(g[0].stat().st_size)}")
        print(f"   keep  {g[0]}")
        for dup in g[1:]:
            print(f"   dup   {dup}")
    total = wasted(groups)
    print(f"\n{len(groups)} group(s) of duplicates. {human(total)} can be freed.")

    if args.json:
        args.json.write_text(json.dumps(
            [{"size": g[0].stat().st_size, "files": [str(x) for x in g]} for g in groups], indent=2),
            encoding="utf-8")
        print(f"Report saved to {args.json}")

    if args.delete:
        trash = roots[0] / TRASH_NAME
        if not args.yes:
            answer = input(f"Move {sum(len(g) - 1 for g in groups)} duplicate(s) to {trash}? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print("Cancelled.")
                return 0
        n = move_to_trash(groups, trash)
        print(f"Moved {n} file(s) to {trash}. Check them, then delete that folder to free the space.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
