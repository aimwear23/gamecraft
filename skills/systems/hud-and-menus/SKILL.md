---
name: hud-and-menus
description: Designs and builds a readable HUD and a complete menu system - information hierarchy, a menu flow map, a menu stack with gamepad/keyboard focus navigation, pause rules, the settings players expect, safe areas, UI scaling and damage numbers. Use when the user says "make a HUD", "health bar", "main menu", "pause menu", "settings menu", "options screen", "menu doesn't work with controller", "UI focus", "UI is cut off on TV / phone notch", "UI too small on 4K", "UI scaling" or "damage numbers".
---

# HUD and menus

Players look at the HUD for a fraction of a second and navigate menus with whatever is in their hands. The HUD
works when it shows few things, ranked by urgency, in fixed places. Menus work when they form a stack where every
screen has a first focus, Back always goes up one level, and the same code serves mouse, keyboard, gamepad and
touch.

## Check first

- **UI technology in use.** Godot `Control` nodes + `Theme`; Unity UI Toolkit (UXML/USS) or uGUI (Canvas); Unreal
  UMG (optionally CommonUI); web DOM overlay or canvas-drawn UI. Keep the existing one. Load `godot-ui`,
  `unity-ui-toolkit`, `unreal-ui-umg` or `canvas-game-loop` for engine detail.
- **Target screens and inputs.** TV at 3 m, monitor at 60 cm, phone in hand; mouse, gamepad, touch. Each changes
  minimum sizes and navigation.
- **Existing menus.** Find how screens open and close today. If each button `show()`s and `hide()`s other screens
  directly, replace that with the stack in step 3 before adding screens.
- **Input actions.** Menus read `ui_confirm`, `ui_cancel`, `ui_up/down/left/right`, `pause`, not raw keys (see
  `input-and-rebinding`).

## Playbook

### 1. Rank the HUD information

| Tier | Meaning | Examples (sample) | Placement and style |
|---|---|---|---|
| 1 Critical | Needed this second to survive | health, ammo in a shooter, boss health | Fixed corner or near the action, largest, always visible |
| 2 Situational | Needed now and then | objective, minimap, cooldowns | Other corners, smaller; can fade when unchanged for a while |
| 3 Ambient | Nice to know | score, currency, quest log | Shown on change, then fades; or only in the pause screen |

Rules:

- Keep the centre of the screen for the game; HUD lives in the corners and edges.
- Show change, not just state: a health bar with a trailing "damage chunk" (lagging bar that drains after 0.3-0.5 s)
  reads far better than a bar that jumps.
- Contrast: text at least 4.5:1 against what is behind it; put text on a translucent panel or give it an outline,
  because the game behind the HUD is unpredictable.
- Size: starting value for body text 24-28 px at 1080p for TV play, 16-18 px for desktop at arm's length. Console
  platforms publish their own minimums; check them. Scale with step 6.
- Never rely on colour alone: low health is red **and** pulses or shows an icon (see `game-accessibility`).

### 2. Draw the menu flow map before building screens

Write it as a small graph in the design notes. A sample shape:

```
Boot -> Title ("Press any button") -> Main menu
Main menu:  Continue -> game        New game -> Save slot -> Difficulty -> game
            Options -> [Display | Audio | Controls | Gameplay | Accessibility]
            Credits        Quit -> Confirm (PC only)
In game:    Pause -> Resume | Options (same screens) | Quit to main menu -> Confirm
```

- Maximum depth about 3 from the main menu. Deeper means a tab or a merged screen.
- Options screens are shared between main menu and pause menu: one implementation, two entry points.
- Every destructive action (quit, overwrite save, reset settings) gets a confirm dialog whose default focus is the
  safe choice.
- "Continue" is the default focus when a save exists; otherwise "New game".

### 3. Menu stack with focus memory

