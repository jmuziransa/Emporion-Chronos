"""agent_skills — Jane Street's SKILL.md prompt-skill convention.

Facts (integration matrix): the repo is literally one skill
(``socratic-tutor/SKILL.md``) demonstrating the format: a directory whose
SKILL.md carries the instructions an agent should follow.  No PRs accepted.
License permissive (LICENSE.md in repo).

Integration plan: adopt the **SKILL.md convention** for our AI-engine
personas — a skills directory (``app/data/skills/<name>/SKILL.md``) the AI
engine loads as agent system prompts / tool descriptions.  Nothing to
install; the importer below is the contract the ai engine implements.
"""
from __future__ import annotations

SPEC: dict = {
    "id": "agent-skills",
    "repo": "janestreet/agent_skills",
    "license": "permissive (LICENSE.md in repo)",
    "language": "Markdown (SKILL.md manifests)",
    "integration": {
        "type": "concepts — format adoption",
        "effort": "easy",
        "priority": "P2",
    },
    "install": "nothing",
    "plan": [
        "skills live in app/data/skills/<skill-name>/SKILL.md",
        "front-matter: name, description, version, tags",
        "the ai engine imports them as analyst personas / tool descriptions",
        "same convention used by gs-quant skills/ and metatrader-mcp-server",
    ],
    "gotchas": [
        "Jane Street accepts no PRs",
        "skills are prompt text — validate/trust-boundary them before use",
    ],
    "import_format": {
        "path": "app/data/skills/<name>/SKILL.md",
        "front_matter": ["name", "description", "version", "tags"],
        "body": "markdown instructions consumed as the agent's system prompt",
    },
}
