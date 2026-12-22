---
name: game-jam
description: Plans and runs a game jam entry against the clock - an hour-by-hour plan for 48 or 72 hours, a cut list decided up front, what to build first, placeholder art and audio, and a submission checklist (builds, web build, page, screenshots) for the developer to submit. Use when the user says "game jam", "Ludum Dare", "GMTK jam", "48 hour jam", "72 hour jam", "jam starts tomorrow", "plan my jam", "what should I cut" or "jam submission checklist".
---

# Game jam

A jam game succeeds by being finished: one small mechanic, playable in a browser in under a minute, with a clear start
and end. The plan works backwards from the deadline: the last quarter of the time is reserved for polish, builds and
the page, the core loop has to be playable by about a third of the way in, and every feature is sorted into "must",
"should" and "cut first" before work starts.

## Check first

- The jam's rules page, read by the user or with them: length, whether it is solo/team, whether pre-made assets or code
  are allowed, the theme reveal time, the submission deadline in the user's own time zone, and any required platforms
  or engines. Jam rules differ and change each edition; follow the current page, not memory.
- Engine and version the user knows best. A jam is not the time to learn a new engine. Check that the web export works
  on an empty project before the jam starts (export templates installed, build opens in a browser).
- Team size and roles, and the hours each person can really work (sleep counts as hours you do not have).
- Where the game will be hosted (usually itch.io for most jams). Load `itch-release` for upload and HTML5 settings.
- Other useful skills: `game-design-doc` for a one-page plan, `game-juice` for the polish pass, `playtesting` for a
  quick session on the last day.

## Playbook

### 1. Before the jam (the day before)

- Empty project with the engine version, web export tested, version control set up, a build script or export preset
  saved.
- A reusable starter you are allowed to use under the jam's rules: input mapping, scene switching, a pause menu, audio
  volume, a fullscreen toggle. Keep it tiny.
- Tools ready: an image editor, a sound effect generator, a music tool or a list of allowed free assets with licences
  noted (only if the rules allow third-party assets).
- Sleep plan written down. Teams: agree who has final say on design so arguments end quickly.

### 2. Theme to idea in the first 1-2 hours

1. Each person writes 5-10 ideas in 15 minutes. Quantity, no judging.
2. For each idea, write the core action in one verb phrase ("drag magnets to steer metal"), what the player sees in
   the first 10 seconds, and how a round ends.
3. Score each 1-5 on: fits the theme, buildable by the team in half the time, fun as a grey-box prototype,
   different from the obvious take. Pick the top score; break ties with "which can we prototype in 2 hours".
4. Write a one-paragraph pitch and the must/should/cut list (step 3). Load `game-design-doc` if the team wants the
   one-page template.

### 3. The cut list, decided at the start

| Must (the game does not exist without it) | Should (makes it good) | Cut first (only if ahead) |
|---|---|---|
| Core verb works with grey boxes | 3-5 levels or a difficulty ramp | Extra enemy types |
| Win and lose condition | Sound effects for every action | Music variations |
| Restart without reloading the page | Title screen with controls shown | Save system |
| Web build that loads | Juice: screen shake, particles, hit flash | Story, cutscenes |
| One complete short loop (1-5 min) | One music track | Online features, leaderboards |

Rule: nothing from "Should" starts until every "Must" works in a build. Re-read the list at every checkpoint in the
plan and move items down when behind.

### 4. Hour-by-hour plans

48 hours (times from theme reveal; shift to the real start):

| Hours | Goal | Checkpoint |
|---|---|---|
| 0-2 | Ideas, pick one, cut list | Pitch written |
| 2-6 | Grey-box core verb | Someone else can play the verb for 30 s |
| 6-8 | Win/lose, restart | Full loop playable in grey boxes |
| 8-9 | First web build uploaded as a private/draft page | Build opens in a browser on another machine |
| 9-17 | Sleep | |
| 17-26 | Content: levels/waves, placeholder art in final style | 3+ levels playable |
| 26-28 | Sound effects pass, title screen, controls shown | Build 2 |
| 28-36 | Sleep | |
| 36-42 | Art and juice pass, music, balancing from a quick playtest | Build 3 |
| 42-45 | Feature freeze. Bug fixes only | Final build candidate |
| 45-47 | Page text, screenshots, GIF, submission (developer) | Submitted |
| 47-48 | Buffer for upload problems | |

