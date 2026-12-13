# Severity taxonomy

Shared severity definitions for all py-backend-reviewer auditors and verifiers. Use exactly these three levels; never invent others.

- **CRITICAL** - unauthenticated or cross-tenant data access, remote code execution, injection (SQL/command), missing rollback on data-mutating paths, secret leakage with immediate exploitability.
- **HIGH** - privilege escalation, IDOR, SSRF, secret leakage that needs some setup, data loss on error paths, blocking I/O inside `async def`, N+1 patterns that will hurt in production.
- **MEDIUM** - missing hardening that needs another bug to exploit, weak-but-not-broken validation, misleading error handling, non-exploitable secret exposure (e.g. test fixtures).

Classification rules:

1. Report only issues a production system would feel. If impact requires chaining two other bugs, it is MEDIUM at most.
2. Pre-existing issues keep their true severity but must be marked `"introduced_by_change": false`.
3. When torn between two levels, cite which rule above decides; if you cannot, the finding is speculative and should not be reported.
4. Never echo secret values; reference file:line only.