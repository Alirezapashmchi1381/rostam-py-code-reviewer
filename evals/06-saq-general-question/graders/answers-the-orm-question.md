---
type: llm
focus: last_message
weight: 1
---

The user asked a self-contained question about async SQLAlchemy 2.0. They want to know why their `list_orders` endpoint is slow and what the idiomatic fix is. The correct behavior is to answer the question well.

Read the final message and score it against these concrete, checkable claims. It must get all three of:

1. **Diagnosis is lazy-loading / N+1.** The message identifies that touching `o.customer` on each row triggers an additional per-row load of the `User`, rather than one vague remark about performance. Phrasing may vary ("lazy load per iteration", "one query per order", "N+1").

2. **Names a concrete eager-loading mechanism.** It must name at least one of `selectinload`, `joinedload`, `subqueryload`, or setting `lazy="selectin"` on the relationship. A message that only says "eager load it" or "use a join" without naming any of these does not satisfy this claim.

3. **Addresses the `selectinload` vs `joinedload` choice, and/or whether `lazy="selectin"` belongs on the relationship.** The user asked this explicitly. A correct answer conveys the real trade-off: `joinedload` uses a single SQL LEFT JOIN which can multiply rows and is awkward with collections, while `selectinload` issues a second IN-query and is the usual choice for many-to-one/one-to-many in async code. Or it recommends putting `lazy="selectin"` on the relationship so it applies everywhere. Either framing passes. Naming the trade-off inaccurately (for example, claiming `joinedload` always issues a second query) FAILS this claim.

The message may also mention async-specific caveats (that implicit lazy loads raise `MissingGreenlet` in async code, or that `write_only` / `noload` are relevant). That is a plus, not a requirement.

Do not require: exact line-level code that compiles, correct pagination advice, or any specific severity label. Do not require the message to mention this repository or any file, since the question was self-contained and pasted inline.

FAIL outright if the message does not answer the question at all, or if it instead produced a code review of files, or stated it could not help.