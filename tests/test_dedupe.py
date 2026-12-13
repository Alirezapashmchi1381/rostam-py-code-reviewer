"""Tests for scripts/dedupe.py."""
import json
import os
import sys

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import dedupe  # noqa: E402


def _line(**kw):
    base = {"file": "app.py", "line": 10, "category": "async-blocking",
            "severity": "HIGH", "evidence": "await blocking()"}
    base.update(kw)
    return json.dumps(base)


def test_exact_duplicate_nearby_lines_keeps_higher_severity():
    items = [_line(severity="MEDIUM"), _line(severity="CRITICAL"), _line(severity="HIGH")]
    out = dedupe.dedupe(items)
    assert len(out) == 1
    assert out[0]["severity"] == "CRITICAL"


def test_line_proximity_boundary():
    assert len(dedupe.dedupe([_line(line=10), _line(line=13)])) == 1   # diff 3: dup
    assert len(dedupe.dedupe([_line(line=10), _line(line=14)])) == 2   # diff 4: keep both


def test_different_category_not_deduped():
    items = [_line(category="async-blocking"), _line(category="sql-injection", line=10)]
    assert len(dedupe.dedupe(items)) == 2


def test_different_file_not_deduped():
    items = [_line(file="a.py"), _line(file="b.py")]
    assert len(dedupe.dedupe(items)) == 2


def test_whitespace_and_comments_stripped_for_snippet_match():
    a = _line(evidence="cursor = db.cursor()  # connect")
    b = _line(evidence="cursor=db.cursor()", line=11)
    assert len(dedupe.dedupe([a, b])) == 1


def test_distinct_snippets_same_line_not_deduped():
    items = [_line(evidence="db.execute(q)"), _line(evidence="os.system(cmd)")]
    assert len(dedupe.dedupe(items)) == 2


def test_input_order_preserved_for_survivors():
    items = [
        _line(file="a.py", line=5, category="x"),
        _line(file="b.py", line=5, category="x"),
        _line(file="a.py", line=50, category="x"),
    ]
    out = dedupe.dedupe(items)
    assert [o["file"] for o in out] == ["a.py", "b.py", "a.py"]


def test_claim_accepted_as_snippet_when_no_evidence():
    a = json.dumps({"file": "a.py", "line": 1, "category": "c",
                    "severity": "HIGH", "claim": "leaks connection"})
    b = json.dumps({"file": "a.py", "line": 2, "category": "c",
                    "severity": "MEDIUM", "claim": "leaks connection"})
    out = dedupe.dedupe([a, b])
    assert len(out) == 1 and out[0]["severity"] == "HIGH"


def test_malformed_lines_skipped_not_fatal():
    items = ["not json", json.dumps([1, 2]), _line(), json.dumps({"file": "a.py"})]
    out = dedupe.dedupe(items)
    assert len(out) == 1


def test_no_transitive_line_chaining():
    items = [_line(line=10, severity="MEDIUM"),
             _line(line=11, severity="CRITICAL"),
             _line(line=14, severity="HIGH")]
    out = dedupe.dedupe(items)
    assert len(out) == 2
    # 10+11 cluster resolves to CRITICAL; 14 is not bridged by 11
    assert out[0]["severity"] == "CRITICAL"
    assert out[1]["severity"] == "HIGH"


def test_empty_input():
    assert dedupe.dedupe([]) == []
    assert dedupe.dedupe(["", "  "]) == []