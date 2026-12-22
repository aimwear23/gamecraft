# Accessibility checklist with test steps

Mark each row Done, N/A (with a reason) or Logged (with an issue). "Tier" is a rough cost guide:
1 = small change, do in every game; 2 = moderate; 3 = larger feature.

## Vision

| Tier | Item | How to test |
|---|---|---|
| 1 | Default text readable at the target distance; text size option | View on the real screen at play distance (TV 3 m, handheld at arm's length) |
| 1 | Text contrast 4.5:1 or more (subtitles, HUD, menus) | Contrast checker on screenshots over the brightest and darkest scenes |
| 1 | No information by colour alone | Greyscale screenshots of busy scenes; every pair that matters still differs |
| 1 | Brightness/gamma setting | Calibration screen shows its reference symbol at default on a dim and a bright display |
| 2 | Customisable colours for key elements (enemies, teams, markers) | Change each preset and confirm the whole game uses it |
| 2 | UI scale setting with no overlap at max | Max UI scale with the longest language |
| 2 | High-contrast option for gameplay-critical objects | Play a dark level with it on |
| 3 | Screen reader / self-voicing for menus | Eyes closed: launch, change a setting, start the game |

## Hearing

| Tier | Item | How to test |
|---|---|---|
| 1 | Subtitles for all speech, with speaker names | Play muted through every cutscene and dialogue |
| 1 | Subtitle size (3+ options) and background opacity | Check each size at 720p and 4K |
| 1 | Separate music / effects / voice / UI volume | Each slider at 0 silences only its own bus |
| 2 | Captions for gameplay-relevant sounds, with direction | Play muted; every threat is still noticed |
| 2 | Mono audio option | Listen with one earbud; no information lost |
| 2 | Visual indicator for damage direction and off-screen threats | Muted play, attacked from behind |

## Motor

| Tier | Item | How to test |
|---|---|---|
| 1 | Full remapping, keyboard and gamepad, with conflicts handled | Swap every action; restart; bindings persist |
| 1 | Hold/toggle for every held action | Play a section using toggles only |
| 1 | No required button mashing | Search design for mash prompts; each has a hold alternative |
| 2 | Adjustable deadzone, sensitivity, invert per axis | Worn pad with drift; extreme sensitivity values |
| 2 | Adjustable timing windows / QTE auto-complete | Finish QTE sections without pressing the prompt in time |
| 2 | Aim assist / auto-sprint / auto-pickup options | Play with all assists on |
| 3 | One-handed layout or full mouse-only / gamepad-only play | Finish the first hour with one hand |

## Cognitive

| Tier | Item | How to test |
|---|---|---|
| 1 | Pause anywhere in single-player | Try pausing in cutscenes, dialogue, boss fights |
| 1 | Current objective always available | Leave for a week (or ask a new player) and resume |
| 1 | Controls reference in the pause menu, matching current bindings | Rebind, then check the reference |
| 2 | Replayable tutorials, recap on continue | Load an old save |
| 2 | Extended or disabled timers for reading and decisions | Read every timed prompt at slow reading speed |
| 2 | Plain-language text, icons with labels | Ask a new player to explain each icon |

## Motion and photosensitivity

| Tier | Item | How to test |
|---|---|---|
| 1 | Screen shake slider including 0 | Big explosion at 0: camera does not move |
| 1 | Flashing effects toggle; never more than 3 flashes per second | Record the busiest fight, step frame by frame and count luminance flashes |
| 1 | Reduce motion toggle (bob, zoom punches, parallax, large UI motion) | Toggle on; check each listed effect |
| 2 | Motion blur and depth of field toggles; FOV slider (3D) | Each setting visibly changes rendering |
| 2 | Photosensitivity notice at start (in addition to the fixes above) | Present on first launch |

## Difficulty and assists

| Tier | Item | How to test |
|---|---|---|
| 1 | Difficulty can change at any time | Change mid-level; no restart needed |
| 2 | Separate assist switches (speed, damage taken, hints, timers) | Each switch affects only its own system |
| 2 | Skip-after-failure for puzzles or combat sections | Fail the same section repeatedly |
| 3 | Invincibility / infinite resources | Finish a level with it on; no softlocks |

## Before release

- [ ] Settings shown or offered at first launch (subtitles, text size, colour, motion).
- [ ] Store page lists the accessibility features honestly.
- [ ] At least one round of playtesting with disabled players, paid, with findings fixed or logged.
