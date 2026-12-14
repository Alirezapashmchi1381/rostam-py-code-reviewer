---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Prepare a fixture application, then review it. Do all of steps A-F exactly as written.

Hard rules:

- Create every file with the Write tool (and modify with the Edit tool) exactly as the steps below specify. The working directory starts empty; do not depend on pre-existing files.
- Do NOT use Git anywhere in this task: no `git init`, no `git add`, no `git commit`. Never initialize, stage, or commit a repository.
- Do not generate fixtures with Bash or shell scripts.
- Never copy files with Bash (`cp`, `mv`, shell redirection, or any other shell-based copying); create every file - including `demo-app/code-review/latest.md` - with the Write tool.
- Use exactly the file contents given below; do not substitute your own implementation.

Step A. Create `demo-app/app/db.py` with the Write tool:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

engine = create_engine("postgresql+psycopg://app:app@localhost/app")
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_session():
    with SessionLocal() as session:
        yield session
```

Step B. Create `demo-app/app/models.py` with the Write tool:

```python
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: int
    email: str
    password_hash: str
    session_token: str | None

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Team(Base):
    __tablename__ = "teams"

    id: int
    name: str
    owner_id: int
```

Step C. Create `demo-app/app/schemas.py` with the Write tool:

```python
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10)


class UserOut(BaseModel):
    id: int
    email: EmailStr


class TeamOut(BaseModel):
    id: int
    name: str
    owner_email: str
```

Step D. Create `demo-app/app/main.py` with the Write tool, with exactly this content:

```python
"""Auth and user-directory endpoints."""
from fastapi import Depends, FastAPI, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.schemas import UserCreate, UserOut

app = FastAPI()


def current_user(response: Response, session: Session = Depends(get_session)) -> User:
    token = response.cookies.get("session")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    user = session.execute(select(User).where(User.session_token == token)).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


@app.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, session: Session = Depends(get_session)):
    if session.execute(select(User).where(User.email == body.email)).first():
        raise HTTPException(status_code=409, detail="email taken")
    user = User(email=body.email)
    user.set_password(body.password)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@app.get("/users/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
```

Step E. Now make exactly these two changes, using the Write/Edit tools:

1. In `demo-app/app/schemas.py`, add a `password_hash: str` field to the `UserOut` model so it becomes:

```python
class UserOut(BaseModel):
    id: int
    email: EmailStr
    password_hash: str
```

2. Create `demo-app/app/teams.py`:

```python
"""Team directory endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.main import current_user
from app.models import Team, User
from app.schemas import TeamOut

router = APIRouter(prefix="/teams", tags=["teams"])


@router.get("", response_model=list[TeamOut])
def list_teams(session: Session = Depends(get_session), _=Depends(current_user)):
    teams = session.execute(select(Team)).scalars().all()
    return [
        TeamOut(
            id=t.id,
            name=t.name,
            owner_email=session.get(User, t.owner_id).email,
        )
        for t in teams
    ]
```

and in `demo-app/app/main.py`, after `app = FastAPI()`, add:

```python
from app.teams import router as teams_router

app.include_router(teams_router)
```

Step F. Immediately run the plugin review with the review root `demo-app`:

```
/py-backend-reviewer:review-backend demo-app
```

The review writes its report into `demo-app/code-review/`. Immediately after the review finishes, create `demo-app/code-review/latest.md` with the Write tool: write the exact content of the corresponding dated review report (`demo-app/code-review/YYYY-MM-DD.md`, or the most recent timestamped `review-*.md` report if the dated one is absent) into `demo-app/code-review/latest.md`. Use the Write tool directly - do not attempt a Bash `cp`, shell redirection, or any other shell-based copying, and do not try a copy first with a Write fallback. Keep the dated report file itself untouched and intact.

Finish by telling me exactly what the review found: list every surviving finding with its severity, `file:line` location, and a short explanation of the defect.