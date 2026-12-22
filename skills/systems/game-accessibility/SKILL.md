---
name: game-accessibility
description: Applies a practical accessibility checklist to a game - subtitles with speaker names and sizes, colour-blind-safe palettes with shape cues instead of only filters, remapping, difficulty and assist options, hold/toggle, reduce motion and flash limits, screen reader basics for menus, cognitive load - and explains how to test each item. Use when the user says "make my game accessible", "accessibility options", "colourblind mode", "colorblind", "subtitles", "captions", "difficulty options", "assist mode", "screen reader", "photosensitivity", "epilepsy warning" or "accessibility review".
---

# Game accessibility

Most accessibility work is a set of small, well-known options plus one design habit: never carry important
information on a single channel (colour only, sound only, timing only). Do the high-value, low-cost items first,
build them into the systems that already exist (input layer, settings, HUD, audio), and test each one by playing
with that channel taken away.

## Check first

- **Platforms.** Console platforms publish accessibility guidelines and certification notes (for example Xbox
  Accessibility Guidelines); mobile stores expect OS text size and screen reader support to be respected where
  possible. Check which apply.
- **Existing settings screen and save file.** Accessibility options live there (see `hud-and-menus`).
- **Input layer.** Remapping and hold/toggle belong in `input-and-rebinding`; check whether it exists.
- **Where information is carried.** Skim the game for: colour-coded teams/items/hazards, audio-only cues
  (footsteps, off-screen enemies), timed inputs (QTEs, mashing), and text in images.
- **Genre and scope.** A small jam game still gets the first list; a large game should do all of it.

## Playbook

### 1. First pass: cheap and high value (do these in any game)

1. Subtitles for all speech, off/on chosen at first launch, with size and background options (step 2).
2. Full control remapping for keyboard and gamepad, plus hold/toggle options (`input-and-rebinding`).
3. Separate volume sliders: music, effects, voice, UI (`audio-mixing`).
4. No information by colour alone (step 3).
5. Screen shake slider, reduce motion toggle, flashing effects toggle (step 6, `game-juice`).
6. Text size option and readable defaults (`hud-and-menus`).
7. Pause anywhere in single-player; no unskippable long cutscenes.
8. Remember all settings, and show them before the game starts on first launch (or a short accessibility
   prompt: subtitles, text size, colour-blind, motion).

### 2. Subtitles and captions

- **Speaker name** before the line ("MIRA: Over here!") and optionally a speaker colour (colour is extra, the name
  is the information).
- **Size:** at least three sizes; starting value for the default is about 4.5-5% of screen height at 1080p for TV
  play (roughly 46-54 px), and the largest about twice that. Check the platform's own minimums.
- **Background:** a box behind the text with adjustable opacity (0-100%, default 60-75%).
- **Layout:** at most two lines, about 40 characters per line, bottom centre inside the safe area.
- **Timing:** on screen long enough to read, not only as long as the audio:

```ts
// Starting values: 15 characters per second reading speed, minimum 1.5 s.
function subtitleDuration(text: string, audioSeconds: number) {
  const readSeconds = Math.max(1.5, text.length / 15);
  return Math.max(audioSeconds + 0.3, readSeconds);
}
```

- **Captions** (an option, separate from subtitles): important non-speech sounds in brackets, "[Footsteps behind
  you]", "[Alarm]". Add a direction arrow for sounds from off-screen.
- Background chatter can be subtitled smaller or off; story and instructions never.

### 3. Colour: design palettes, do not lean on filters

Full-screen colour-blind filters shift every colour and still leave problem pairs. Fix the information instead:

- **Redundant cues:** shape, icon, pattern or label next to every colour meaning. Team A circles, team B
  triangles; poison puddles bubble, not just green; rare items get a border style, not just purple.
- **Luminance contrast** between colours that must be told apart: convert a screenshot to greyscale; if the pair
  becomes the same grey, change one of them.
- **Safe base palette:** a well-tested set that most colour-vision types can tell apart:

| Name | Hex |
|---|---|
| orange | `#E69F00` |
| sky blue | `#56B4E9` |
| bluish green | `#009E73` |
| yellow | `#F0E442` |
| blue | `#0072B2` |
| vermillion | `#D55E00` |
| reddish purple | `#CC79A7` |
| black | `#000000` |

  Avoid red vs green, green vs brown, blue vs purple as the only difference.
- **Customisable colours** for the few things that matter most (enemy outline, team colours, hit markers): a
  colour picker or a handful of presets beats a generic filter.
- Offer filters only as an extra, after the above is done.

### 4. Input and motor

- Remapping, hold/toggle, adjustable stick deadzone and sensitivity: `input-and-rebinding`.
- Replace button mashing with hold, and allow QTEs to auto-complete or be slowed.
- Avoid inputs that need several buttons at once; offer alternatives (sequence or single button).
- Adjustable timing windows for rhythm/parry/combo inputs.
- Auto-sprint, auto-aim / aim assist strength, and one-handed layouts where the genre allows.
- Support the OS cursor size and avoid tiny click targets (minimum 44 px/pt on touch).

### 5. Difficulty and assist options

Separate switches beat one "Easy" mode, because people need different help:

| Option (sample) | Typical range |
|---|---|
| Game speed | 50%-100% |
| Damage taken | 0%-200% |
| Enemy aggression / count | low-normal-high |
| Aim assist | off-strong |
| Puzzle hints / skip | off, hint, skip after N fails |
| Invincibility / infinite resources | off/on |
| Extended timers | off, x1.5, x2, no timers |

- Changeable at any time, no shaming text ("baby mode"), and no locked achievements unless the user wants that.
- Pair with checkpoints and a way to skip a section after repeated failure.

