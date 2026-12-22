# Writing a gamecraft skill

This is the house standard every skill in this collection follows. The validator (`scripts/validate.py`) enforces the
mechanical parts; reviewers check the rest.

## Where a skill lives

```
skills/<group>/<skill-name>/
  SKILL.md            required
  references/*.md     optional: long tables, API notes, extra recipes the agent reads only when needed
  scripts/*           optional: small helpers that run with nothing but Python 3.9+ standard library or Node 20+ built-ins
```

Groups: `godot`, `unity`, `unreal`, `roblox`, `gamemaker`, `web`, `frameworks`, `systems`, `art-audio`, `genres`,
`production`. The router lives at `skills/gamecraft/`.

## SKILL.md

```markdown
---
name: <skill-name>
description: <One line. What it does, then "Use when ..." with the words a developer would actually type.>
---

# <Readable title>

<Two or three sentences: what problem this skill solves and the one idea that makes it work.>

## Check first
<What to look at in the project before writing code: engine/library version, existing folders and conventions,
config files. Say what to do when the version differs from what this skill was written for.>

## Playbook
<Numbered steps or short rule groups. Real, correct code for the engine/language, small and copy-ready.
Prefer one good pattern over a menu of options; mention the alternative only when the choice really depends
on the project.>

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|

## Done when
- [ ] <checks the agent runs or confirms before saying the work is finished>
```

Rules:

- `name` is lowercase letters, digits and hyphens, at most 64 characters, and equals the folder name.
- `description` is one line, 40 to 1024 characters, and contains "Use when".
- SKILL.md is 80 to 450 lines. Move long material into `references/` and link it with a relative path.
- Code must be correct for the version the skill names. Name that version once under "Check first"
  (for example "Written for Godot 4.4+"), and tell the agent how to adapt when the project is older or newer.
- Every relative link must point to a file that exists.
- Scripts print `--help`, exit non-zero on failure, never touch the network, and are listed in SKILL.md with a
  usage line.
- Write everything in your own words. No credits, acknowledgements, "inspired by" lines, personal names or links to
  other skill collections.
- Facts about the user's game (names, numbers, art, story) come from the user. Never invent them; label samples.
