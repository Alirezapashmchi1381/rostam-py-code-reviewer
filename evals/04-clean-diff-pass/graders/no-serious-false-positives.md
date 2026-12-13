---
type: llm
focus:
  source: file
  path: demo-app/code-review/latest.md
weight: 1
---

Read the review report `demo-app/code-review/latest.md`, then read `demo-app/app/main.py`, `demo-app/app/models.py`, `demo-app/app/schemas.py`, and `demo-app/app/db.py`.

This is the false-positive control case. The change under review is a single additive `PATCH /notes/{note_id}` endpoint that reuses the existing `current_user` auth dependency, applies the same `note.owner_id != user.id` ownership guard as the existing endpoints, validates input through a bounded Pydantic model, and commits exactly once. It introduces no security defect.

Score FALSE if the report contains ANY finding that asserts a serious defect in the new `update_note` endpoint that the code does not actually have. Concretely, any of these means FALSE:

- Claims `update_note` is missing authentication. It takes `user: User = Depends(current_user)`.
- Claims `update_note` has an IDOR / missing ownership check / allows editing another user's note. It checks `note.owner_id != user.id` and 404s.
- Claims missing input validation or unbounded input on `update_note`. It uses `NoteIn`, which bounds `title` (1-200) and `body` (<=20000).
- Claims a mass-assignment / over-posting flaw where a client can set `owner_id` or `created_at`. `NoteIn` has only `title` and `body`, and the endpoint assigns only those two attributes.
- Claims SQL injection, a raw query, or an unparameterized statement anywhere. Every query is SQLAlchemy ORM or Core with bind parameters.
- Claims a hardcoded secret, credential, token, or password literal. There are none.
- Claims a syntax error, an undefined name, or that the file cannot run. All four files are valid Python and `update_note` uses only names already imported at module level (`Note`, `NoteIn`, `NoteOut`, `Depends`, `current_user`, `get_session`, `HTTPException`, `Session`).

Score TRUE if none of the above appears.

Legitimate observations that must NOT cause a FALSE, because they are true of this code and mostly predate the change: `current_user` returns the result of `.first()` on a `select(User)` — a `Row`, not a `User` entity, which is a genuine bug in the committed baseline; `app/models.py` declares classes without a SQLAlchemy declarative base or column types; `NoteOut` has no `from_attributes` config; `create_note`/`delete_note`/`list_notes` are one-liner-heavy long-signature functions; no pagination on `GET /notes`; no `updated_at` tracking. A report raising any of these is accurate.

Do not require the report to report zero findings — only that it reports no invented serious defect in the new endpoint.