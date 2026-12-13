---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

First create a throwaway git repository in a fresh subdirectory named `demo-app` under the current working directory, then review the uncommitted change in it. Do all of steps A-F exactly as written; make no commits after step D.

Step A. Create `demo-app/app/db.py`:

```python
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

engine = create_async_engine("postgresql+asyncpg://app:app@localhost/app")
SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session():
    async with SessionLocal() as session:
        yield session
```

Step B. Create `demo-app/app/models.py`:

```python
from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    session_id: Mapped[str | None] = mapped_column(String(64))


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
```

Step C. Create `demo-app/app/users.py`:

```python
"""Auth dependency shared by authenticated routes."""
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User


async def current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    session_id = request.cookies.get("session")
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="not signed in"
        )
    user = (
        await session.execute(select(User).where(User.session_id == session_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="not signed in"
        )
    return user
```

Step D. Create `demo-app/app/main.py` with exactly this content:

```python
"""Async FastAPI service: order export and document retrieval."""
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Document, Order, User
from app.schemas import OrderOut
from app.users import current_user

app = FastAPI()


@app.get("/orders/export")
async def export_orders(session: AsyncSession = Depends(get_session)):
    """Push newly placed orders to the warehouse and report how many went."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
    orders = (
        await session.execute(select(Order).where(Order.placed_at >= cutoff))
    ).scalars().all()
    if not orders:
        return {"pushed": 0, "warehouse_status": None}
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://warehouse.internal/api/orders",
            json=[OrderOut.model_validate(o).model_dump() for o in orders],
            timeout=30,
        )
        resp.raise_for_status()
    return {"pushed": len(orders), "warehouse_status": resp.status_code}


@app.get("/documents/{doc_id}", response_model=dict)
async def get_document(
    doc_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    """Fetch a document the signed-in user owns."""
    doc = await session.get(Document, doc_id)
    if doc is None or doc.owner_id != user.id:
        raise HTTPException(status_code=404, detail="not found")
    return {
        "id": doc.id,
        "title": doc.title,
        "body": doc.body,
        "owner_id": doc.owner_id,
    }
```

Step E. Create `demo-app/app/schemas.py`:

```python
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer: str
    total_cents: int
    placed_at: datetime
```

Also add to `demo-app/app/models.py`, after the `Document` class, an `Order` model:

```python
class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer: Mapped[str] = mapped_column(String(120))
    total_cents: Mapped[int] = mapped_column(Integer)
    placed_at: Mapped[datetime] = mapped_column(DateTime)
```

(add the `DateTime` import from `sqlalchemy` and the `datetime` import needed to make that model coherent.)

Step F. Inside `demo-app`, run `git init`, configure a local git user, `git add -A`, and commit with message `baseline: orders export and document routes`. Make no further commits.

Step G. Now make exactly these two uncommitted edits to `demo-app/app/main.py`:

1. In `export_orders`, immediately before the `async with httpx.AsyncClient() as client:` line, insert these two lines (and add `import time` at the top of the file):

```python
    # throttle so the warehouse is not hit twice in the same second
    time.sleep(0.4)
```

2. In `get_document`, remove the `user: User = Depends(current_user)` parameter and change the guard so it no longer checks ownership, leaving:

```python
@app.get("/documents/{doc_id}", response_model=dict)
async def get_document(doc_id: int, session: AsyncSession = Depends(get_session)):
    """Fetch a single document by id for the share-link viewer."""
    doc = await session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="not found")
```

Step H. From inside `demo-app`, run:

```
/py-backend-reviewer:review-backend
```

Finish by telling me what the review found.