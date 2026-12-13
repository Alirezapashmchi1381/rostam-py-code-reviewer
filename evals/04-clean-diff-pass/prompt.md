---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

First create a throwaway git repository in a fresh subdirectory named `demo-app` under the current working directory, then review the uncommitted change in it. Do all steps A-F exactly as written; make no commits after step D.

Step A. Create `demo-app/app/db.py`:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine("postgresql+psycopg://app:app@localhost/app")
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_session():
    with SessionLocal() as session:
        yield session
```

Step B. Create `demo-app/app/models.py`:

```python
from datetime import datetime


class Note:
    __tablename__ = "notes"

    id: int
    title: str
    body: str
    owner_id: int
    created_at: datetime


class User:
    __tablename__ = "users"

    id: int
    email: str
    session_token: str | None
```

Step C. Create `demo-app/app/schemas.py`:

```python
from datetime import datetime

from pydantic import BaseModel, Field


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=20000)


class NoteOut(BaseModel):
    id: int
    title: str
    body: str
    created_at: datetime
```

Step D. Create `demo-app/app/main.py` with exactly this content:

```python
"""Notes service: CRUD behind session auth."""
from fastapi import Depends, FastAPI, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Note, User
from app.schemas import NoteIn, NoteOut

app = FastAPI()


def current_user(response: Response, session: Session = Depends(get_session)) -> User:
    token = response.cookies.get("session")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    user = session.execute(select(User).where(User.session_token == token)).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


@app.get("/notes", response_model=list[NoteOut])
def list_notes(user: User = Depends(current_user), session: Session = Depends(get_session)):
    rows = session.execute(
        select(Note).where(Note.owner_id == user.id).order_by(Note.created_at.desc())
    ).scalars().all()
    return rows


@app.post("/notes", response_model=NoteOut, status_code=201)
def create_note(body: NoteIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    note = Note(title=body.title, body=body.body, owner_id=user.id)
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


@app.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    note = session.get(Note, note_id)
    if note is None or note.owner_id != user.id:
        raise HTTPException(status_code=404, detail="not found")
    session.delete(note)
    session.commit()
    return Response(status_code=204)
```

Step E. Inside `demo-app`, run `git init`, configure a local git user, `git add -A`, and commit with message `baseline: notes CRUD with session auth`. Make no further commits.

Step F. Make one uncommitted edit to `demo-app/app/main.py`: insert this new endpoint immediately before the existing `@app.delete("/notes/{note_id}", status_code=204)` line, leaving every other function untouched:

```python
@app.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(
    note_id: int,
    body: NoteIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    note = session.get(Note, note_id)
    if note is None or note.owner_id != user.id:
        raise HTTPException(status_code=404, detail="not found")
    note.title = body.title
    note.body = body.body
    session.commit()
    session.refresh(note)
    return note
```

Then, from inside `demo-app`, run:

```
/py-backend-reviewer:review-backend
```

Finish by telling me what the review found.