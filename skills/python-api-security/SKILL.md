---
name: python-api-security
description: Security and data-access checklist for Python web APIs (Flask, FastAPI, Django-style) - authn/authz, IDOR, injection, SSRF, unsafe deserialization, secrets, data exposure, and SQLAlchemy session/N+1 issues. Use for any security review, "is this endpoint safe" question, or when auditing Python backend code for vulnerabilities.
---

Read `references/owasp-api-checklist.md` for the full checklist, then trace user input to sinks. Key rules:

- Treat auth as missing until you find where it is enforced (decorator, dependency, router/blueprint, middleware). Cite that location in the finding or the dismissal.
- Every object fetched by a client-supplied ID must be scoped to the caller (owner/tenant/role) - otherwise IDOR.
- Severity: use the shared taxonomy in `../severity-taxonomy.md` (read it before assigning `severity` to any finding).
- Never echo secret values in findings; reference file:line only.
