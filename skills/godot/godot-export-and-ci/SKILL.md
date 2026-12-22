---
name: godot-export-and-ci
description: Export Godot 4 games reliably - export presets and export_presets.cfg, export templates, headless command-line builds (--headless --import --export-release), web exports with or without threads (COOP/COEP headers, single-threaded, itch.io and GitHub Pages), a GitHub Actions workflow that tests and exports, and running GDScript tests headless with a tiny SceneTree runner, GUT or gdUnit4. Use when "export my Godot game", "build from the command line", "set up CI for Godot", "GitHub Actions Godot export", "web build shows SharedArrayBuffer error", "black screen on itch.io", "run tests headless", or "export templates missing".
---

# Exporting and CI for Godot 4

An export is the project packed with a platform template; CI is the same export run headless on a clean machine.
The one idea: everything a build needs (presets, settings, test runner, Godot version) is **committed to the
repo**, so `godot --headless --export-release "<preset>" <path>` gives the same result on any machine.

## Check first

- Written for **Godot 4.4+**. 4.3 made single-threaded web export the default; 4.5 writes Windows icon/metadata
  without rcedit and adds the shader baker export option; 4.7 downloads export templates per platform.
- Exact engine version: `project.godot` `config/features` shows only major.minor (e.g. `"4.4"`). Ask the user or
  check the editor's About dialog for the patch version (e.g. 4.4.1); CI and templates must match it exactly.
- `export_presets.cfg` in the project root: commit it. Secrets (Android keystore passwords, encryption key) are
  stored in `.godot/export_credentials.cfg`, which must **not** be committed; CI supplies them by environment
  variables instead.
- `.gitignore` should contain `.godot/` and the build output folder; `*.uid` and `*.import` files must be committed.
- C# projects use the .NET editor build and cannot export to Web in Godot 4.
- Check `rendering/renderer/rendering_method.web` (Web always uses the Compatibility renderer); test visuals there.

## Playbook

### 1. Create presets in the editor

Project > Export > Add for each platform, then Manage Export Templates > Download (or install the `.tpz`
manually). Keep preset names simple: `Windows Desktop`, `Linux`, `macOS`, `Web`, `Android`. Set per preset:
- **Export path** relative to the project, inside an ignored folder (`build/web/index.html`).
- **Resources > Exclude filter**: `tests/*, docs/*` so test code is not shipped.
- **Embed PCK** on desktop for a single executable (optional).

Keys you may edit by hand in `export_presets.cfg` (everything else: use the editor):

```ini
[preset.3]

name="Web"
platform="Web"
runnable=true
export_filter="all_resources"
exclude_filter="tests/*"
export_path="build/web/index.html"

[preset.3.options]

variant/thread_support=false
progressive_web_app/enabled=false
```

### 2. Command-line export

```bash
# Paths in --export-* are relative to the folder containing project.godot, not the shell's cwd.
godot --headless --path . --import                                   # build the .godot/ cache (class names, imports)
godot --headless --path . --export-release "Linux" build/linux/game.x86_64
godot --headless --path . --export-release "Windows Desktop" build/windows/game.exe
godot --headless --path . --export-release "Web" build/web/index.html
godot --headless --path . --export-debug "Linux" build/linux-debug/game.x86_64
godot --headless --path . --export-pack "Linux" build/patch/content.pck   # data pack only
```

- Create the output folder first (`mkdir -p build/web`); Godot does not always create nested folders.
- A fresh clone has no `.godot/` cache: always run `--import` once before exporting or testing, or global
  `class_name`s and imported textures are missing.
- Godot can exit with code 0 even when some export steps logged errors; in CI also check that the output file
  exists and grep the log for `ERROR:`.
- Export templates live in `~/.local/share/godot/export_templates/<version>.<status>/` on Linux
  (e.g. `4.4.1.stable`), `%APPDATA%\Godot\export_templates\...` on Windows,
  `~/Library/Application Support/Godot/export_templates/...` on macOS.

### 3. Web exports

| Option | Headers needed | Hosts |
|---|---|---|
| Single-threaded (`variant/thread_support=false`, default since 4.3) | None | Anywhere: GitHub Pages, itch.io, any static host |
| Threaded (`variant/thread_support=true`) | `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp` | Hosts where you control headers; itch.io with its SharedArrayBuffer option enabled |
| Threaded + PWA "Ensure Cross Origin Isolation Headers" | Injected by a service worker after first load | Static hosts without header control; first visit reloads once |

Rules:
- Prefer single-threaded unless the game measurably needs threads (heavy audio or many background loads).
- Serve with gzip/brotli for `.wasm` and `.pck` (GitHub Pages does this automatically; itch.io does not) and with
  MIME `application/wasm` for `.wasm`.
