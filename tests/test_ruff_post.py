"""Tests for scripts/ruff_post.py (rule resolution only; Ruff itself is not required)."""
import os
import sys

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import ruff_post  # noqa: E402


def test_defaults():
    assert ruff_post.resolve_select(False, root="/nonexistent", env={}) == "E9,F,B,S,ASYNC"
    assert ruff_post.resolve_select(True, root="/nonexistent", env={}) == "E9,F,B,ASYNC"


def test_env_overrides_default():
    assert ruff_post.resolve_select(False, root="/nonexistent",
                                    env={"PY_REVIEW_RUFF_SELECT": "E,W6"}) == "E,W6"


def test_env_tests_var_overrides_default():
    assert ruff_post.resolve_select(True, root="/nonexistent",
                                    env={"PY_REVIEW_RUFF_SELECT_TESTS": "E"}) == "E"


def test_env_wins_over_pyproject(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.py-backend-reviewer]\nruff-select = "S,E"\n')
    out = ruff_post.resolve_select(False, root=str(tmp_path),
                                   env={"PY_REVIEW_RUFF_SELECT": "B"})
    assert out == "B"


def test_pyproject_used_when_no_env(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.py-backend-reviewer]\nruff-select = "S,E"\n')
    assert ruff_post.resolve_select(False, root=str(tmp_path), env={}) == "S,E"


def test_pyproject_tests_key_for_test_files(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.py-backend-reviewer]\nruff-select-tests = "E,F"\n')
    assert ruff_post.resolve_select(True, root=str(tmp_path), env={}) == "E,F"


def test_invalid_env_falls_back_to_default_and_warns(capsys):
    out = ruff_post.resolve_select(False, root="/nonexistent",
                                   env={"PY_REVIEW_RUFF_SELECT": "e9,f"})
    assert out == "E9,F,B,S,ASYNC"
    assert "invalid" in capsys.readouterr().err


def test_invalid_pyproject_value_falls_back_to_default(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.py-backend-reviewer]\nruff-select = "S, e9"\n')  # lowercase + space
    assert ruff_post.resolve_select(False, root=str(tmp_path), env={}) == "E9,F,B,S,ASYNC"


def test_malformed_pyproject_ignored(tmp_path):
    (tmp_path / "pyproject.toml").write_text("this is not [ valid toml")
    assert ruff_post.resolve_select(False, root=str(tmp_path), env={}) == "E9,F,B,S,ASYNC"


def test_is_test_file():
    assert ruff_post.is_test_file("tests/test_x.py")
    assert ruff_post.is_test_file("pkg/test_x.py")
    assert ruff_post.is_test_file("test_x.py")
    assert not ruff_post.is_test_file("pkg/main.py")