```ts
interface Screen {
  root: UIElement;
  firstFocus(): UIElement;
  lastFocus?: UIElement;
  onBack?(): boolean;        // return true to swallow Back (e.g., unsaved settings dialog)
  pausesGame?: boolean;
}

class MenuStack {
  private stack: Screen[] = [];
  push(s: Screen) {
    const top = this.top();
    if (top) { top.lastFocus = focusedElement(); top.root.setInteractive(false); }
    this.stack.push(s);
    s.root.show();
    setFocus(s.lastFocus ?? s.firstFocus());   // always focus something: gamepads need it
    updatePause(this.stack);
  }
  pop() {
    const s = this.stack.pop();
    s?.root.hide();
    const top = this.top();
    if (top) { top.root.setInteractive(true); setFocus(top.lastFocus ?? top.firstFocus()); }
    updatePause(this.stack);
  }
  back() {
    const top = this.top();
    if (!top || top.onBack?.()) return;
    if (this.stack.length > 1) this.pop();
  }
  top() { return this.stack[this.stack.length - 1]; }
}
```

Focus rules:

- Every screen has a first focus, and returning to a screen restores its last focus.
- `ui_cancel` calls `stack.back()` everywhere. Show the Back prompt in a footer with the current device's glyph.
- Mouse hover moves focus too, so mouse and gamepad never show two different highlights.
- Focus highlight must be obvious without colour: outline, scale 1.05, or a pointer marker.
- Up/down wraps in vertical lists; left/right changes sliders and option selectors on the focused row.
- Hold-to-repeat for sliders and lists: first repeat after 0.4 s, then every 0.08 s (starting values).
- Where automatic neighbour finding picks wrong (grids, tabs next to lists), set explicit neighbours.
- Shoulder buttons (LB/RB, L1/R1) switch tabs; tabs never need the stick.

### 4. Pause rules

- Pause stops gameplay time, physics, AI, animations and gameplay sounds; music ducks or keeps playing quietly;
  UI sounds still play; rumble stops.
