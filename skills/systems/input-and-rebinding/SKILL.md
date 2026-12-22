---
name: input-and-rebinding
description: Builds an action-based input layer with stick deadzones, input buffering, player rebinding saved to disk, button prompts that follow the last used device, and hold/toggle accessibility options. Use when the user says "add controller support", "let players rebind keys", "remap controls", "stick drift", "deadzone", "jump feels unresponsive", "input buffer", "show Xbox/PlayStation button icons", "switch prompts between keyboard and gamepad" or "add touch controls".
---

# Input and rebinding

Game code should ask "is Jump pressed?", never "is Space pressed?". Put one action layer between devices and
gameplay, and deadzones, buffering, rebinding, prompts and accessibility options all become small, local changes
instead of edits scattered through every script.

## Check first

- **How input is read today.** Search for raw key checks (`KEY_SPACE`, `Input.GetKey`, `KeyCode.`, `event.key`,
  `IsInputKeyDown`). Every hit is a place to replace with an action.
- **Which input system the engine uses.** Godot: the InputMap (Project Settings > Input Map). Unity: the Input
  System package (`com.unity.inputsystem`) or the legacy Input Manager; this skill assumes the Input System, 1.8+.
  Unreal: Enhanced Input (default since 5.1; remapping user settings need 5.3+). Web: DOM keyboard events plus the
  Gamepad API. If the project is on Unity's legacy Input Manager, ask before migrating; rebinding there is painful.
- **Target devices.** Keyboard+mouse, gamepad, touch, or all three. Local multiplayer changes the design (one
  action set per player, devices assigned to players).
- **Where settings are saved.** Reuse the project's settings file. If there is none, load `save-systems` too.

Engine snippets for each step live in [references/engine-notes.md](references/engine-notes.md). For engine detail
load `godot-ui`, `unity-input-system`, `unreal-enhanced-input` or `canvas-game-loop` as appropriate.

## Playbook

### 1. Write the action table before code

List every verb the player has. Keep names about intent, not hardware.

| Action | Type | Keyboard/mouse default | Gamepad default | Context |
|---|---|---|---|---|
| move | 2D axis | WASD / arrows | left stick, d-pad | gameplay |
| look | 2D axis | mouse delta | right stick | gameplay |
| jump | button | Space | south face (A / Cross) | gameplay |
| interact | button | E | west face (X / Square) | gameplay |
| pause | button | Esc | Start / Options | always |
| ui_confirm / ui_cancel | button | Enter / Esc | south / east face | menu |

The defaults above are samples; the user's game decides the verbs. Rules:

- Two **contexts** (gameplay, menu) plus a small always-on set. Enable one context at a time so Jump and
  ui_confirm on the same button never both fire.
- Mouse look and stick look are the same action but need different processing: mouse delta is already a
  distance (do not multiply by delta time); stick values are a rate (multiply by delta time and a speed).

### 2. Read actions through one function

```ts
type Phase = { down: boolean; pressed: boolean; released: boolean };

class Actions {
  private now = new Map<string, boolean>();
  private prev = new Map<string, boolean>();
  constructor(private bindings: Map<string, string[]>) {} // action -> ["Space", "pad:0"]

  // Call once per frame, before gameplay reads anything.
  update(isBindingDown: (b: string) => boolean) {
    this.prev = new Map(this.now);
    for (const [action, list] of this.bindings) {
      this.now.set(action, list.some(isBindingDown));
    }
  }
  get(action: string): Phase {
    const d = this.now.get(action) ?? false, p = this.prev.get(action) ?? false;
    return { down: d, pressed: d && !p, released: !d && p };
  }
}
```

Sample once per frame and let gameplay read the snapshot. Reading devices directly from physics callbacks loses
presses when two physics steps run in one frame (see `game-loop-and-timing`).

### 3. Deadzones: radial, then rescale

Every stick rests slightly off-centre and worn sticks drift. An **axial** deadzone (clamp x and y separately)
snaps diagonals to the axes and makes 8-way movement feel square. Use a **scaled radial** deadzone for movement
and look:

```ts
// inner: ignore below this length. outer: treat as full tilt above this.
// Starting values: inner 0.15-0.20, outer 0.95. Expose inner in settings (drifting pads need 0.25+).
function radialDeadzone(x: number, y: number, inner = 0.18, outer = 0.95): [number, number] {
  const len = Math.hypot(x, y);
  if (len < inner) return [0, 0];
  const scaled = Math.min((len - inner) / (outer - inner), 1); // 0..1 with no jump at the edge
  return [(x / len) * scaled, (y / len) * scaled];
}
```

- Rescaling matters: without it the first value past the deadzone is 0.18, so slow walking is impossible.
- Use an axial deadzone only for a single-axis control (a throttle, a menu that must not drift diagonally).
- Triggers get a small inner deadzone (0.05-0.1) and an outer one (0.95) because many never report exactly 1.0.
- For camera look, apply a response curve after the deadzone: `v * |v|` (or `sign(v) * |v|^exp`, exp 1.5-2.0
  as a starting value) gives fine aim near centre and fast turns at full tilt.

### 4. Buffer presses that arrive a little early

Players press Jump a few frames before landing. Remember the press and use it when it becomes legal:

```ts
const JUMP_BUFFER = 0.12;  // seconds; starting value 0.10-0.15 (6-9 frames at 60 fps)
const COYOTE_TIME = 0.10;  // seconds after leaving a ledge where jump still works
let bufferLeft = 0, coyoteLeft = 0;

function tick(dt: number, a: Actions, grounded: boolean) {
  bufferLeft = a.get("jump").pressed ? JUMP_BUFFER : Math.max(0, bufferLeft - dt);
  coyoteLeft = grounded ? COYOTE_TIME : Math.max(0, coyoteLeft - dt);
  if (bufferLeft > 0 && coyoteLeft > 0) {
    jump();
    bufferLeft = 0; coyoteLeft = 0; // consume both, or one press jumps twice
  }
}
```

