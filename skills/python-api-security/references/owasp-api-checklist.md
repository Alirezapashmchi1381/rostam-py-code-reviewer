# OWASP-API oriented checklist for Python backends

**Authn/Authz**
- Mutating or data-returning route with no auth dependency/decorator and no router-level protection.
- Role checks done client-side or by trusting a role/`is_admin` field from the request body or token without server verification.
- BOLA/IDOR: `Model.query.get(id)` / `select(...).where(Model.id == id)` without owner/tenant filter. Includes nested resources (`/orgs/{org}/items/{id}` validating only `id`).
- Password handling: plaintext/MD5/SHA1/unsalted hashes; use argon2/bcrypt/scrypt. Timing-unsafe token compare (use `hmac.compare_digest`).
- JWT: `algorithms` not pinned, `none` allowed, no `exp`/`aud`/`iss` checks, long-lived tokens with no revocation.
- Rate limiting/lockout missing on login, OTP, password reset.

**Injection**
- SQL: f-strings/`%`/`.format` in `text()`, `execute()`, raw queries; dynamic `ORDER BY`/column names from input without an allow-list.
- Command: `subprocess(..., shell=True)` or `os.system` with input.
- Template/code: `eval`, `exec`, `render_template_string`, `jinja2.Template(user)`.
- Deserialization: `pickle.loads`, `yaml.load` (non-safe loader), `marshal`, `jsonpickle` on untrusted data.
- XXE / zip-slip / path traversal in archive or file handling.

**SSRF & outbound**
- `requests/httpx/urllib` on user-supplied URLs without scheme/host allow-list and private-IP (169.254.169.254, 10/8, 127/8) blocking; redirects followed blindly; no `timeout`.
- `verify=False` on TLS.

**Data exposure**
- Returning ORM objects/dicts that contain `password_hash`, tokens, API keys, internal flags, PII not needed by the client.
- Secrets/keys hardcoded or committed (`.env` in repo, keys in settings); secrets logged; verbose tracebacks to clients; `DEBUG` on.
- Overbroad CORS (`*` + credentials), missing security headers where HTML is served.

**Database integrity & performance**
- Missing rollback on exceptions, unclosed sessions, sessions shared across threads/tasks.
- N+1 in loops/serializers (needs `selectinload`/`joinedload`); unbounded `SELECT *`/`.all()` with no pagination.
- Check-then-write races (no unique constraint, no `FOR UPDATE`, no atomic update); multi-step writes without a transaction.
- Long transactions holding locks across external HTTP calls.

**Resource abuse**
- Unbounded uploads, request bodies, page sizes, regex (ReDoS), or recursion depth on user input.