- Keep the generated file names; the HTML loader references them.
- Test locally with the right headers:
  `python3 scripts/serve_web.py build/web` (threaded) or `--no-isolation` (proves a single-threaded build works
  without headers). Opening `index.html` from disk (`file://`) never works.
- Audio starts only after a user click/key press in browsers; show a "click to start" screen.
- Upload to itch.io as a zip of the folder contents with `index.html` at the zip root.

### 4. Headless tests

Smallest option with no addon: a `SceneTree` script that loads every `res://tests/test_*.gd`, runs its `test_*`
methods and exits with a non-zero code on failure. Full code: [references/test-runner.md](references/test-runner.md).

```bash
godot --headless --path . --import
godot --headless --path . --script res://tests/run_tests.gd    # exit code 1 on any failure
```

Use an addon when tests need scenes, frames, signals or mocking:

| Tool | CLI (after installing the addon in `res://addons/`) |
|---|---|
| GUT | `godot --headless --path . -s addons/gut/gut_cmdln.gd -gdir=res://tests -gexit` |
| gdUnit4 | `addons/gdUnit4/runtest.sh -a res://tests` (needs `GODOT_BIN` set to the Godot binary) |

Check the addon's README for the version matching your Godot release; both publish separate branches per minor
version. Quick parse check of a single script: `godot --headless --path . --check-only --script res://file.gd`.
It can exit 0 even when the script has a parse error (seen on 4.8), so in CI grep its output for `Parse Error`.

### 5. GitHub Actions

A complete workflow (download pinned Godot + templates, cache them, import, test, export Linux/Windows/Web,
upload artifacts, optional GitHub Pages deploy) is in [references/github-actions.md](references/github-actions.md).
Copy it to `.github/workflows/build.yml` and set `GODOT_VERSION` to the project's exact version.

### 6. Release checklist per platform

- **Windows**: set icon and product info in the preset; on 4.4 exporting from Linux/macOS needs `rcedit` (and Wine)
  configured in Editor Settings for the icon, otherwise the build works with the default icon. 4.5+ needs no rcedit.
  Unsigned builds trigger SmartScreen warnings.
- **macOS**: notarization requires an Apple Developer account; unsigned apps must be opened with right-click > Open.
- **Linux**: ship the `.x86_64` with the `.pck` (or embed it); mark it executable in archives (`chmod +x`).
- **Android**: set `GODOT_ANDROID_KEYSTORE_RELEASE_PATH`, `GODOT_ANDROID_KEYSTORE_RELEASE_USER`,
  `GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD` in CI instead of committing credentials.
- **All**: bump `application/config/version` in Project Settings and read it in-game with
  `ProjectSettings.get_setting("application/config/version")` for bug reports.

### Scripts in this skill

- `scripts/serve_web.py` - serves a web export on localhost with COOP/COEP headers (or without, via
  `--no-isolation`), correct MIME types and no caching; `--check` verifies the folder has the html, wasm, pck and
  js files. Usage: `python3 scripts/serve_web.py build/web [--port 8060] [--no-isolation] [--check]`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| "No export template found at the expected path" | Templates missing or wrong version folder | Install templates for the exact version (`4.4.1.stable`) |
| CI export missing classes / "Identifier not declared" | No `.godot/` cache on a fresh clone | Run `--headless --import` first |
| Export written to an unexpected folder | Output path is relative to project.godot | Use paths relative to the project, or absolute paths |
| Web: "SharedArrayBuffer is not defined" / cross-origin isolation error | Threaded build served without COOP/COEP | Single-threaded export, set headers, or PWA isolation option |
| Web: black screen or 404 for `.wasm`/`.pck` | Renamed files, missing upload, or `file://` | Upload the whole folder, keep names, use a web server |
| Web: very long load | Uncompressed `.wasm` | Enable gzip/brotli on the host |
| Game works in editor, crashes in export | Files loaded by built string paths were excluded from the export | Use `preload`, or add the folders to the include filter |
| Tests pass locally, fail in CI | Autoload/global class not available or different Godot version | Pin the version; run `--import`; avoid autoload globals in the minimal runner |
| Keystore passwords leaked in git | Committed `.godot/export_credentials.cfg` | Remove from history, rotate keys, use CI secrets |

## Done when

- [ ] `export_presets.cfg` is committed; credentials are not.
- [ ] Each target exports from the command line with `--headless` on a clean clone after `--import`.
- [ ] Web build runs from `serve_web.py` (and with `--no-isolation` if it will be hosted without headers).
- [ ] Tests run headless and the command exits non-zero on failure.
- [ ] CI pins the exact Godot version and uploads the builds as artifacts.
