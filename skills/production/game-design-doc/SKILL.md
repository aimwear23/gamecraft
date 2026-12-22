---
name: game-design-doc
description: Writes and maintains a one-page game design document kept next to the code - pitch, design pillars, core loop, mechanics table, scope tiers, key numbers and a change log - and keeps it current as the game changes, using the bundled templates/GDD.md. Use when the user says "write a GDD", "game design document", "design doc for my game", "define the core loop", "what are my pillars", "scope my game", "my game keeps growing" or "update the design doc".
---

# Game design document

A useful design document is short enough to read in five minutes and lives in the repository, so it changes in the
same commit as the game. Its job is not to describe everything; it is to record the decisions that settle arguments
(pillars, core loop, scope tiers) and the numbers the design depends on. Long documents in a separate tool drift out of
date within weeks; one page next to the code does not.

## Check first

- Is there already a design document (`GDD.md`, `DESIGN.md`, `docs/`, a wiki link in the README)? Update it rather than
  starting a second one. If it is long, propose moving detail into linked files and keeping one page on top.
- What the user has already decided: title, genre, platforms, audience, mechanics. Every fact in the document comes
  from the user or from the code; never invent the game's name, story, characters or numbers. Where something is not
  decided, write it as an open question.
- Where tuning values live (data files, resources, constants). The document links to them instead of copying values
  that will drift.
- The template is `templates/GDD.md` in this skill folder (plain Markdown, no tooling needed).

## Playbook

### 1. Start from the template

Copy [templates/GDD.md](templates/GDD.md) to the project as `GDD.md` in the repository root or `docs/GDD.md`, and link
it from the README. Fill it with the user in this order, because each step depends on the one before:

1. Pitch
2. Pillars
3. Core loop
4. Scope tiers
5. Mechanics and content tables
6. Key numbers, look and sound, open questions

Interview rather than write: ask one section's questions, draft it from the answers, show it, adjust.

### 2. Pitch

One or two sentences: who the player is, what they do, and the hook. Test: could a stranger repeat it back? If the
pitch needs "and also", the game may be two games.

### 3. Pillars

Three to five statements that decide arguments. A good pillar rules things out.

| Weak pillar | Strong pillar |
|---|---|
| "Fun combat" | "Every fight is over in under 30 seconds" |
| "Great story" | "The story is told only through places, never cutscenes" |
| "Lots of content" | "Every run feels different within the first minute" |

When a feature is proposed later, check it against the pillars. If it serves none, it goes to "Won't" or the
pillars need changing (a conscious decision, recorded in the change log).

### 4. Core loop

Write the loop as verbs with arrows, at three time scales:

```
Moment-to-moment (seconds):  aim -> shoot -> dodge -> collect
Session (minutes):           enter room -> clear -> choose upgrade -> next room
Long-term (runs/days):       run -> unlock -> new options -> next run
```

Check each loop has a reward that feeds the next step. A loop that ends in nothing is where players stop.

### 5. Scope tiers

Split every planned feature into four tiers:

- **Must**: the smallest complete game (start, play, end). Build this first, end to end.
- **Should**: the target release.
- **Could**: only if ahead of schedule.
- **Won't (this version)**: parked ideas. Moving an idea here instead of deleting it ends most scope arguments.

Rules of thumb:
- If the Must tier would take more than about 40% of the available time, cut it further.
- New ideas enter at Could or Won't, never at Must, unless something of equal size leaves Must.
- Date the tiers; at each milestone, move unfinished Should items to Could or Won't instead of slipping the date.

### 6. Mechanics, content and key numbers

- Mechanics table: one row per mechanic with its pillar and status (`idea`, `prototype`, `in game`, `cut`). Cut
  mechanics stay in the table with status `cut`, so the history is visible.
- Content table: planned versus actual counts. A widening gap is an early schedule warning.
- Key numbers: only values the design depends on (jump height, run length, starting gold), each with the file that
  holds the real value. If the document and the data disagree, the data wins and the document is fixed.

### 7. Keep it current

The document is only useful while it matches the game:

- Update it in the same commit or pull request as any change to pillars, loop, mechanics status, scope tier or key
  numbers. Add a line to the change log with the reason (playtest finding, cut for time, new idea).
- At each milestone or after each playtest session, re-read the document with the user for 5 minutes. Update statuses,
  move scope items, close or add open questions.
- When working on a feature, read the relevant section first; if the code is about to contradict the document, stop
  and ask the user which one should change.
- Keep the page short. When a section grows past a screen, move the detail to `docs/<topic>.md` and link it.

### 8. Optional extra pages

Link, do not inline: `docs/levels.md` (level list with the idea each teaches), `docs/economy.md` (formulas and
simulator output), `docs/narrative.md` (outline, characters as the user defines them), `docs/tech.md` (architecture,
build steps). Genre skills (for example `roguelike`, `tower-defense`, `idle-incremental`) produce tables that belong in
these pages.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Nobody reads the document | Too long, or kept outside the repository | One page in the repo, linked from the README |
| Document says one thing, game does another | Not updated with code changes | Update in the same commit; review at milestones |
| Every argument restarts from zero | Pillars too vague to rule anything out | Rewrite pillars so each excludes something |
| Scope keeps growing | New ideas added straight to the plan | New ideas enter at Could/Won't; one in, one out for Must |
| Numbers in the document are wrong | Values copied from code | Link the data file instead of copying |
| Invented details appear | Agent filled gaps with guesses | Record unknowns as open questions for the user |

## Done when

- [ ] `GDD.md` exists in the repository (root or `docs/`), linked from the README, based on `templates/GDD.md`.
- [ ] Pitch, 3-5 pillars that each rule something out, the core loop at three time scales, and scope tiers are filled
      in from the user's answers.
- [ ] Mechanics and content tables reflect the current game; key numbers link to the files that hold them.
- [ ] Unknowns are listed as open questions with an owner, not filled with guesses.
- [ ] The change log has an entry for this update, and the user has read and approved the page.
