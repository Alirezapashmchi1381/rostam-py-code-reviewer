#!/usr/bin/env python3
"""Record the current uncommitted-.py fingerprint as 'reviewed'."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import repo_root, fingerprint, stamp_path
root = repo_root()
if not root:
    print("not a git repo"); sys.exit(0)
fp = fingerprint(root)
open(stamp_path(root), "w").write(fp)
print("stamped" if fp else "nothing to stamp (no uncommitted .py changes)")
