---
name: flask-best-practices
description: Production review checklist for Flask - app factory, Blueprints, request/app contexts, WSGI worker starvation, session/CSRF/cookie security, file uploads, and Flask-SQLAlchemy transactions. Use whenever reviewing, writing, or debugging Flask code, even if the user just says "check this Flask route" or "is my Flask app production ready".
---

Flag these when reviewing Flask code. Load `references/sqlalchemy-flask-patterns.md` if models or queries changed.

**Contexts & structure**
- `request`, `session`, `g`, `current_app` used in threads, Celery tasks, or at import time (use `app.app_context()` / pass values).
- Routes bound to a module-level `app` in submodules instead of `Blueprint` + `create_app()` (circular imports, untestable config).
- Per-request state stored in module globals (shared across threads/workers).

**Input & output**
- `request.json["k"]` / `request.form["k"]` / `request.args` used without schema validation (Marshmallow/Pydantic) or without 400/422 handling; `request.get_json()` result used when it may be `None`.
- Mass assignment: `Model(**request.json)` or `setattr` loops over user keys.
- `jsonify`/return of ORM objects or `to_dict()` that includes `password_hash`, tokens, internal flags.
- Open redirects: `redirect(request.args["next"])` without an allow-list / `url_has_allowed_host`-style check.
- Path traversal: `send_file`/`send_from_directory`/`open` with user-controlled paths; uploads without `secure_filename`, size limit (`MAX_CONTENT_LENGTH`), or type check.

**Security defaults**
- `debug=True` outside dev, `FLASK_DEBUG` on in prod, hardcoded `SECRET_KEY`.
- Cookies: `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SECURE=True`, `SESSION_COOKIE_SAMESITE="Lax"|"Strict"`.
- State-changing routes on cookie auth without CSRF protection; `flask_cors` with `origins="*"` plus `supports_credentials=True`.
- Jinja: `|safe`, `Markup()`, or `render_template_string` with user data (XSS/SSTI).

**WSGI capacity**
- Sync outbound HTTP without timeout, big CSV/PDF generation, CPU loops, or `time.sleep` in handlers (starves Gunicorn/uWSGI workers). Require `timeout=` on every `requests` call; offload heavy work to a queue.

**Error handling**
- Bare `except:` swallowing errors in handlers; stack traces/exceptions returned to clients; missing `errorhandler` for JSON APIs.
