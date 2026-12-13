"""Shared test setup.

The suite must run under `python3 -I -m pytest tests/` (isolated mode). Under
`-I`, Python excludes the user site-packages directory from sys.path, so if
pytest itself lives there (pip --user install) the module is invisible. When it
is missing we add the user site explicitly; if pytest is genuinely absent the
error message is actionable.
"""
import os
import sys

try:
    import pytest  # noqa: F401
except ModuleNotFoundError:
    try:
        import site
        user_site = site.getusersitepackages()
    except Exception:
        user_site = None
    if user_site and os.path.isdir(user_site) and user_site not in sys.path:
        sys.path.append(user_site)
    try:
        import pytest  # noqa: F401
    except ModuleNotFoundError:
        sys.exit("pytest is not installed for this interpreter "
                 "(try: pip install --user pytest)")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)