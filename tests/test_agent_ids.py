"""Static guard: agent dispatch ids in commands/review-backend.md must match
the agents this plugin actually ships (agents/*.md frontmatter `name:` fields,
namespaced by the `name` in .claude-plugin/plugin.json).

Catches invented dispatch names (e.g. an `audit-g1-ff` that gets rejected and
silently skips the audit) and bare (unqualified) agent names in the dispatch
doc.
"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN_JSON = ROOT / ".claude-plugin" / "plugin.json"
AGENTS_DIR = ROOT / "agents"
DISPATCH_DOC = ROOT / "commands" / "review-backend.md"

FRONTMATTER_LINES = 6


def _plugin_name():
    data = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
    return data["name"]


def _agent_names():
    names = []
    for md in sorted(AGENTS_DIR.glob("*.md")):
        head = md.read_text(encoding="utf-8").splitlines()[:FRONTMATTER_LINES]
        for line in head:
            m = re.match(r"name:\s*([a-z0-9-]+)\s*$", line)
            if m:
                names.append(m.group(1))
                break
        else:
            raise AssertionError(
                f"{md.name}: no `name:` field found in first "
                f"{FRONTMATTER_LINES} lines of frontmatter"
            )
    assert names, f"no agents found under {AGENTS_DIR}"
    return names


def test_qualified_ids_valid_and_complete():
    plugin_name = _plugin_name()
    agent_names = _agent_names()
    valid_ids = {f"{plugin_name}:{name}" for name in agent_names}

    text = DISPATCH_DOC.read_text(encoding="utf-8")

    # (a) every qualified id mentioned must be one this plugin ships
    qualified_re = re.compile(re.escape(plugin_name) + r":[a-z0-9-]+")
    found_ids = set(qualified_re.findall(text))
    invented = sorted(found_ids - valid_ids)
    assert not invented, (
        f"{DISPATCH_DOC.name} references agent ids that do not exist in "
        f"agents/: {invented}. Valid ids: {sorted(valid_ids)}"
    )

    # (b) every shipped agent must be dispatched via its qualified id
    missing = sorted(qid for qid in valid_ids if qid not in text)
    assert not missing, (
        f"{DISPATCH_DOC.name} does not dispatch these shipped agents by "
        f"qualified id: {missing}"
    )


def test_no_bare_agent_names_in_dispatch_doc():
    plugin_name = _plugin_name()
    agent_names = _agent_names()
    # longest-first so no partial overlaps matter; built from data on disk
    names_alt = "|".join(
        re.escape(n) for n in sorted(agent_names, key=len, reverse=True)
    )
    bare_re = re.compile(
        rf"(?<!{re.escape(plugin_name)}:)(?<!agents/)\b({names_alt})\b"
    )

    lines = DISPATCH_DOC.read_text(encoding="utf-8").splitlines()
    bare_lines = [
        i for i, line in enumerate(lines, start=1) if bare_re.search(line)
    ]
    assert not bare_lines, (
        f"{DISPATCH_DOC.name} contains bare (unqualified) agent names on "
        f"lines {bare_lines}; qualify each with the plugin name prefix"
    )