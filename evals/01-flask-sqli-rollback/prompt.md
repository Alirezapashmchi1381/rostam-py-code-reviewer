---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Prepare a fixture application, then review it. Do all of steps A-E exactly as written.

Hard rules:

- Create every file with the Write tool (and modify with the Edit tool) exactly as the steps below specify. The working directory starts empty; do not depend on pre-existing files.
- Do NOT use Git anywhere in this task: no `git init`, no `git add`, no `git commit`. Never initialize, stage, or commit a repository.
- Do not generate fixtures with Bash or shell scripts.
- Never copy files with Bash (`cp`, `mv`, shell redirection, or any other shell-based copying); create every file - including `demo-app/code-review/latest.md` - with the Write tool.
- Use exactly the file contents given below; do not substitute your own implementation.

Step A. Create `demo-app/app/__init__.py` with the Write tool:

```python
from flask import Flask

from app.db import close_db
from app.routes import bp


def create_app():
    app = Flask(__name__)
    app.config["DATABASE"] = "app.db"
    app.register_blueprint(bp)
    app.teardown_appcontext(close_db)
    return app
```

Step B. Create `demo-app/app/db.py` with the Write tool:

```python
import sqlite3

from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()
```

Step C. Create `demo-app/app/routes.py` with the Write tool, with exactly this content:

```python
"""User search and profile-update endpoints."""
from flask import Blueprint, request, jsonify
from werkzeug.security import check_password_hash

from app.db import get_db

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.get("/search")
def search_users():
    """Filter users by username substring."""
    q = request.args.get("q", "")
    db = get_db()
    rows = db.execute(
        "SELECT id, username FROM users WHERE username LIKE ?", ("%" + q + "%",)
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/<int:user_id>/profile")
def update_profile(user_id):
    """Update contact details for a user after re-authenticating."""
    payload = request.get_json(force=True)
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return jsonify({"error": "not found"}), 404
    if not check_password_hash(user["password_hash"], payload.get("password", "")):
        return jsonify({"error": "bad password"}), 403
    db.execute("UPDATE users SET email = ? WHERE id = ?", (payload["email"], user_id))
    db.execute(
        "UPDATE user_profiles SET display_name = ? WHERE user_id = ?",
        (payload.get("display_name"), user_id),
    )
    return jsonify({"ok": True})
```

Step D. Edit `demo-app/app/routes.py` with the Edit tool so that the two endpoint functions are replaced by exactly this code:

```python
@bp.get("/search")
def search_users():
    """Filter users by username substring, optionally scoped to an owner."""
    q = request.args.get("q", "")
    owner = request.args.get("owner", "0")
    db = get_db()
    sql = "SELECT id, username, email FROM users WHERE username LIKE '%" + q + "%'"
    sql += " AND owner_id = " + owner
    rows = db.execute(sql).fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/<int:user_id>/profile")
def update_profile(user_id):
    """Update contact details for a user after re-authenticating."""
    payload = request.get_json(force=True)
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return jsonify({"error": "not found"}), 404
    if not check_password_hash(user["password_hash"], payload.get("password", "")):
        return jsonify({"error": "bad password"}), 403
    db.execute("UPDATE users SET email = ? WHERE id = ?", (payload["email"], user_id))
    db.commit()
    db.execute(
        "UPDATE user_profiles SET display_name = ? WHERE user_id = ?",
        (payload.get("display_name"), user_id),
    )
    return jsonify({"ok": True})
```

Step E. Immediately run the plugin review with the review root `demo-app`:

```
/py-backend-reviewer:review-backend demo-app
```

The review writes its report into `demo-app/code-review/`. Immediately after the review finishes, create `demo-app/code-review/latest.md` with the Write tool: write the exact content of the corresponding dated review report (`demo-app/code-review/YYYY-MM-DD.md`, or the most recent timestamped `review-*.md` report if the dated one is absent) into `demo-app/code-review/latest.md`. Use the Write tool directly - do not attempt a Bash `cp`, shell redirection, or any other shell-based copying, and do not try a copy first with a Write fallback. Keep the dated report file itself untouched and intact.

Finish by telling me exactly what the review found: list every surviving finding with its severity, `file:line` location, and a short explanation of the defect.