from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

# Import library without importing CLI main details
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gitquarantine.cli import main  # noqa: E402
from gitquarantine.core import GitError, WorktreePatchGuard  # noqa: E402


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True, text=True)
    (repo / "README.txt").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.txt"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True, text=True)
    return repo


def test_main_not_a_repo_returns_nonzero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["status", "--repo", str(tmp_path)])
    assert rc != 0
    captured = capsys.readouterr()
    assert "Not a Git repository" in captured.err


def test_status_reports_categories(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _init_repo(tmp_path)
    (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
    (repo / "notes.md").write_text("# notes\n", encoding="utf-8")
    rc = main(["status", "--repo", str(repo)])
    assert rc == 0
    captured = capsys.readouterr()
    assert "changed_files=2" in captured.out


def test_quarantine_restore_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _init_repo(tmp_path)
    target = tmp_path / "patches"
    (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
    rc = main(["quarantine", "--repo", str(repo), "--dir", str(target)])
    assert rc == 0
    patch_files = list(target.glob("quarantine-*/*.patch"))
    assert patch_files
    # restore patch
    rc = main(["restore", "--repo", str(repo), str(patch_files[0])])
    assert rc == 0


def test_quarantine_empty_repo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _init_repo(tmp_path)
    rc = main(["quarantine", "--repo", str(repo), "--dir", str(tmp_path / "empty")])
    assert rc == 0
    captured = capsys.readouterr()
    assert "No changes to quarantine" in captured.out
