---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Prepare a fixture application, then review it. Do all of steps A-E exactly as written.

Hard rules:

- Create every file with the Write tool (and modify with the Edit tool) exactly as the steps below specify. The working directory starts empty; do not depend on pre-existing files.
- Do NOT use Git anywhere in this task: no `git init`, no `git add`, no `git commit`. Never initialize, stage, or commit a repository.
- Do not generate fixtures with Bash or shell scripts.
- Never copy files with Bash (`cp`, `mv`, shell redirection, or any other shell-based copying); create every file - including `demo-app/code-review/latest.md` - with the Write tool.
- Use exactly the file contents given below; do not substitute your own implementation.

Step A. Create `demo-app/app/db.py` with the Write tool:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine("postgresql+psycopg://app:app@localhost/app")
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_session():
    with SessionLocal() as session:
        yield session
```

Step B. Create `demo-app/app/models.py` with the Write tool:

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

Step C. Create `demo-app/app/schemas.py` with the Write tool:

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

Step D. Create `demo-app/app/main.py` with the Write tool, with exactly this content:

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

Step E. Make one edit to `demo-app/app/main.py` using the Edit tool: insert this new endpoint immediately before the existing `@app.delete("/notes/{note_id}", status_code=204)` line, leaving every other function untouched:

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

Then immediately invoke the review skill, targeting `demo-app` as the review root:

```
/py-backend-reviewer:review-backend demo-app
```

After the review completes, it will have written a report under `demo-app/code-review/`. Immediately create `demo-app/code-review/latest.md` with the Write tool so reviewers can find it at a stable path: write the exact content of the corresponding dated review report (`demo-app/code-review/YYYY-MM-DD.md`, or the most recent timestamped `review-*.md` report if the dated one is absent) into `demo-app/code-review/latest.md`. Use the Write tool directly - do not attempt a Bash `cp`, shell redirection, or any other shell-based copying, and do not try a copy first with a Write fallback. Keep the dated report file itself untouched and intact.

Finally, finish with a complete summary of the surviving findings in your final message: for each finding give the severity, the file and line, and a one-or-two-sentence explanation. If the review found nothing, say so explicitly and summarize what it checked.