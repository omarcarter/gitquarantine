from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from gitquarantine.core import GitError, WorktreePatchGuard


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gitquarantine",
        description="Quarantine, inspect, and restore Git changes across branches or stashes.",
        add_help=True,
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="Path to the Git repository. Defaults to the current directory.",
    )
    return parser


def ensure_repo(path: Path) -> Optional[Path]:
    repo = Path(path).resolve()
    if not repo.exists() or not repo.is_dir() or not (repo / ".git").exists():
        print(f"Not a Git repository: {repo}", file=sys.stderr)
        return None
    return repo


def _category_help() -> str:
    return (
        "Patch category override. Supported: code, config, docs, asset, other. "
        "When omitted, categories are inferred from file extensions."
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    known, remaining = parser.parse_known_args(argv)
    repo = ensure_repo(Path(known.repo))
    if repo is None:
        return 2
    guard = WorktreePatchGuard(repo)

    if not remaining:
        parser.print_help()
        return 1

    command = remaining[0]
    args = remaining[1:]

    if command == "status":
        print(guard.status_summary())
        return 0

    if command == "quarantine":
        qparser = argparse.ArgumentParser(prog="gitquarantine quarantine")
        qparser.add_argument("--dir", required=True, help="Output directory for patch files.")
        qparser.add_argument("--category", help=_category_help())
        qargs, _ = qparser.parse_known_args(args)
        changes = guard.save_patch(Path(qargs.dir), category=qargs.category)
        if not changes:
            print("No changes to quarantine.")
            return 0
        print(f"Quarantined {len(changes)} change(s) under {qargs.dir}")
        for change in changes:
            print(f"[{change.category}] {change.original_relpath} -> {change.patch_path}")
        if not qargs.category and guard.has_stash():
            guard.stash_changes("gitquarantine: snapshot")
        return 0

    if command == "restore":
        rparser = argparse.ArgumentParser(prog="gitquarantine restore")
        rparser.add_argument("patch", help="Path to a saved patch file.")
        rargs = rparser.parse_args(args)
        try:
            guard.restore_patch(Path(rargs.patch))
        except GitError as exc:
            print(f"Failed to restore patch: {exc}", file=sys.stderr)
            return 1
        print(f"Restored patch: {rargs.patch}")
        return 0

    if command == "pop":
        if not guard.has_stash():
            print("No stashes available.")
            return 0
        try:
            guard.stash_pop()
        except GitError as exc:
            print(f"Failed to pop stash: {exc}", file=sys.stderr)
            return 1
        print("Popped latest stash.")
        return 0

    if command == "inspect":
        iparser = argparse.ArgumentParser(prog="gitquarantine inspect")
        iparser.add_argument("--patch", help="Show the contents of a patch file.")
        iargs, _ = iparser.parse_known_args(args)
        if iargs.patch:
            try:
                print((Path(iargs.patch)).read_text(encoding="utf-8"))
                return 0
            except OSError as exc:
                print(f"Failed to read patch: {exc}", file=sys.stderr)
                return 1
        print(guard.status_summary())
        return 0

    print(f"Unknown command: {command}", file=sys.stderr)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
