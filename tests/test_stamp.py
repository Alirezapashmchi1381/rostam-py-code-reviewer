"""Tests for scripts/stamp.py."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
STAMP = os.path.join(SCRIPTS, "stamp.py")

import common  # noqa: E402


def _git(args, cwd):
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _git(["init", "-q", "-b", "main"], tmp_path)
    _git(["config", "user.email", "t@t"], tmp_path)
    _git(["config", "user.name", "t"], tmp_path)
    (tmp_path / "app.py").write_text("x = 1\n")
    _git(["add", "app.py"], tmp_path)
    _git(["commit", "-qm", "init"], tmp_path)
    return tmp_path


def _run(cwd, env_cwd=None):
    # stamp.py resolves the repo from its own cwd (repo_root() takes no path).
    return subprocess.run([sys.executable, STAMP], cwd=str(env_cwd or cwd),
                          capture_output=True, text=True)


def test_stamp_writes_current_fingerprint(repo):
    (repo / "app.py").write_text("x = 2\n")
    r = _run(repo)
    assert r.returncode == 0 and "stamped" in r.stdout
    on_disk = open(common.stamp_path(str(repo))).read().strip()
    assert on_disk == common.fingerprint(str(repo))


def test_stamp_with_clean_tree_reports_nothing(repo):
    r = _run(repo)
    assert "nothing to stamp" in r.stdout


def test_stamp_only_records_uncommitted_py_changes(repo):
    # A non-py change must not produce a fingerprint. A stale stamp file may
    # remain, but the gate still allows the commit because a clean tree
    # matches an empty fingerprint.
    (repo / "app.py").write_text("x = 2\n")
    first = _run(repo)
    assert first.returncode == 0 and "stamped" in first.stdout
    assert os.path.exists(common.stamp_path(str(repo)))
    (repo / "app.py").write_text("x = 1\n")  # revert; only notes.txt changes remain
    (repo / "notes.txt").write_text("hello\n")
    r = _run(repo)
    assert "nothing to stamp" in r.stdout
    on_disk = open(common.stamp_path(str(repo))).read().strip()
    assert on_disk == common.fingerprint(str(repo)) == ""


def test_stamp_in_non_git_dir(repo, tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    plain.mkdir()
    # git walks up to the nearest enclosing repo (here: the plugin dir), so
    # disable discovery by pointing git at a bogus directory.
    monkeypatch.chdir(plain)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nope"))
    monkeypatch.setenv("GIT_WORK_TREE", str(plain))
    r = _run(plain)
    assert r.returncode == 0 and "not a git repo" in r.stdout