72 hours: same shape, with the core loop due by hour 10, a full content day (hours 24-40), a real playtest around hour
44, feature freeze at hour 64 and submission by hour 68 with 4 hours of buffer. Extra time goes to content and polish,
never to a bigger core idea.

For shorter jams (a few hours to 24 hours), compress the same ratios: about 10% idea, 30% core loop, 35% content,
25% polish and submission.

### 5. What to build first

1. The core verb with rectangles and circles, fully responsive (input feels right before anything else).
2. Fail state and restart (one key, under 1 second).
3. Win state or score, so a round ends.
4. A web build, uploaded early, so export problems surface on day one.
5. Only then levels, art, sound and menus.

### 6. Placeholder art and audio that can ship

- Pick a tiny, consistent style you can finish: flat shapes with 3-5 colours, 16x16 pixel sprites, or monochrome with
  one accent colour. A consistent simple style beats half-finished detailed art.
- Use one palette from the start (a 4-8 colour palette) so placeholders already look intentional.
- Sound: a free sound-effect generator covers jumps, hits, pickups and UI clicks in minutes. One looping track, kept
  quiet (music around -12 to -18 dB relative to effects), with a mute button.
- If the rules allow third-party assets, log each one with its source and licence in an `ASSETS.md` as you add it.
  Many licences require attribution on the game page, and jam organisers may ask what was pre-made.

### 7. Submission checklist (the developer submits)

The agent prepares builds and text; the developer uploads, fills the jam form and presses submit, because those steps
publish under their account and accept the jam's terms.

- [ ] Final web build tested in a fresh private/incognito window in Chrome and Firefox; loads in under ~10 s.
- [ ] Optional downloadable builds (Windows/macOS/Linux) zipped and run once on a clean folder.
- [ ] Page text drafted: one-line pitch, controls (keyboard and gamepad if supported), how to win, team names as the
      user gives them, tools used, theme interpretation, known bugs.
- [ ] Screenshots: 3-5 at the game's real resolution showing actual gameplay, plus a cover image (itch.io recommends
      630x500 for covers; check the current page) and an optional short GIF of the core verb.
- [ ] Embed settings checked for web builds (viewport size, fullscreen button, mobile friendly or not). See
      `itch-release`.
- [ ] Stop and ask the user to upload the files, set the page public or attach it to the jam, and submit before the
      deadline. Remind them most jams allow bug-fix uploads for a short window only, per the rules.

### 8. After submitting

Play and rate other entries (many jams weight visibility by how many games you rate), keep a notes file of feedback,
and write a short post-mortem: what was cut, what took longer than planned, what to prepare before the next jam.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Nothing playable at the halfway point | Idea too big or art made before the core | Cut to the core verb; grey boxes until the loop works |
| Web build fails at the last hour | First export attempted at the end | Export and upload a test build in the first day |
| Game is good but nobody understands it | Controls and goal not shown | Show controls on screen in the first level; add a one-line goal |
| Team arguments eat hours | No one owns design decisions | Agree a decider before the jam |
| Exhausted, buggy final build | No sleep, features added after freeze | Sleep blocks in the plan; feature freeze hours before deadline |
| Submission missed | Deadline read in the wrong time zone, upload problems | Convert deadline to local time; keep 1-4 h buffer |
| Disqualified or flagged | Pre-made assets against the rules | Read the rules page; keep an asset log with licences |

## Done when

- [ ] Jam rules, deadline in local time and allowed assets are noted from the current rules page.
- [ ] A must/should/cut list and an hour-by-hour plan exist and were reviewed at each checkpoint.
- [ ] The core loop was playable as a web build by about a third of the jam.
- [ ] Final builds tested in a fresh browser window (and downloads run once), feature freeze respected.
- [ ] Page text, screenshots and cover image are ready, and the user has been asked to upload and submit themselves.
