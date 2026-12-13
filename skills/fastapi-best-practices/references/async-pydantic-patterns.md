# FastAPI async SQLAlchemy and Pydantic v2 patterns

**AsyncSession**
- Lazy-loading relationships in async code raises `MissingGreenlet`; require `selectinload`/`joinedload` or `lazy="raise"` on models, or `expire_on_commit=False` where objects are used after commit.
- `await session.commit()` needs `await session.rollback()` on exception (or `async with session.begin():`).
- Sharing one `AsyncSession` across concurrent tasks (`asyncio.gather`) - sessions are not concurrency-safe.
- `create_async_engine` per request; engine should live in lifespan. Check `pool_size`/`max_overflow`/`pool_pre_ping`.
- Sync `Session`/`engine` used inside `async def`.

**Pydantic v2** (only flag when the project is v2)
- `.dict()`->`.model_dump()`, `.json()`->`.model_dump_json()`, `.parse_obj()`->`.model_validate()`, `.from_orm()`->`model_validate(obj)` with `from_attributes=True`, `@validator`->`@field_validator`, `@root_validator`->`@model_validator`, `class Config`->`model_config = ConfigDict(...)`, `orm_mode`->`from_attributes`.
- `Optional[X]` without default is still required in v2; verify intent.
- Constraints missing on user input: `Field(min_length, max_length, ge, le, pattern)`; `EmailStr`/`HttpUrl` where relevant; `extra="forbid"` on write models.
- Secrets in models without `SecretStr`; `model_dump()` of internal models returned directly.
