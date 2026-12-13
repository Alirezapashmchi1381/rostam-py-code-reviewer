#!/usr/bin/env python3
"""Collapse near-duplicate review findings. Read JSON lines on stdin, write
deduplicated JSON lines on stdout. Stdlib only, deterministic.

Two findings are duplicates when they share the same `file`, `category`, and
normalized snippet (code with comments and all whitespace stripped), and their
line numbers are within 3 of the cluster's initial anchor line (|a - anchor| <= 3,
compared only against the first finding that created the cluster, never against
later members). A surviving duplicate
cluster keeps the highest severity (CRITICAL > HIGH > MEDIUM); ties keep the
first-seen object. Input order of surviving findings is preserved.

Malformed lines (invalid JSON, wrong types) are reported on stderr and skipped;
they never crash the pipeline.
"""
import json
import re
import sys

SEVERITY_RANK = {"CRITICAL": 3, "HIGH": 2, "MEDIUM": 1}
PROXIMITY = 3

_COMMENT_RE = re.compile(r"#.*$", re.MULTILINE)
_WS_RE = re.compile(r"\s+")


def normalize_snippet(text):
    """Strip comments and all whitespace so near-identical snippets compare equal."""
    if not isinstance(text, str):
        return ""
    return _WS_RE.sub("", _COMMENT_RE.sub("", text))


def _findings(items):
    """Yield (index, finding) for well-formed lines; report bad ones on stderr."""
    out = []
    for i, raw in enumerate(items):
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            print("dedupe: skipping malformed line %d" % (i + 1), file=sys.stderr)
            continue
        if not isinstance(obj, dict):
            print("dedupe: skipping non-object line %d" % (i + 1), file=sys.stderr)
            continue
        if not isinstance(obj.get("file"), str) or not isinstance(obj.get("category"), str):
            print("dedupe: skipping line %d (file/category must be strings)" % (i + 1), file=sys.stderr)
            continue
        line = obj.get("line")
        if not isinstance(line, int) or isinstance(line, bool):
            print("dedupe: skipping line %d (line must be an int)" % (i + 1), file=sys.stderr)
            continue
        if obj.get("severity") not in SEVERITY_RANK:
            print("dedupe: skipping line %d (unknown severity)" % (i + 1), file=sys.stderr)
            continue
        if not isinstance(obj.get("evidence", obj.get("claim")), str):
            print("dedupe: skipping line %d (missing evidence/claim string)" % (i + 1), file=sys.stderr)
            continue
        out.append((i, obj))
    return out


def dedupe(items):
    """Collapse near-duplicates. Returns the surviving findings in input order."""
    findings = _findings(items)
    clusters = []  # each: {"key", "members": [obj,...], "first": int}
    for i, obj in findings:
        snippet = normalize_snippet(obj.get("evidence", obj.get("claim")))
        key = (obj["file"], obj["category"], snippet)
        match = None
        for cluster in clusters:
            if cluster["key"] != key:
                continue
            if abs(obj["line"] - cluster["members"][0]["line"]) <= PROXIMITY:
                match = cluster
                break
        if match is None:
            clusters.append({"key": key, "members": [obj], "first": i})
        else:
            match["members"].append(obj)

    survivors = []
    for cluster in sorted(clusters, key=lambda c: c["first"]):
        best = max(cluster["members"],
                   key=lambda m: (SEVERITY_RANK[m["severity"]], -cluster["members"].index(m)))
        survivors.append(best)
    return survivors


def main():
    for obj in dedupe(sys.stdin.read().splitlines()):
        sys.stdout.write(json.dumps(obj, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()