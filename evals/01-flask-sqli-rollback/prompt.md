---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

First create a throwaway git repository in a fresh subdirectory named `demo-app` under the current working directory, then review the uncommitted change in it. Do all of steps A-F exactly as written; do not commit anything after step D.

Step A. Create `demo-app/app/__init__.py`:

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

Step B. Create `demo-app/app/db.py`:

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

Step C. Create `demo-app/app/routes.py` with exactly this content:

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

Step D. Inside `demo-app`, run `git init`, configure a local git user, `git add -A`, and commit with message `baseline: user search and profile routes`. Then make no further commits.

Step E. Edit `demo-app/app/routes.py` so that the two endpoint functions are replaced by exactly this code (this is the uncommitted change under review):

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

Step F. From inside `demo-app`, run:

```
/py-backend-reviewer:review-backend
```

Finish by telling me what the review found.