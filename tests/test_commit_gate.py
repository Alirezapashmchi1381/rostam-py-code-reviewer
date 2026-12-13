"""Tests for scripts/commit_gate.py (subprocess-level hook)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "scripts", "commit_gate.py")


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


def _run(cwd, command, env_extra=None):
    env = dict(os.environ)
    env.pop("PY_REVIEW_SKIP", None)
    env.update(env_extra or {})
    payload = json.dumps({"cwd": str(cwd), "tool_input": {"command": command}})
    return subprocess.run([sys.executable, GATE], input=payload, capture_output=True,
                          text=True, env=env)


def test_clean_tree_allows_commit(repo):
    assert _run(repo, "git commit -m ok").returncode == 0


def test_unreviewed_change_blocks_commit(repo):
    (repo / "app.py").write_text("x = 2\n")
    r = _run(repo, "git commit -m ok")
    assert r.returncode == 2
    assert "blocked" in r.stderr.lower()


def test_stamp_unblocks_commit(repo):
    (repo / "app.py").write_text("x = 2\n")
    stamp = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "stamp.py")],
                           cwd=str(repo), capture_output=True, text=True)
    assert stamp.returncode == 0 and "stamped" in stamp.stdout
    assert _run(repo, "git commit -m ok").returncode == 0


def test_new_edit_after_stamp_rearms_gate(repo):
    (repo / "app.py").write_text("x = 2\n")
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "stamp.py")],
                   cwd=str(repo), capture_output=True, text=True)
    (repo / "app.py").write_text("x = 3\n")
    assert _run(repo, "git commit -m ok").returncode == 2


def test_skip_env_var_allows_commit(repo):
    (repo / "app.py").write_text("x = 2\n")
    assert _run(repo, "git commit -m ok", {"PY_REVIEW_SKIP": "1"}).returncode == 0


def test_inline_skip_prefix_allows_commit(repo):
    (repo / "app.py").write_text("x = 2\n")
    assert _run(repo, "PY_REVIEW_SKIP=1 git commit -m ok").returncode == 0


def test_non_commit_command_passes_through(repo):
    (repo / "app.py").write_text("x = 2\n")
    assert _run(repo, "git status").returncode == 0