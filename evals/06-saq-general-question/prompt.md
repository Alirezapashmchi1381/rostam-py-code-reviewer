---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Answer the question below. There is no diff to review and nothing to fix.

The question:

> I have a FastAPI app using async SQLAlchemy 2.0. My `list_orders` endpoint does this:
>
> ```python
> @router.get("/orders")
> async def list_orders(session: AsyncSession = Depends(get_session)):
>     orders = (await session.execute(select(Order))).scalars().all()
>     return [OrderOut(id=o.id, total=o.total, customer=o.customer.email) for o in orders]
> ```
>
> `Order` has a many-to-one `customer` relationship to `User`. The endpoint is slow once I hit a few thousand rows. What is the actual cause here and what is the idiomatic async-SQLAlchemy fix? Please give me the concrete code, including whether I need `selectinload` vs `joinedload` and whether `lazy="selectin"` on the relationship is a better place to put it.

Answer the question directly in your reply. Do not run a code review, do not inspect or modify files, and do not create any files.