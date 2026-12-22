---
name: itch-release
description: Prepares and ships a game on itch.io - butler push commands with channels and version numbers, HTML5 build settings (viewport size, SharedArrayBuffer option, fullscreen button, mobile), project page setup, and devlogs, with uploads and publishing left to the developer unless they ask. Use when the user says "upload to itch", "itch.io page", "butler push", "my web build doesn't work on itch", "SharedArrayBuffer error", "HTML5 game on itch", "itch channels" or "write a devlog".
---

# itch.io release

itch.io takes any build, but two things decide whether it goes smoothly: pushing builds with butler (so updates are
small patches with version numbers, one channel per platform) and getting the HTML5 settings right (index.html at the
root, relative paths, correct viewport and threading options). The agent prepares builds, the push script and page
text; the developer runs the push, edits the page and sets it public, unless they explicitly ask the agent to run the
push for them.

## Check first

- The project's itch.io URL (`https://<user>.itch.io/<game>`). The butler target is `<user>/<game>` in lowercase.
  Ask the developer; do not guess the account name.
- Is butler installed and logged in on the developer's machine (`butler version`, `butler login`)? Logging in opens a
  browser for their account; that is the developer's step. In CI, butler reads an API key from the `BUTLER_API_KEY`
  environment variable, which the developer stores as a secret.
- Engine and export: does the web export need threads? Godot 4 web exports with threads enabled need
  SharedArrayBuffer (step 4); Unity WebGL and most JS frameworks do not unless configured to.
- itch.io's options and limits change. The facts below were checked against itch.io's creator documentation in
  December 2026; tell the developer to re-check the current docs pages (uploading HTML5 games, butler) where anything
  differs.
- Related skills: `game-jam` for jam submission timing, `playtesting` for gathering feedback from the page.

## Playbook

### 1. Builds and folders

```
builds/
  windows/   (executable + data; test by running from this folder on a clean machine)
  linux/
  mac/
  web/       (index.html at the top level of this folder)
VERSION      (one line, for example 1.2.0, UTF-8 without BOM)
```

- Each folder is exactly what players get. No debug symbols, no editor files.
- Keep the version in one `VERSION` file that both the game (shown on the title screen) and butler read.

### 2. butler push with channels

Channels are upload slots; name them by platform so itch tags them automatically (names containing `win`/`windows`,
`linux`, `mac`/`osx`, `android` are tagged; use lowercase kebab-case):

```sh
#!/bin/sh
# push.sh - the developer runs this (or asks the agent to). Requires: butler logged in.
set -e
TARGET="<user>/<game>"          # from the project URL
butler push builds/windows "$TARGET:windows" --userversion-file VERSION --if-changed --ignore '*.pdb'
butler push builds/linux   "$TARGET:linux"   --userversion-file VERSION --if-changed
butler push builds/mac     "$TARGET:mac"     --userversion-file VERSION --if-changed
butler push builds/web     "$TARGET:html5"   --userversion-file VERSION --if-changed
butler status "$TARGET"
```

- Check first with `--dry-run` (lists files, uploads nothing); good for testing ignore patterns.
- butler only uploads what changed between builds, so updates are fast and players with the itch app get patches.
- Separate test channels (`windows-beta`) let testers download a build without replacing the public one.
- The directory can also be a `.zip`, but pushing the folder gives better patches.

### 3. After the first push (developer, on the Edit game page)

- Set the project kind to **HTML** for browser games (instead of Downloadable) and mark the web upload as
  "This file will be played in the browser" (HTML5 / playable in browser).
- Check the platform tags on each upload, set the display names (for example "Windows 64-bit").
- Pricing (free, paid, pay-what-you-want with a minimum), visibility (draft, restricted, public) and community
  settings are the developer's choices.

### 4. HTML5 build settings

