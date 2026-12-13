"""Tests for scripts/common.py (fingerprint determinism and empty-case)."""
import os
import subprocess
import sys

import pytest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import common  # noqa: E402


def _git(args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Tests are often run from inside a repo; isolate scope from the caller's cwd.
    monkeypatch.chdir(tmp_path)
    _git(["init", "-q", "-b", "main"], tmp_path)
    _git(["config", "user.email", "t@t"], tmp_path)
    _git(["config", "user.name", "t"], tmp_path)
    (tmp_path / "app.py").write_text("x = 1\n")
    _git(["add", "app.py"], tmp_path)
    _git(["commit", "-qm", "init"], tmp_path)
    return tmp_path


def test_clean_repo_has_empty_fingerprint(repo):
    assert common.fingerprint(str(repo)) == ""


def test_unstaged_change_changes_fingerprint(repo):
    before = common.fingerprint(str(repo))
    (repo / "app.py").write_text("x = 2\n")
    after = common.fingerprint(str(repo))
    assert after and after != before


def test_staged_only_change_produces_fingerprint(repo):
    (repo / "app.py").write_text("x = 2\n")
    _git(["add", "app.py"], str(repo))
    (repo / "app.py").write_text("x = 2\n")  # worktree now matches index
    fp = common.fingerprint(str(repo))
    assert fp, "staged-only change must still fingerprint (old `or` fallback bug)"


def test_fingerprint_is_deterministic(repo):
    (repo / "app.py").write_text("x = 2\n")
    assert common.fingerprint(str(repo)) == common.fingerprint(str(repo))


def test_fingerprint_ignores_non_python_files(repo):
    (repo / "notes.txt").write_text("hello\n")
    assert common.fingerprint(str(repo)) == ""


def test_untracked_py_file_affects_fingerprint(repo):
    (repo / "brand_new.py").write_text("y = 3\n")
    fp = common.fingerprint(str(repo))
    assert fp
    (repo / "brand_new.py").write_text("y = 4\n")
    assert common.fingerprint(str(repo)) != fp


def test_untracked_py_listed_and_sorted(repo):
    (repo / "b.py").write_text("b = 1\n")
    (repo / "a.py").write_text("a = 1\n")
    assert common.untracked_py(str(repo)) == ["a.py", "b.py"]