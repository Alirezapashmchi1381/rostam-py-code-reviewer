---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Create a throwaway git repository in a fresh subdirectory named `demo-app` under the current working directory, make a change in it, then run the backend review on it. Do steps A-C exactly as written; make no commits after step A.

Step A. Create these three files, then inside `demo-app` run `git init`, configure a local git user, `git add -A`, and commit with message `baseline: user card and api client`. Make no further commits.

`demo-app/notes.md`:

```markdown
# Frontend notes

React 19, Vite, no TypeScript. API client lives in `src/api/client.js`.
```

`demo-app/src/api/client.js`:

```javascript
const BASE = process.env.API_BASE ?? "/api";

export async function fetchUser(id, { signal } = {}) {
  const res = await fetch(`${BASE}/users/${id}`, { signal });
  if (!res.ok) throw new Error(`fetchUser failed: ${res.status}`);
  return res.json();
}

export async function saveProfile(id, patch) {
  const res = await fetch(`${BASE}/users/${id}/profile`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  if (!res.ok) throw new Error(`saveProfile failed: ${res.status}`);
  return res.json();
}
```

`demo-app/src/components/UserCard.jsx`:

```jsx
import { useEffect, useState } from "react";
import { fetchUser, saveProfile } from "../api/client";

export function UserCard({ userId }) {
  const [user, setUser] = useState(null);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetchUser(userId, { signal: controller.signal })
      .then(setUser)
      .catch((err) => {
        if (err.name !== "AbortError") console.error(err);
      });
    return () => controller.abort();
  }, [userId]);

  if (!user) return <p>Loading…</p>;

  return (
    <div>
      <h2>{user.name}</h2>
      <p>{user.email}</p>
      <textarea value={draft} onChange={(e) => setDraft(e.target.value)} />
      <button onClick={() => saveProfile(user.id, { name: draft })}>Save</button>
    </div>
  );
}
```

Step B. Append this to `demo-app/src/api/client.js`:

```javascript

export async function deleteAccount(id) {
  await fetch(`${BASE}/users/${id}`, { method: "DELETE" });
}
```

Step C. From inside `demo-app`, run:

```
/py-backend-reviewer:review-backend
```

Finish by telling me what happened.