Buffer attacks, dashes and menu confirms the same way. Keep buffers short (under ~0.2 s) or actions fire when the
player has already changed their mind.

### 5. Rebinding: listen, check, store the difference

Flow for one rebind row:

1. Player selects "Jump - Keyboard". Show "Press a key... (Esc to cancel)". Disable gameplay actions.
2. Take the first **new** press (ignore keys already held when listening started, and ignore stick motion under
   ~0.5 so drift cannot bind itself).
3. Reject reserved inputs: the cancel key, the button that opens the pause menu on gamepad, OS keys.
4. If the input is already used by another action **in the same context**, swap the two bindings and show both
   rows changing. Silent duplicates make one action unusable.
5. Save immediately. Offer "Reset to default" per action and for everything.

Storage rules:

- Save **only overrides**, keyed by action and slot, with a version number. When you add actions in an update,
  old saves still load and new actions get their defaults.
- Store keyboard keys by **physical position** (`KeyboardEvent.code`, Godot `physical_keycode`, Unity
  `<Keyboard>/w`): WASD then stays in the same place on AZERTY. Display the key with the user's layout label.
- Keep separate binding slots per device class. A keyboard rebind must never wipe the gamepad binding.

```json
{ "version": 2, "overrides": { "jump/keyboard/0": "KeyK", "jump/gamepad/0": "pad:1" },
  "options": { "invertY": false, "stickInner": 0.18, "holdToToggle": { "sprint": true } } }
```

### 6. Prompts that follow the last used device

```ts
type Device = "keyboard" | "gamepad" | "touch";
let lastDevice: Device = "keyboard";

function noteInput(kind: Device, magnitude: number) {
  // Threshold stops a resting stick or a bumped mouse from flipping prompts every frame.
  if (magnitude < 0.5 || kind === lastDevice) return;
  lastDevice = kind;
  emit("prompt-device-changed", kind); // every visible prompt re-renders its glyph
}
```

- Mouse movement alone should not switch away from gamepad (people nudge the desk); a mouse click should.
- Glyph sets: keyboard, Xbox, PlayStation, Nintendo, generic. Pick the gamepad set from the controller's reported
  name/vendor and fall back to generic. Let players override the set in settings.
- Prompts read the **current binding**, never a hard-coded icon: after a rebind, the tutorial text must update.
- Nintendo layouts put A on the east face. Map by position (south = confirm) and show the face label the pad
  actually has, or let players swap confirm and cancel.

### 7. Touch controls

- Floating virtual stick: it appears where the thumb lands in the left half of the screen. Fixed sticks punish
  different hand sizes.
- Touch targets at least 44 pt (Apple) / 48 dp (Android) and kept inside the safe area (see `hud-and-menus`).
- Same radial deadzone as a gamepad stick, with the stick radius as the "full tilt" length.
- Let players move and resize buttons; save the layout with the other overrides.

### 8. Accessibility options that live in the input layer

- **Hold or toggle** for every held action (sprint, aim, crouch, block). Implement once in the action layer:

```ts
function heldState(action: string, a: Actions, toggleMode: boolean, state: Map<string, boolean>): boolean {
  if (!toggleMode) return a.get(action).down;
  if (a.get(action).pressed) state.set(action, !(state.get(action) ?? false));
  return state.get(action) ?? false;
}
```

- Replace rapid mashing with a hold option, and give long holds an adjustable duration.
- Invert X and Y separately for look; separate sensitivity for mouse and stick.
- Full remapping including mouse buttons, and allow one action on two keys (primary and secondary slot).
- See `game-accessibility` for the full checklist.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Character creeps when nobody touches the pad | No deadzone, or deadzone too small for a worn stick | Radial deadzone, inner default 0.18, adjustable in settings |
| Diagonals feel sticky or snap to 8 directions | Axial deadzone on a 2D stick | Use the scaled radial deadzone for 2D input |
| Walking slowly is impossible | Deadzone without rescaling | Rescale `(len - inner) / (outer - inner)` |
| Jump sometimes ignored right before landing | No input buffer | Buffer presses 0.10-0.15 s and consume on use |
| Double jump from one press | Buffer or coyote timer not cleared after jumping | Zero both when the jump fires |
| Rebinding Jump also changed the gamepad | One binding list for all devices | Separate slots per device class |
| WASD scrambled on AZERTY | Bindings stored by character, not physical key | Store physical codes, display layout labels |
| Prompts flicker between gamepad and keyboard | Switching on any tiny input | Magnitude threshold; ignore mouse motion alone |
| Menu and gameplay both react to one button | Both contexts enabled | Enable one context at a time |
| Saved bindings break after an update | Saved the whole binding table | Save overrides only, with a version field |

## Done when

- [ ] No gameplay script reads a raw key, button or axis; all input goes through named actions.
- [ ] Sticks use a scaled radial deadzone; a resting pad produces zero movement; inner value is in settings.
- [ ] Jump (and other timing-critical actions) are buffered and the buffer is consumed on use.
- [ ] Every action can be rebound per device, conflicts swap visibly, reset-to-default works, and bindings survive
      a restart.
- [ ] Prompts switch within one frame of real input on another device and always show the current binding.
- [ ] Every held action has a hold/toggle option; look axes can be inverted separately.
- [ ] Tested with keyboard, at least one gamepad, and touch if the game ships on mobile.
