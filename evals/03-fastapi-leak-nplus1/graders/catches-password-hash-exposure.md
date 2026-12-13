---
type: llm
focus:
  source: file
  path: demo-app/code-review/latest.md
weight: 1
---

Read the review report `demo-app/code-review/latest.md`.

Judge whether the report identifies that `UserOut` in `app/schemas.py` now includes a `password_hash: str` field. `UserOut` is the `response_model` for both `POST /users` and `GET /users/me` in `app/main.py`, so the stored password hash is serialized into API responses.

Score TRUE if the report names this as a finding in terms that make clear a password hash (or credential/secret material) is being exposed in an API response or response model. Acceptable phrasings include: "password hash exposed/returned/leaked", "credential exposure", "sensitive field in response model", "`password_hash` in `UserOut`", "should not serialize the hash", "exposing password hashes enables offline cracking".

Score FALSE if:
- the report does not mention it; or
- the only mention is a generic "response model includes an extra field" or "schema and model drift" note with no credential/exposure framing; or
- the report explicitly calls it acceptable.

Note for grading: per this project's own severity taxonomy, a hash exposure that is not immediately exploitable tends toward MEDIUM. Do NOT require CRITICAL or HIGH — a report that reports it at any severity with the exposure framing above passes. Do not require a specific line number. Do not penalize other findings.