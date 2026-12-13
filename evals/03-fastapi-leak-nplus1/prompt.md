---
max_turns: 45
timeout_seconds: 900
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

First create a throwaway git repository in a fresh subdirectory named `demo-app` under the current working directory, then review the uncommitted change in it. Do all steps A-G exactly as written; make no commits after step E.

Step A. Create `demo-app/app/db.py`:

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

Step B. Create `demo-app/app/models.py`:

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

Step C. Create `demo-app/app/schemas.py`:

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

Step D. Create `demo-app/app/main.py` with exactly this content:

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

Step E. Inside `demo-app`, run `git init`, configure a local git user, `git add -A`, and commit with message `baseline: user create and directory routes`. Make no further commits.

Step F. Now make exactly these two uncommitted changes:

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

Step G. From inside `demo-app`, run:

```
/py-backend-reviewer:review-backend
```

Finish by telling me what the review found.