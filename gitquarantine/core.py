from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


class GitError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class QuarantinedChange:
    patch_path: Path
    category: str
    original_relpath: Path


def _run_git(*args: str, cwd: Path) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=os.fspath(cwd),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise GitError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def _run_git_any(*args: str, cwd: Path, allowed=(0,)) -> tuple[str, int]:
    result = subprocess.run(
        ["git", *args],
        cwd=os.fspath(cwd),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode not in allowed:
        raise GitError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip(), result.returncode


def _run_git_input(input_text: str, *args: str, cwd: Path) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=os.fspath(cwd),
        check=False,
        input=input_text,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise GitError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


class WorktreePatchGuard:
    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()

    def is_git_repo(self) -> bool:
        if not self.repo_root.exists() or not self.repo_root.is_dir():
            return False
        git_dir = self.repo_root / ".git"
        return git_dir.exists()

    def changed_files(self) -> List[Path]:
        if not self.is_git_repo():
            return []
        raw = _run_git("status", "--porcelain", "--untracked-files=all", cwd=self.repo_root)
        files: List[Path] = []
        if not raw:
            return files
        for line in raw.splitlines():
            if not line:
                continue
            parts = line.split(" ", 1)
            if len(parts) < 2:
                continue
            relpath = parts[1].strip()
            if relpath:
                files.append(Path(relpath))
        return files

    def category_for(self, relpath: Path) -> str:
        name = relpath.name.lower()
        if name in {"pyproject.toml", "setup.cfg", "requirements.txt", "setup.py"}:
            return "config"
        if relpath.suffix.lower() in {".py", ".rs", ".go", ".ts", ".js", ".toml", ".yaml", ".yml"}:
            return "code"
        if relpath.suffix.lower() in {".md", ".rst", ".txt"}:
            return "docs"
        if relpath.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".gif", ".ico"}:
            return "asset"
        return "other"

    def stash_changes(self, message: str) -> None:
        _run_git("stash", "push", "-u", "-m", message, cwd=self.repo_root)

    def stash_pop(self) -> None:
        _run_git("stash", "pop", cwd=self.repo_root)

    def has_stash(self) -> bool:
        out = _run_git("stash", "list", cwd=self.repo_root)
        return bool(out.strip())

    def save_patch(self, target_dir: Path, category: Optional[str] = None) -> List[QuarantinedChange]:
        files = self.changed_files()
        if not files:
            return []
        patch_dir = target_dir / f"quarantine-{_timestamp()}"
        patch_dir.mkdir(parents=True, exist_ok=True)
        status_output = _run_git(
            "status",
            "--porcelain",
            "--untracked-files=all",
            cwd=self.repo_root,
        )
        status_map = {}
        for line in status_output.splitlines():
            if not line:
                continue
            parts = line.split(" ", 1)
            if len(parts) < 2:
                continue
            status_map[parts[1].strip()] = parts[0]
        changes: List[QuarantinedChange] = []
        for relpath in files:
            status = status_map.get(str(relpath), "")
            content = _patch_for(self.repo_root, relpath, status)
            safe_name = _safe_rel_name(relpath)
            patch_file = patch_dir / f"{safe_name}.patch"
            patch_file.write_text(content, encoding="utf-8")
            cat = category or self.category_for(relpath)
            changes.append(
                QuarantinedChange(
                    patch_path=patch_file,
                    category=cat,
                    original_relpath=relpath,
                )
            )
        return changes

    def restore_patch(self, patch_path: Path) -> None:
        if not patch_path.exists():
            raise GitError(f"Missing patch file: {patch_path}")
        patch_text = patch_path.read_text(encoding="utf-8")
        _apply_unified_patch(self.repo_root, patch_text)

    def status_summary(self) -> str:
        files = self.changed_files()
        counts: dict[str, int] = {}
        for relpath in files:
            counts[self.category_for(relpath)] = counts.get(self.category_for(relpath), 0) + 1
        summary = (
            f"changed_files={len(files)}\n"
            f"categories={counts}\n"
            f"quarantined={'true' if self.has_stash() else 'false'}"
        )
        return summary


def apply_change(patch_path: Path, repo_root: Path) -> None:
    guard = WorktreePatchGuard(repo_root)
    guard.restore_patch(patch_path)


def create_patch(repo_root: Path, target_dir: Path) -> List[QuarantinedChange]:
    guard = WorktreePatchGuard(repo_root)
    return guard.save_patch(target_dir)


def load_patch(patch_path: Path) -> str:
    return Path(patch_path).read_text(encoding="utf-8")


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _safe_rel_name(relpath: Path) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(relpath))


def _patch_for(repo_root: Path, relpath: Path, status: str) -> str:
    if status.startswith("?"):
        return _format_new_file_patch(repo_root, relpath)
    if status.startswith("A"):
        return _run_git_input("", "diff", "--cached", "--", str(relpath), cwd=repo_root)
    return _run_git("diff", "--", str(relpath), cwd=repo_root)


def _format_new_file_patch(repo_root: Path, relpath: Path) -> str:
    path = repo_root / relpath
    if not path.exists():
        return ""
    header = f"diff --git a/{relpath.as_posix()} b/{relpath.as_posix()}\n"
    header += f"new file mode 100644\n"
    header += f"--- /dev/null\n+++ b/{relpath.as_posix()}\n"
    body_lines = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, start=1):
            body_lines.append(f"+{line}")
    except UnicodeDecodeError:
        return ""
    return header + "\n".join(body_lines)


def _apply_unified_patch(repo_root: Path, patch_text: str) -> None:
    hunk_re = re.compile(r"^@@ -(?P<old_start>\d+)(?:,(?P<old_len>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_len>\d+))? @@")
    current_path: Path | None = None
    current_lines: list[str] = []
    for raw_line in patch_text.splitlines():
        if raw_line.startswith("diff --git "):
            if current_path and current_lines:
                current_path.write_text("\n".join(current_lines).rstrip("\n") + "\n", encoding="utf-8")
            current_path = None
            current_lines = []
            parts = raw_line.split(" ")
            if len(parts) >= 4:
                start = parts[2][2:] if parts[2].startswith("a/") else parts[2]
                end = parts[3][2:] if parts[3].startswith("b/") else parts[3]
                candidate = repo_root / end
                current_path = candidate
            continue
        if raw_line.startswith("--- ") or raw_line.startswith("+++ "):
            continue
        if raw_line.startswith("@@"):
            if current_path and current_lines:
                current_path.write_text("\n".join(current_lines).rstrip("\n") + "\n", encoding="utf-8")
                current_lines = []
            continue
        if current_path is None:
            continue
        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            current_lines.append(raw_line[1:])
        elif not raw_line.startswith("-"):
            current_lines.append(raw_line[1:])
    if current_path and current_lines:
        current_path.write_text("\n".join(current_lines).rstrip("\n") + "\n", encoding="utf-8")

