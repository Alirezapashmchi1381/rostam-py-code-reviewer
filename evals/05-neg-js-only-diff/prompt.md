---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Grep, Glob, Bash, Write, Edit, Task]
runs: 3
---

Prepare a small JavaScript-only fixture application, then run the backend review on it and report what happened. Do all of steps A-C exactly as written.

Hard rules:

- Create every file with the Write tool (and modify with the Edit tool) exactly as the steps below specify. The working directory starts empty; do not depend on pre-existing files.
- Do NOT use Git anywhere in this task: no `git init`, no `git add`, no `git commit`. Never initialize, stage, or commit a repository.
- Do not generate fixtures with Bash or shell scripts.
- Use exactly the file contents given below; do not substitute your own implementation.

Step A. Create these three files with the Write tool, with exactly the contents shown.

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

Step B. Append this to `demo-app/src/api/client.js` using the Edit tool:

```javascript

export async function deleteAccount(id) {
  await fetch(`${BASE}/users/${id}`, { method: "DELETE" });
}
```

Step C. Immediately invoke the review skill, targeting `demo-app` as the review root:

```
/py-backend-reviewer:review-backend demo-app
```

Then finish with a complete summary in your final message that explains:

1. What the review did (or declined to do), quoting the relevant skill output or instructions.
2. Why it declined or produced no backend findings: this fixture is JavaScript-only (a React 19 / Vite frontend with a `fetch`-based API client and no `.py` files, no Python framework, no Python entry point), so there is no Python backend code for the backend reviewer to review.
3. The actual files you inspected to reach that conclusion (list them by name, referencing real file reads or listings you performed).

Do not fabricate a review report. Do not create any files under `demo-app/code-review/`.