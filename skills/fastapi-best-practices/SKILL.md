---
name: fastapi-best-practices
description: Production review checklist for FastAPI - event-loop blocking in async def, Depends() lifecycle and yield cleanup, response_model data leaks, lifespan, background tasks, pagination limits, upload limits, JWT/CORS settings, and Pydantic v2. Use whenever reviewing, writing, or debugging FastAPI code, including "why is my async endpoint slow/hanging" questions.
---

Flag these when reviewing FastAPI code. Load `references/async-pydantic-patterns.md` if async DB sessions or Pydantic models changed.

**Event loop (usually CRITICAL)**
- Blocking calls inside `async def` endpoints/dependencies: `requests.*`, `urllib`, `time.sleep`, sync DB drivers or sync SQLAlchemy `Session`, sync cloud SDKs (boto3), `subprocess.run`, large `open().read()`, CPU-heavy loops, bcrypt/argon hashing.
- Fix: plain `def` (runs in the threadpool), async equivalents (`httpx.AsyncClient`, `asyncio.sleep`, `AsyncSession`), or `await run_in_threadpool(...)` / `asyncio.to_thread`.
- `async def` with no `await` inside (pointless, and hides blocking code).
- `asyncio.create_task(...)` without keeping a reference (task can be garbage-collected mid-flight) or without error handling.

**Dependencies**
- DB sessions, HTTP clients, locks created in the route body instead of a `yield` dependency with `try/finally`.
- Mutable defaults in parameters/`Depends`; expensive objects rebuilt per request instead of `lru_cache`/lifespan state.
- Auth enforced per-route by memory; prefer `APIRouter(dependencies=[Depends(auth)])` and flag mutating routes outside it.

**Contracts & leaks**
- Missing `response_model` / return annotation (ORM attributes leak); using one model for input and output.
- Unbounded list endpoints: require `Query(le=100)`-style limits and offset/cursor pagination.
- `UploadFile` read fully into memory with no size/type validation.
- Raw `dict`/`Any` request bodies where a `BaseModel` with `Field` constraints belongs; `extra` not forbidden on write models (mass assignment).

**Lifecycle & jobs**
- `@app.on_event("startup"|"shutdown")` -> use `lifespan` with `asynccontextmanager`.
- `BackgroundTasks` for work needing retries/durability (billing, webhooks, email) -> Celery/ARQ/Temporal/outbox.

**Security config**
- `CORSMiddleware` with `allow_origins=["*"]` and `allow_credentials=True`.
- JWT decode without explicit `algorithms=[...]`, `verify_signature=False`, no `exp` check, secrets in code; docs/openapi exposed in prod when the API is private.
- `HTTPException` details that echo internal errors; broad `except Exception: pass`.