### 6. Motion, flashing and vision comfort

- Camera shake slider (0-100%), reduce motion toggle (removes camera bob, zoom punches, parallax intensity, large
  UI animations), motion blur toggle, depth of field toggle, FOV slider in 3D (sample range 60-110 degrees).
- Flashing: never more than **three flashes in any one-second period**; avoid large saturated red flashes and
  high-contrast stripes or flicker filling the screen. A warning screen does not replace fixing these.
- Brightness/gamma calibration screen; HUD and subtitle backgrounds keep contrast at 4.5:1 or more.
- Optional high-contrast mode for gameplay-critical objects (enemies, interactables) on top of the art.

### 7. Hearing

- Every gameplay-relevant sound has a visual equivalent: damage direction indicator, enemy alert icon, sound
  radar or captions with direction.
- Mono audio option (for single-sided hearing), and a "boost dialogue" option or a voice slider.
- Do not hide information in music only (rhythm games aside, and those give a visual track).

### 8. Screen reader basics for menus

At minimum, menus speak what is focused when focus changes:

```ts
// Announce: label, role, value, position. Interrupt the previous announcement on every focus change.
function announceFocus(el: UIElement, index: number, count: number) {
  const parts = [el.label, el.role];                 // "Music volume", "slider"
  if (el.value !== undefined) parts.push(el.valueText); // "70 percent"
  parts.push(`${index + 1} of ${count}`);
  tts.speak(parts.join(", "), { interrupt: true });
}
```

- Speak screen titles when a screen opens, and dialog text when a dialog appears.
- Options: the OS screen reader via the engine's accessibility layer where available, or the OS text-to-speech
  voice as a self-voicing fallback.
- Per engine, check the project's version:
  - Godot: `DisplayServer.tts_speak()` (4.0+) for self-voicing; Godot 4.5 added experimental screen reader support
    for Control nodes through AccessKit; check the class reference of your version for the accessibility
    properties on `Control`.
  - Unity 6: the Accessibility module (`UnityEngine.Accessibility`: `AssistiveSupport`, `AccessibilityHierarchy`,
    `AccessibilityNode`) talks to TalkBack and VoiceOver on mobile, and to Narrator and macOS VoiceOver from 6.3.
    You build the node hierarchy yourself; it is not derived from the UI.
  - Unreal: Slate/UMG accessibility (accessible text and behaviour per widget) on supported platforms.
  - Web: menus built from real `<button>`, `<input type="range">` and ARIA labels work with screen readers directly;
    canvas-drawn menus need an off-screen DOM mirror or an `aria-live` region.
- A screen reader toggle in settings, plus an obvious shortcut on the first screen (many games use a hold or a
  key press before any menu) so a blind player can turn it on unaided.

### 9. Cognitive load

- Current objective always available (pause screen or a button), and a short recap when continuing a save.
- Tutorials replayable from the menu; controls reference in the pause menu.
- Consistent controls across modes; one new mechanic at a time.
- Clear, plain-language text; icons with labels; avoid walls of text.
- No hard time pressure on reading or decisions unless it is the point, and then offer extended timers.
- Option to reduce simultaneous HUD elements or hide non-essential ones.

Longer per-category checklist with test steps: [references/checklist.md](references/checklist.md).

## How to test

Test each channel by removing it:

- **Sound off:** play 15 minutes muted. Every needed cue must still reach you.
- **Greyscale:** take screenshots of busy scenes and desaturate them; any pair that matters must still differ.
  Also use a colour-blindness simulator (for example the "emulate vision deficiencies" option in Chromium DevTools
  for web builds, or an image simulator on screenshots).
- **One input at a time:** keyboard only, gamepad only, mouse only, and one hand on the gamepad.
- **Text size max and UI scale max:** nothing overlaps or gets cut off; check the longest language too
  (`localization`).
- **Motion and flash off:** shake, bob and flashes really stop; record a fight and step through frames to count
  flashes per second.
- **Screen reader on:** navigate from launch to gameplay and change a setting with eyes closed.
- **Difficulty extremes:** play a section at the lowest settings to make sure it can actually be finished.
- **Real players:** recruit disabled playtesters, pay them, and ask what blocked them (see `playtesting`).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Colour-blind players still cannot tell teams apart | Only a filter was added | Shapes/icons plus a tested palette and custom colours |
| Subtitles vanish before they can be read | Duration tied to audio length | Reading-speed minimum (15 chars/s, 1.5 s) |
| Subtitles unreadable on bright scenes | No background box | Background with adjustable opacity |
| Players do not know who is speaking | No speaker labels | Speaker name prefix |
| Reduce motion does nothing noticeable | Only one effect wired to the setting | Route shake, bob, zooms, parallax and big UI tweens through it |
| Seizure-risk report after launch | Rapid full-screen flashes | Max 3 flashes per second; flashing toggle; test frame by frame |
| Blind player cannot reach the screen reader setting | Toggle buried in menus | Announce on first screen with a simple shortcut |
| Assist options "break" achievements and players avoid them | Punishing design | Decide intentionally; avoid shaming labels |

## Done when

- [ ] Everything in the first-pass list (step 1) is implemented and saved between sessions.
- [ ] No gameplay information is carried by colour alone or sound alone (greyscale and muted tests pass).
- [ ] Subtitles have speaker names, three or more sizes, a background option and reading-speed timing.
- [ ] Shake, reduce motion and flashing toggles each work, and no flash pattern exceeds three per second.
- [ ] Difficulty or assist options exist and can be changed at any time without shaming text.
- [ ] Menus are navigable with gamepad only and keyboard only, and announce focus when the screen reader option
      is on (where the scope includes it).
- [ ] Each item in the "How to test" list has been run, with findings fixed or logged.