Upload rules (from itch.io's HTML5 docs):
- A ZIP with `index.html` as the entry point, relative paths only (no leading `/`).
- At most 1,000 files after extraction, 500 MB total, 200 MB per file, paths up to 240 characters. Formats other
  than ZIP are not supported.
- File names are case sensitive on the server even if they are not on Windows or macOS: `Hero.png` and `hero.png`
  are different files. Mismatches show as 403 errors in the browser console.

Embed options on the Edit game page:

| Option | What to set |
|---|---|
| Viewport | "Embed in page" with the game's base resolution (for example 960 x 540 or 1280 x 720), or "Click to launch in fullscreen" for games that need the whole screen |
| Fullscreen button | Enable itch's button if the game has no fullscreen toggle of its own |
| Mobile friendly | Enable only if tested on phones (touch input, orientation); otherwise players see a warning |
| Scrollbars | Leave off unless the game is larger than its viewport |
| Automatically start on page load | Off by default ("click to play"); auto-start may be muted by browsers |
| SharedArrayBuffer support | Enable only if the build needs threads (for example a Godot 4 web export with threads). It sets the cross-origin isolation headers, which can break things the page loads from other domains (ads, external scripts, some embeds) |

Engine notes:
- Godot 4: prefer exporting without threads for the widest compatibility when the game allows it; otherwise turn on
  the SharedArrayBuffer option. Check the Godot version's web export docs for the current option name.
- Unity WebGL: use a compression setting that itch's server delivers correctly, or enable the decompression fallback;
  test in the browser after upload.
- Make the canvas fill its container and handle resize; the itch embed and fullscreen both change the size.
- Audio starts only after a user gesture in browsers; start music on the first click or key press.

Test the uploaded build in a private/incognito window in at least two browsers, with the developer tools console open.

### 5. Page setup (agent drafts, developer publishes)

Draft for the developer:
- Title, one-line tagline, and a short description that says what you do in the first sentence.
- Controls (keyboard, gamepad, touch), how to win, expected play time, known issues.
- Cover image (itch.io recommends 630 x 500; check the current page), 3-5 gameplay screenshots, an optional GIF of the
  core action.
- Genre, tags (only accurate ones), and accessibility notes (subtitles, remappable controls, colour-blind options).
- Custom page theme colours that keep text readable (check contrast).

Facts about the game (title, team names, prices) come from the developer.

### 6. Devlogs

Devlogs are posts attached to the project and shown to followers. A useful pattern:
- Post at each meaningful update: what changed (with a GIF or screenshot), why, what is next, and what feedback you
  want.
- Title with the version number and the headline change ("1.2.0: new boss and controller support").
- Keep changelogs in the repository (`CHANGELOG.md`) and adapt the latest entry into the devlog draft.
- The developer publishes the post.

### 7. Updates after release

- Bump `VERSION`, rebuild, `butler push` to the same channels (the developer runs it, or the agent if asked).
- For browser games, players get the new build on reload; mention cache issues in the devlog if assets were renamed.
- Never delete and re-create uploads to update them: it loses download counts and breaks the itch app's patching.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Web game shows a blank page or 404 | `index.html` inside a subfolder of the ZIP | Put `index.html` at the ZIP root |
| Some assets fail with 403 | File name case differs from the reference | Match case exactly; test on a case-sensitive server |
| "SharedArrayBuffer is not defined" | Threaded web export without the option enabled | Enable SharedArrayBuffer support, or export without threads |
| External fonts/scripts stop loading | SharedArrayBuffer option turned on (cross-origin isolation) | Self-host those files or export without threads |
| Upload is rejected | Over 1,000 files or size limits | Pack assets into fewer files; remove unused files |
| Game is cropped or tiny in the embed | Viewport size does not match the game, canvas not resizing | Set the viewport to the base resolution; handle resize |
| No sound | Audio context started before a user gesture | Start audio on first input |
| Wrong platform icons on downloads | Channel names without platform words | Name channels `windows`, `linux`, `mac`, `html5`; fix tags on the Edit page |

## Done when

- [ ] Builds per platform live in separate folders, with one `VERSION` file used by the game and by butler.
- [ ] `push.sh` (or a CI job using `BUTLER_API_KEY` set by the developer) pushes each folder to its channel with
      `--userversion-file`; a `--dry-run` was checked.
- [ ] The web ZIP meets itch's limits, `index.html` is at its root, and paths are relative with matching case.
- [ ] Embed settings (viewport, fullscreen, mobile, SharedArrayBuffer only if needed) are written down for the developer.
- [ ] Page text, cover, screenshots and a devlog draft are ready; the developer has been asked to push (unless they
      asked the agent to), set the page kind and visibility, and publish.
