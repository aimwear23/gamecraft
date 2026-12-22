---
name: visual-novel
description: Builds a visual novel or narrative game - choosing a script format (Ren'Py, or Ink/Yarn inside an engine), branching with flags, routes and endings tracking across playthroughs, backlog, skip-read and auto modes, save anywhere, text speed and accessibility options. Use when the user says "make a visual novel", "dating sim", "branching dialogue", "Ren'Py script", "Ink story", "Yarn dialogue", "track endings", "skip read text", "auto mode", "backlog" or "save anywhere in dialogue".
---

# Visual novel

A visual novel is a script with a presentation layer. Keep the story in a real script format that writers can edit and
diff, keep every story decision in named flags, and keep two kinds of state apart: per-save state (where you are, what
you chose) and global state (endings seen, lines read, settings). Most VN features (skip read, endings gallery, save
anywhere) fall out of that split.

## Check first

- Engine: Ren'Py (a complete VN engine; most features below are built in), or a general engine with a narrative
  scripting language (Ink via ink-unity/inkjs/godot-ink, or Yarn Spinner for Unity/Godot). Written for Ren'Py 8.x,
  Ink 1.x and Yarn Spinner 2.x; check `renpy --version`, the ink runtime package version or the Yarn Spinner package
  version, and read that version's changelog for syntax changes before copying snippets.
- Who writes the script and in what tool (Inky, a text editor, a spreadsheet). The format must suit the writer.
- Existing story content, character names and routes come from the user. Never invent plot or character names;
  sample snippets below are labelled samples.
- Load `save-systems` for save slots outside Ren'Py, and `game-juice` for transitions and text effects.

## Playbook

### 1. Pick the script format

| Situation | Use |
|---|---|
| Pure VN, PC/mobile/web, small team | Ren'Py: script, backlog, rollback, skip, auto, saves, accessibility all built in |
| VN scenes inside a bigger game in Unity/Godot/web | Ink (strong for branching prose, compact syntax) |
| Dialogue tied closely to game nodes and commands | Yarn Spinner (node-based, good editor tooling) |

### 2. Script structure and flags

Ren'Py (sample):

```renpy
define m = Character("Mara", color="#c8d8ff")    # sample character
default trust = 0                                 # per-save variables: always declare with default
default told_truth = False

label chapter1:
    scene bg harbor with fade
    show mara neutral
    m "You came back."
    menu:
        "Apologise.":
            $ trust += 1
            jump ch1_apology
        "Tell her the truth." if trust >= 1:
            $ told_truth = True
            jump ch1_truth
        "Say nothing.":
            jump ch1_silence
```

Ink (sample):

```ink
VAR trust = 0
VAR told_truth = false

=== chapter1 ===
Mara looks up. "You came back."
* [Apologise.]
    ~ trust += 1
    -> ch1_apology
* {trust >= 1} [Tell her the truth.]
    ~ told_truth = true
    -> ch1_truth
* [Say nothing.] -> ch1_silence
```

Rules for branching that stays manageable:
- Branch and merge (a "braid"): most choices change a flag and a few lines, then rejoin the main path. Full splits
  are reserved for routes.
- Name flags for what happened (`told_truth`, `visited_lighthouse`), not for where they are used.
- Prefer a few counters (`trust`, per-character affection) to many booleans for relationship tracking.
- Declare every variable once at the top (Ren'Py `default`, Ink `VAR`, Yarn `<<declare>>`) so saves always have
  them, including saves made before the variable was added.

### 3. Routes and endings

- Lock a route at a clear point (end of a common chapter) from the flags so far:

```renpy
label route_select:
    if trust >= 5 and told_truth:
        jump mara_route
    elif visited_lighthouse:
        jump keeper_route
    else:
        jump solo_route
```

- Track endings globally, not per save. Ren'Py has `persistent` for this:

```renpy
default persistent.endings_seen = set()

label ending_mara_good:
    $ persistent.endings_seen.add("mara_good")
    # ... ending scene ...
    return
```

  In Ink/Yarn, keep a separate global save file (`endings_seen`, `read_lines`, settings) that is written whenever it
  changes and never reset by "New game".
- An endings gallery shows seen endings and silhouettes for unseen ones; optional hints for unseen ones.
- Keep a route map (a simple table or graph of chapters, flags read, flags set, endings). Generate it from the script
  if the tool allows (Ink's compiled JSON lists knots; Ren'Py's `renpy.get_all_labels()` lists labels) and check that
  every ending is reachable.

### 4. Backlog

- Ren'Py: the history screen is built in (`config.history_length`, default screens include it). Rollback (mouse wheel
  up) lets players step back; keep it enabled unless the design forbids it.
- Custom: append each displayed line as `{speaker, text, voice?}` to a list capped at a few hundred entries; save it
  with the slot. Show it in a scrolling panel; replay voice lines from it if voiced.

### 5. Skip and auto modes

- **Skip read text**: track lines the player has already seen across all playthroughs. Ren'Py does this by default
  (Ctrl/Tab skip, "Skip unseen text" preference). Custom: give each line a stable id (Ink line tags like `#id:ch1_014`,
  Yarn line ids `#line:...`), keep `read_lines` in the global save, and stop skipping at the first unread line and at
  every choice.
- **Skip all**: an option for players who want it, off by default.
- **Auto mode**: advance after `delay = base + perChar * characters` (starting values: base 1.0 s, perChar 0.04 s);
  if a voice line is playing, wait until it ends plus a short pause. Ren'Py exposes this as the auto-forward
  preference.
- Any input stops skip and auto. Show a clear on-screen indicator while either is active.

### 6. Save anywhere

- Ren'Py: built in, at any line, with screenshots and named slots. Keep saves compatible across updates: never rename
  labels that may be on the stack in old saves without leaving a forwarding label; add new variables with `default`.
- Ink: `story.state.ToJson()` (C#) / `story.state.toJson()` (inkjs) saves the story position and variables. Also save
  the presentation state the story does not track: background, characters on screen and their expressions, music,
  backlog. Re-apply presentation on load before showing the line.
- Yarn: save the current node, variable storage and presentation state; resume at the start of the saved node or at a
  saved line id if your runner supports it.
- Quick save / quick load on keys (F5/F9 or similar), autosave at each chapter start and before each choice.

### 7. Text speed and accessibility

- Text speed slider including instant (Ren'Py: `preferences.text_cps`, 0 means instant). Click once to complete the
  line, click again to advance.
- Font size and a readable default (at least 24 px at 1080p), a dyslexia-friendly or plain font option, and a text box
  opacity slider for contrast over busy backgrounds.
- Ren'Py includes self-voicing (screen reader output) and an accessibility menu (Shift+A in recent versions); test
  them. In other engines, expose text to the platform screen reader where possible and support keyboard and gamepad
  for every menu.
- Content warnings where the story needs them, shown before the content and optional to skip.
- Never put information only in colour (character name colours also need the name).

### 8. Localisation readiness

Keep all player-facing text in the script, not in code. Ren'Py: `renpy translate` generates translation files. Ink and
Yarn: use line tags/ids so translated strings map back to lines. Leave room in the text box for 30% longer lines.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Old saves crash after an update | Variable or label added/renamed without defaults or forwarders | `default` every variable; keep forwarding labels |
| Skip stops working after editing lines | Read tracking keyed on text or position | Stable line ids |
| Endings gallery resets on New Game | Endings stored in per-save state | Global/persistent store |
| Loaded save shows the wrong background or sprite | Only story state saved | Save and re-apply presentation state |
| Auto mode cuts off voice lines | Timer ignores audio | Wait for the voice to finish plus a pause |
| Branches impossible to follow | Many booleans, no route map | Braid structure, counters, generated route map |
| An ending is unreachable | Flag combination never possible | Check route conditions against the flags each path sets |

## Done when

- [ ] The script lives in Ren'Py, Ink or Yarn files that the writer edits directly, and every variable is declared.
- [ ] Routes lock from named flags; every ending is reachable (checked against the route map).
- [ ] Endings seen and read lines persist globally across new games.
- [ ] Backlog, skip-read (stops at unread lines and choices), skip-all option and auto mode work.
- [ ] Save anywhere restores both story and presentation state; a save from the previous build still loads.
- [ ] Text speed (including instant), font size and text box opacity settings exist; keyboard/gamepad reach all menus.
