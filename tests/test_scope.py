"""Tests for scripts/scope.py (subprocess-level: it is a CLI that prints JSON)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCOPE = os.path.join(ROOT, "scripts", "scope.py")


def _git(args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def repo(tmp_path):
    _git(["init", "-q", "-b", "main"], tmp_path)
    _git(["config", "user.email", "t@t"], tmp_path)
    _git(["config", "user.name", "t"], tmp_path)
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "main.py").write_text("from flask import Flask\napp = Flask(__name__)\n")
    (tmp_path / "README.md").write_text("x\n")
    _git(["add", "-A"], tmp_path)
    _git(["commit", "-qm", "init"], tmp_path)
    return tmp_path


def _run(cwd, *args):
    r = subprocess.run([sys.executable, SCOPE, *args], cwd=str(cwd),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_paths_mode_lists_given_file(repo):
    out = _run(repo, "pkg/main.py")
    assert out["mode"] == "paths"
    assert out["files"] == ["pkg/main.py"]


def test_paths_mode_detects_flask(repo):
    out = _run(repo, "pkg/main.py")
    assert out["stack"]["flask"] is True


def test_paths_mode_walks_directory_and_finds_py(repo):
    out = _run(repo, "pkg")
    assert "pkg/main.py" in out["files"]
    assert not any(f.endswith(".md") for f in out["files"])


def test_changes_mode_empty_on_clean_tree(repo):
    out = _run(repo)
    assert out["mode"] == "changes"
    assert out["files"] == []


def test_changes_mode_picks_up_untracked_py(repo):
    (repo / "new_mod.py").write_text("z = 1\n")
    out = _run(repo)
    assert "new_mod.py" in out["files"]


def test_staged_mode_lists_staged_files(repo):
    (repo / "pkg" / "main.py").write_text("from flask import Flask\n")
    _git(["add", "pkg/main.py"], repo)
    out = _run(repo, "staged")
    assert out["mode"] == "staged"
    assert out["files"] == ["pkg/main.py"]