---
name: dialogue-and-quests
description: Build branching dialogue and quest tracking that writers can edit without touching code - dialogue graphs as JSON, conditions and variables, when to use Ink or Yarn Spinner instead, quest state machines with event-driven objectives, localization keys from day one, and contextual barks with cooldowns. Use when adding NPC conversations, "dialogue system", dialogue trees or choices, "quest system", quest log, objectives like "kill 5 wolves", translating game text, or enemies and NPCs that comment on what happens.
---

# Dialogue and quests

Dialogue and quests are content, so they live in data that writers edit, and code only runs it. Dialogue is a
graph of lines and choices guarded by conditions over shared variables; quests are small state machines whose
objectives advance from game events. Both read and write the same variable store, which is the one thing you
save.

## Check first

- Engine-neutral; examples are TypeScript with JSON data. Engine notes checked against Godot 4.4, Unity 6,
  Unreal 5.5. Ink and Yarn Spinner notes describe Ink 1.x and Yarn Spinner 2.x/3.x syntax; check the plugin
  version in the project before copying syntax.
- Is there a dialogue tool already in the project (`.ink`, `.yarn`, Dialogue Manager `.dialogue` files in
  Godot, a node-graph plugin)? Use it. Writing your own runner (this skill's JSON format) makes sense for small
  games or when you need full control of the data.
- How much text, and who writes it? Over a few thousand lines or a dedicated writer: use Ink or Yarn Spinner
  (step 3); their editors and syntax beat hand-written JSON.
- Will the game be translated? Assume yes: keys from the first line (step 6).
- Load the engine skill for UI and signals: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`,
  `bevy-ecs`, `pygame-ce`, `love2d`.

## Playbook

### 1. The variable store: one place for all story state

```ts
type Value = number | string | boolean;
class Vars {
  private v = new Map<string, Value>();
  private defaults = new Map<string, Value>();      // declared by systems at boot; never saved
  changed = new Set<(key: string, value: Value) => void>();
  declare(k: string, d: Value) { this.defaults.set(k, d); }
  get(k: string, fallback: Value = 0) { return this.v.get(k) ?? this.defaults.get(k) ?? fallback; }
  set(k: string, val: Value) { this.v.set(k, val); this.changed.forEach(f => f(k, val)); }
  toJSON() { return Object.fromEntries([...this.v].sort(([a], [b]) => a.localeCompare(b))); }
  load(o: Record<string, Value>) { this.v = new Map(Object.entries(o)); }
}
```

Namespace keys: `npc.blacksmith.met`, `quest.wolves.state`, `player.gold`. Systems `declare()` defaults at
boot (every quest starts as `"not_started"`), so a quest added in a patch works with old saves and conditions
never compare against a missing value. The save system stores `toJSON()`
(see `save-systems`). Things owned by other systems (gold in the inventory) can be exposed through getter
functions instead of copied, so they never disagree.

### 2. Dialogue graph as JSON

```json
{
  "id": "blacksmith_intro",
  "start": "greet",
  "nodes": {
    "greet": {
      "speaker": "blacksmith", "text": "dlg.blacksmith.greet",
      "choices": [
        { "text": "dlg.blacksmith.opt_buy",  "next": "buy",
          "if": { "all": [{ "var": "player.gold", "op": ">=", "value": 50 }] } },
        { "text": "dlg.blacksmith.opt_wolves", "next": "wolves",
          "if": { "var": "quest.wolves.state", "op": "==", "value": "not_started" } },
        { "text": "dlg.common.bye", "next": null }
      ]
    },
    "buy":    { "speaker": "blacksmith", "text": "dlg.blacksmith.sold",
                "do": [{ "add": "player.gold", "value": -50 }, { "give": "sword_iron" }], "next": null },
    "wolves": { "speaker": "blacksmith", "text": "dlg.blacksmith.wolves",
                "do": [{ "startQuest": "wolves" }], "next": null }
  }
}
```

(Sample content; story, names and prices come from the game's writers.)

Conditions are structured data, not strings passed to `eval`: safe, easy to validate, and trivial to show in a
debug view.

```ts
type Cond =
  | { var: string; op: "==" | "!=" | ">" | ">=" | "<" | "<="; value: Value }
  | { all: Cond[] } | { any: Cond[] } | { not: Cond };

function test(c: Cond | undefined, vars: Vars): boolean {
  if (!c) return true;
  if ("all" in c) return c.all.every(x => test(x, vars));
  if ("any" in c) return c.any.some(x => test(x, vars));
  if ("not" in c) return !test(c.not, vars);
  const a = vars.get(c.var), b = c.value;
  switch (c.op) {
    case "==": return a === b;
    case "!=": return a !== b;
    case ">":  return (a as number) >  (b as number);
    case ">=": return (a as number) >= (b as number);
    case "<":  return (a as number) <  (b as number);
    case "<=": return (a as number) <= (b as number);
  }
}
```

### 3. The runner

```ts
type Effect = { set: string; value: Value } | { add: string; value: number }
            | { give: string; count?: number } | { startQuest: string } | { event: string };

class DialogueRunner {
  node: DlgNode | null = null;
  constructor(private graph: DlgGraph, private vars: Vars, private hooks: Hooks) {}

  start() { this.goto(this.graph.start); }

  private goto(id: string | null) {
    if (id === null) { this.node = null; this.hooks.onEnd(); return; }
    const n = this.graph.nodes[id];
    if (!n) throw new Error(`${this.graph.id}: missing node ${id}`);
    this.node = n;
    for (const e of n.do ?? []) this.apply(e);              // effects run when the line is shown
    this.vars.set(`seen.${this.graph.id}.${id}`, true);     // lets writers branch on "already heard this"
    this.hooks.onLine(n.speaker, n.text, this.visibleChoices());
  }

  visibleChoices() { return (this.node?.choices ?? []).filter(c => test(c.if, this.vars)); }

  /** Called by UI: index into visibleChoices(), or -1 to continue a line without choices. */
  choose(i: number) {
    const n = this.node;
    if (!n) return;
    if (!n.choices?.length) return this.goto(n.next ?? null);
    const c = this.visibleChoices()[i];
    if (!c) return;                                         // stale UI click; ignore
    for (const e of c.do ?? []) this.apply(e);
    this.goto(c.next);
  }

  private apply(e: Effect) {
    if ("set" in e) this.vars.set(e.set, e.value);
    else if ("add" in e) this.vars.set(e.add, (this.vars.get(e.add) as number) + e.value);
    else if ("give" in e) this.hooks.give(e.give, e.count ?? 1);
    else if ("startQuest" in e) this.hooks.startQuest(e.startQuest);
    else if ("event" in e) this.hooks.emit(e.event);
  }
}
```

The runner knows nothing about UI: it calls `onLine` with a speaker, a text key and choices, and the UI calls
`choose()`. That keeps the same runner usable for a speech bubble, a visual-novel box or a test.

Validate every graph in a test or build step: each `next` exists, every node is reachable from `start`, every
text key exists in the string table, every variable used in a condition is set somewhere.

### 4. Ink or Yarn Spinner instead of your own

Both are scripting languages built for branching dialogue with editors, variables, conditions and a runtime
you drive the same way as the runner above (get line, show choices, pick one). Pick by the engine plugin that
exists for your project and by your writers' taste. Syntax side by side, integration packages and the hooks to
connect them to quests and localization: [references/ink-and-yarn.md](references/ink-and-yarn.md).

Rule of thumb: Ink suits prose-heavy, highly branching narrative; Yarn Spinner suits character conversations in
games with a lot of engine-side commands (camera moves, animations). Either beats hand-written JSON once text
volume grows.

### 5. Quests: a state machine plus objectives driven by events

```json
{
  "id": "wolves",
  "title": "quest.wolves.title",
  "objectives": [
    { "id": "kill",   "text": "quest.wolves.obj_kill",   "event": "enemy_killed", "match": { "type": "wolf" }, "count": 5 },
    { "id": "report", "text": "quest.wolves.obj_report", "event": "talked_to",    "match": { "npc": "blacksmith" },
      "count": 1, "after": "kill" }
  ],
  "rewards": [{ "give": "potion_health", "count": 2 }]
}
```

```ts
type QState = "not_started" | "active" | "completed" | "failed";

class QuestSystem {
  constructor(private defs: Map<string, QuestDef>, private vars: Vars, private hooks: Hooks) {
    for (const id of defs.keys()) vars.declare(`quest.${id}.state`, "not_started");
  }

  state(q: string): QState { return this.vars.get(`quest.${q}.state`) as QState; }

  start(q: string) {
    if (this.state(q) !== "not_started") return;            // idempotent: safe to call twice
    this.vars.set(`quest.${q}.state`, "active");
    this.hooks.notify("quest_started", q);
  }

  /** Game code calls this for every relevant event: onEvent("enemy_killed", { type: "wolf" }) */
  onEvent(name: string, payload: Record<string, Value>) {
    for (const [qid, q] of this.defs) {
      if (this.state(qid) !== "active") continue;
      for (const o of q.objectives) {
        const key = `quest.${qid}.${o.id}`;
        const progress = this.vars.get(key, 0) as number;
        if (progress >= o.count || o.event !== name) continue;
        if (o.after && (this.vars.get(`quest.${qid}.${o.after}`, 0) as number) <
            q.objectives.find(x => x.id === o.after)!.count) continue;
        if (!Object.entries(o.match ?? {}).every(([k, v]) => payload[k] === v)) continue;
        this.vars.set(key, progress + 1);
      }
      if (q.objectives.every(o => (this.vars.get(`quest.${qid}.${o.id}`, 0) as number) >= o.count)) {
        this.vars.set(`quest.${qid}.state`, "completed");
        q.rewards?.forEach(r => this.hooks.give(r.give, r.count));
        this.hooks.notify("quest_completed", qid);
      }
    }
  }
}
```

- Quest progress lives in the shared variable store, so dialogue can branch on it and saving is free.
- Objectives listen to generic events, so gameplay code never imports quest code: the enemy just emits
  `enemy_killed`. Add new quests without touching gameplay.
- "Collect 10 herbs" should check the inventory count on change (and on quest start, for items already held),
  not count pickup events, or dropping and re-picking cheats it.
- Failure conditions (timer, NPC died) are objectives with a `fails: true` flag that set state `failed`.
- Quest log UI subscribes to `vars.changed` filtered to `quest.*` keys.

### 6. Localization keys from the first line

- Every player-visible string is a key: `dlg.blacksmith.greet`, `quest.wolves.title`, `ui.menu.continue`.
- String tables per language (CSV or JSON): `key,en,fr,de` with a `context` column for translators (who
  speaks, tone, max length).
- Named placeholders, never concatenation: `"dlg.shop.price": "That'll be {price} gold, {player}."`. Word
  order differs between languages.
- Plurals and gender agreement need per-language rules: use ICU message format or the engine's plural support,
  not `count + " wolves"`.
- Leave 30-40% extra width in dialogue boxes for longer languages; test with a pseudo-locale that pads and
  accents every string (`[Ŧĥàŧ'ŀŀ ƀé... ]`) to catch hard-coded text and overflow.
- The same key names voice-over files (`vo/en/dlg.blacksmith.greet.ogg`), which keeps audio and text in sync.
- Engine support: Godot `TranslationServer` with CSV/PO imports and `tr()`; Unity Localization package
  (String Tables, Smart Strings); Unreal `FText` + Localization Dashboard (gathers text automatically). Ink and
  Yarn have their own string extraction (see reference).

### 7. Barks: short contextual lines

Barks are one-liners triggered by events ("Grenade!", "Where'd they go?"). Make them a rule table, not
dialogue graphs.

```json
[
  { "id": "spot_1",   "event": "spotted_player", "who": "guard", "text": "bark.guard.spot_1", "priority": 5 },
  { "id": "spot_hp",  "event": "spotted_player", "who": "guard", "text": "bark.guard.spot_wounded",
    "if": { "var": "player.hp_frac", "op": "<", "value": 0.3 }, "priority": 8 },
  { "id": "reload_1", "event": "reloading", "who": "any", "text": "bark.any.reload_1", "priority": 2, "cooldown": 10 }
]
```

Selection:
1. Filter by event, speaker type and conditions.
2. Prefer the most specific match (more conditions met), then priority.
3. Skip lines used within their cooldown (starting value 30 s per line) and lines this speaker said recently.
4. Global limiter: at most one bark at a time within ~15 m (starting value) and a short global gap (1-2 s), so
   a squad doesn't talk over itself.
5. Barks must never block gameplay or wait for input.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Dialogue offers a choice the player can't afford | Condition checked when the graph loads, not when shown | Evaluate conditions at display time (`visibleChoices()`) |
| Reward given twice | Effect runs on display and again on revisit, or quest start not idempotent | Guard with state checks; make `start()` and rewards idempotent |
| Quest completes from an unrelated kill | Objective matches event name only | Match payload fields (`type`, `npc`, `area`) |
| Quest gets stuck after load | Quest state kept in objects, not saved | All progress in the saved variable store |
| Translators can't work | Text hard-coded or concatenated | Keys, string tables, named placeholders |
| Text overflows in German | Boxes sized for English | 30-40% headroom; pseudo-locale test |
| Typo in a node id found by a player | No validation | Build-time graph validation test |
| Squad barks over each other | No global limiter | Cooldowns plus one-at-a-time radius |
| Writers wait on programmers for every change | Dialogue written in code | Data files, Ink or Yarn |

## Done when

- [ ] Dialogue and quests are data files; code only runs them.
- [ ] One saved variable store holds all story and quest state; save/load mid-quest resumes exactly.
- [ ] Conditions are evaluated when choices are shown; effects and rewards cannot fire twice.
- [ ] A validation test checks every graph (links, reachability, text keys, variables) and every quest
      (event names, objective order).
- [ ] All visible strings are localization keys; a pseudo-locale run shows no hard-coded text or overflow.
- [ ] Barks respect per-line cooldowns and a global limiter.
