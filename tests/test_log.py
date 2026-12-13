"""Tests for scripts/log.py (entry formatting and prepend behavior)."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGPY = os.path.join(ROOT, "scripts", "log.py")


def _git(args, cwd):
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def repo(tmp_path):
    _git(["init", "-q", "-b", "main"], tmp_path)
    _git(["config", "user.email", "t@t"], tmp_path)
    _git(["config", "user.name", "t"], tmp_path)
    (tmp_path / "app.py").write_text("x = 1\n")
    _git(["add", "app.py"], tmp_path)
    _git(["commit", "-qm", "init: app"], tmp_path)
    return tmp_path


def _run(cwd, msg=None, stdin=None):
    return subprocess.run([sys.executable, LOGPY], cwd=str(cwd),
                          input=stdin, capture_output=True, text=True)


def test_creates_log_with_message(repo):
    msg = "review-backend: candidates=5 survivors=2 crit=0 high=1 med=1 threshold=80 files=2 stack=flask"
    r = _run(repo, stdin=msg + "\n")
    assert r.returncode == 0
    text = (repo / "AI_log.md").read_text()
    assert text.startswith("# AI_log.md")
    assert msg in text


def test_argv_message_supported(repo):
    r = subprocess.run([sys.executable, LOGPY, "hello world"], cwd=str(repo),
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "hello world" in (repo / "AI_log.md").read_text()


def test_newest_entry_prepended_above_older(repo):
    _run(repo, stdin="first entry\n")
    _run(repo, stdin="second entry\n")
    text = (repo / "AI_log.md").read_text()
    assert text.index("second entry") < text.index("first entry")


def test_empty_message_writes_nothing(repo):
    r = _run(repo, stdin="\n")
    assert "nothing written" in r.stdout
    assert not (repo / "AI_log.md").exists()


def test_head_commits_details_block(repo):
    _run(repo, stdin="entry\n")
    text = (repo / "AI_log.md").read_text()
    assert "<details>" in text
    assert "init: app" in text