- Auto-pause when the window loses focus, the app goes to background, or a controller disconnects (show "Reconnect
  controller" with the reconnect prompt).
- Pause must be reachable at nearly any time; if a moment cannot pause (online match), open an overlay menu that does
  not stop the game and say so.
- Resume restores the exact state: no buffered jump fires on resume, no held button counts as newly pressed
  (clear input edges when resuming).
- Action games: optional 3-2-1 countdown on resume.
- Cutscenes: Pause offers "Skip" (with confirm) when the cutscene is skippable.

### 5. Settings players expect

| Section | Must have | Strongly expected |
|---|---|---|
| Display | window mode (windowed / borderless / fullscreen), resolution, V-Sync, frame-rate cap | brightness/gamma calibration screen, render scale, FOV (3D) |
| Audio | master, music, effects, voice, UI volume sliders | mute when unfocused, subtitles toggle, output device |
| Controls | full rebinding (see `input-and-rebinding`), look sensitivity, invert Y | vibration strength, stick deadzone, hold/toggle per action |
| Gameplay | language, difficulty (if the game has it) | camera shake, hints, auto-aim |
| Accessibility | text size, subtitle size/background, colour-blind options, reduce motion, flashing effects | screen reader for menus, extended timers |

- Settings apply immediately and save immediately, except display mode/resolution: those apply with a "Keep these
  settings? Reverting in 15 s" dialog so a broken resolution fixes itself.
- Sliders show a number (0-100), not just a bar.
- "Reset to defaults" per section, with confirm.
- Audio sliders map to decibels correctly; see `audio-mixing`.

### 6. Safe areas and UI scaling

- Put all HUD and menus inside the platform's safe area: phone notches and rounded corners, TV overscan.
  Starting rule for TV: keep important UI inside the central 90% of width and height, and offer a "HUD margin"
  slider. Read the real safe area from the engine on mobile and console instead of guessing.
- Design at one reference resolution (1920x1080 is common) and scale by screen height, so ultra-wide screens get
  wider gaps, not smaller UI. Anchor elements to corners and edges, not absolute positions.
- Offer a UI scale setting (starting range 75%-150%) applied on top of the automatic scale.
- Test 16:9, 16:10, 21:9, 4:3, a tall phone in landscape, and 4K.

Engine pointers:

- **Godot 4:** Project Settings > Display > Window > Stretch Mode `canvas_items`, Aspect `expand`; anchors and
  containers; `get_tree().root.content_scale_factor` for user UI scale; `DisplayServer.get_display_safe_area()` for
  the notch-free rect.
- **Unity:** uGUI `CanvasScaler` set to Scale With Screen Size (reference 1920x1080, Match 0.5 as a starting value,
  or 1 to match height); UI Toolkit `PanelSettings` scale mode; `Screen.safeArea` for notches.
- **Unreal:** Project Settings > User Interface > DPI Scaling curve (by shortest side); `USafeZone` widget wraps
  content in the platform safe zone; CommonUI for gamepad-first menus.
- **Web:** HTML/CSS overlay with `env(safe-area-inset-top)` etc. (needs `viewport-fit=cover`) and `rem`-based sizes
  driven by a root font-size you scale.

### 7. Damage numbers

```ts
const MERGE_WINDOW = 0.3;   // seconds: rapid hits on one target add into one number
const MAX_NUMBERS = 40;     // pool size; oldest is recycled

function showDamage(target: Entity, amount: number, kind: "normal" | "crit" | "heal") {
  const live = numbers.find(n => n.target === target && n.kind === kind && n.age < MERGE_WINDOW);
  if (live) { live.value += amount; live.age = 0; live.pop = 1; return; }  // re-pop on merge
  const n = pool.get();                     // never allocate per hit (see performance-budgets)
  Object.assign(n, { target, value: amount, kind, age: 0, pop: 1,
                     offsetX: (Math.random() - 0.5) * 16, worldPos: target.headPosition() });
}

function updateNumber(n: DamageNumber, dt: number) {
  n.age += dt;
  const t = Math.min(n.age / 0.8, 1);       // 0.8 s life (starting value)
  n.screen = worldToScreen(n.worldPos);     // follow the hit point, not the moving target
  n.screen.y -= 40 * ease.outCubic(t);      // drift up
  n.scale = (n.kind === "crit" ? 1.5 : 1) * (1 + 0.4 * (1 - ease.outBack(Math.min(n.age / 0.15, 1))));
  n.alpha = t < 0.7 ? 1 : 1 - (t - 0.7) / 0.3;
  clampInsideSafeArea(n);                   // numbers near screen edges stay readable
  if (t >= 1) pool.release(n);
}
```

- Distinguish kinds by size, icon or shape as well as colour (crit bigger with "!", heal with "+").
- Players' own damage is the important feedback; enemy-on-ally numbers can be smaller or off.
- Offer a toggle (some players find them noisy) and keep the font with an outline for contrast.
- `ease` functions are in `game-juice`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Gamepad does nothing on a new screen | No initial focus | `setFocus(firstFocus())` on every push |
| Back from Options returns to the wrong button | Focus not remembered | Store `lastFocus` on push, restore on pop |
| Mouse and gamepad highlight different buttons | Hover and focus tracked separately | Hover sets focus |
| Player jumps when closing the pause menu | Confirm press leaks into gameplay | Clear input edges on resume; switch input context first |
| UI cut off on phones or TVs | Absolute positions, safe area ignored | Anchor to edges inside the safe area; HUD margin slider |
| UI tiny on 4K, huge on 720p | No scaling, or scaling by width on ultra-wide | Scale by height from a reference resolution; UI scale setting |
| Health is hard to read in bright scenes | Text drawn straight on the game | Panel or outline; 4.5:1 contrast |
| Resolution change leaves a black screen | Applied with no revert | 15 s keep/revert dialog |
| Damage numbers overlap into noise | One number per hit | Merge hits within 0.3 s, pool and cap |

## Done when

- [ ] A written menu flow map exists and matches the built screens.
- [ ] Every screen is fully usable with gamepad only, keyboard only, mouse only (and touch if mobile).
- [ ] Back works on every screen and focus is restored when returning.
- [ ] Pause stops gameplay and rumble, auto-pauses on focus loss and controller disconnect, and resuming fires no
      stray action.
- [ ] Settings include the "must have" column, apply and save immediately, and display changes can revert.
- [ ] HUD and menus stay inside safe areas at 16:9, 21:9, 4:3 and on a notched phone, and scale correctly at 720p
      and 4K, with a user UI scale option.
- [ ] HUD tier-1 info is readable at a glance over the brightest and darkest scenes.
