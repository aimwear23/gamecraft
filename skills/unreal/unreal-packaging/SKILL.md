---
name: unreal-packaging
description: Package, cook and ship Unreal Engine 5 projects reliably - BuildCookRun via RunUAT, pak and IoStore containers, Shipping configuration, platform SDK checks, build size reduction, patching basics and CI automation, plus reading cook logs. Use when someone says "package my Unreal game", "cook failed / packaging failed", "works in editor but not in packaged build", "missing assets in build", "RunUAT command line", "reduce Unreal build size", "set up CI for Unreal", or "make a Shipping build for Steam".
---

# Unreal packaging

Packaging is four stages - **build** (compile the game executable), **cook** (convert assets to the platform format,
only those reachable from what you list), **stage** (lay out files, pack them into pak/IoStore containers) and
**archive** (copy the final build out). Every packaging failure belongs to one stage, and the log says which.
Run it from the command line with `RunUAT BuildCookRun` so it is reproducible, scriptable and identical on CI.

## Check first

- Written for **Unreal Engine 5.5+**, checked against 5.6. Flags below exist since 5.0; IoStore is on by default.
  On 4.27 drop `-iostore` unless the project enabled it.
- Engine location and kind: launcher-installed (Epic Games Launcher) or source-built. Dedicated server targets,
  `bUseLoggingInShipping` and custom build environments need a **source-built engine**.
- Target files in `Source/*.Target.cs`: `<Game>.Target.cs` (Game), `<Game>Editor.Target.cs`, and
  `<Game>Server.Target.cs` / `<Game>Client.Target.cs` if they exist. Blueprint-only projects have none - they
  package with the engine's prebuilt executable.
- Platform SDKs: run `RunUAT Turnkey -command=VerifySdk -platform=Win64` (or Android, Linux, Mac...). Windows needs
  Visual Studio 2022 with the *Game development with C++* workload and a Windows SDK; Android needs Android
  Studio plus the NDK/SDK versions the engine version lists in its Android setup docs; Mac and iOS builds need Xcode
  on a Mac; Linux from Windows needs Epic's cross-compile toolchain matching the engine version. Console SDKs come
  from the platform holder under NDA.
- *Project Settings > Packaging*: build configuration, maps list, "Use Io Store", "For Distribution", compression.
  `Config/DefaultGame.ini` `[/Script/UnrealEd.ProjectPackagingSettings]` holds the same values.

## Playbook

### 1. Make sure the right content gets cooked

The cooker starts from: maps in *List of maps to include in a packaged build* (all maps if empty - slow and large),
the startup/default maps, *Additional Asset Directories to Cook*, Primary Assets registered in *Asset Manager*
settings, and anything those reference. Assets loaded only by **string path** at runtime (`LoadObject(TEXT("/Game/..."))`,
`FSoftObjectPath` built from text, DataTable rows of strings) are invisible to the cooker.

- List every shipping map explicitly.
- Put dynamically loaded content in a Primary Asset Type (Asset Manager) or an *Additional Asset Directory to Cook*.
- Put test/dev content under a folder in *Directories to never cook* (e.g. `/Game/Developers`, `/Game/Test`).

### 2. Build the command line

```bat
"C:\Program Files\Epic Games\UE_5.6\Engine\Build\BatchFiles\RunUAT.bat" BuildCookRun ^
  -project="D:\Projects\MyGame\MyGame.uproject" ^
  -noP4 -utf8output -unattended ^
  -platform=Win64 -clientconfig=Shipping ^
  -build -cook -stage -pak -iostore -compressed -prereqs ^
  -archive -archivedirectory="D:\Builds\MyGame\Win64-Shipping"
```

| Flag | Meaning |
|---|---|
| `-build` | Compile the game target (omit for Blueprint-only projects to save time; harmless otherwise) |
| `-cook` / `-skipcook` | Cook content / reuse last cook |
| `-iterate` (with `-cook`) | Iterative cook: only changed packages (fast local builds; do a full cook for releases) |
| `-stage -pak -iostore` | Stage files, pack them, use IoStore containers (`.utoc`/`.ucas` + small `.pak`) |
| `-compressed` | Compress packages (Oodle by default) - smaller download, slight load cost |
| `-prereqs` | Include the VC++ redistributable installer |
| `-clientconfig=` | `Development` (testing, console and logs) or `Shipping` (release) |
| `-distribution` | Store/distribution build (needed for some platforms, e.g. iOS App Store signing) |
| `-map=MapA+MapB` | Cook only these maps (overrides the list) |
| `-server -serverplatform=Linux -serverconfig=Shipping -noclient` | Dedicated server package (source engine) |
| `-clean` | Rebuild and recook from scratch |
| `-archive -archivedirectory=` | Copy the final build to this folder |

Script: `scripts/buildcookrun.py` writes this command for you (Windows `.bat` or Linux/macOS `.sh` quoting),
without running anything:

```
python3 scripts/buildcookrun.py --engine "C:/Program Files/Epic Games/UE_5.6" --project D:/Projects/MyGame/MyGame.uproject \
    --platform Win64 --config Shipping --archive D:/Builds/MyGame --shell bat
```

On Linux/macOS the runner is `Engine/Build/BatchFiles/RunUAT.sh`.

### 3. Development build first, Shipping second

Package **Development** first: it keeps logs, `stat` commands and the console, so failures are diagnosable. Run it
with `-log` to open a log window. Only then make **Shipping**:

- Shipping strips logs, console, stats, cheat managers and `ensure` messages. Code that only "works" because of a
  side effect in `UE_LOG` arguments or a `check()` expression will behave differently (`check` is compiled out).
- `Exec` functions and the console are gone; do not rely on them for game features.
- If Shipping needs logs (live service diagnostics), set in the game `Target.cs`:
  `bUseLoggingInShipping = true;` plus `BuildEnvironment = TargetBuildEnvironment.Unique;` - source engine only.

### 4. Read failures by stage

The packaging log is in `Engine/Programs/AutomationTool/Saved/Logs/` (`Log.txt` plus per-step logs
for UBT and the cook). The editor's *Output Log* shows the same output. Search for the **first** `Error:` - later errors
are usually consequences.

Script: `scripts/uat_log_scan.py` summarises a UAT/cook log, groups errors by stage and prints known causes:

```
python3 scripts/uat_log_scan.py path/to/Log.txt --max 20
```

| Stage | Typical message | Usual cause |
|---|---|---|
| Build | `error C2065`, `unresolved external symbol`, `Unable to build while Live Coding is active` | Code error, missing `.Build.cs` module, editor open with Live Coding |
| Build | Editor-only module linked into game | Module `Type` in `.uproject`/`.uplugin` is `Editor` but used at runtime, or missing `#if WITH_EDITOR` |
| Cook | `LogCook: Error: ... Blueprint ... compile` | A Blueprint fails to compile; open and compile it in the editor (right-click a folder > *Validate Assets* finds them) |
| Cook | `Unable to find package` / `Missing import` | Reference to deleted or moved asset; fix up redirectors (*right-click folder > Update Redirector References*) |
| Stage | `Missing receipt` / file not found | Build stage skipped or failed for that config/platform |
| Runtime | Works in editor, asset missing in build | Loaded by string path, not cooked (step 1) |
| Runtime | Plugin "failed to load because module could not be found" | Plugin not enabled for the target platform or module type wrong |

### 5. Reduce size

In order of usual payoff:
1. Cook only shipping maps; never-cook dev folders; remove starter content and unused plugins (each enabled
   plugin may bring content and modules).
2. Check what is large: *Tools > Audit > Asset Audit* on the cooked platform, and *Size Map* on maps and big
   Blueprints. Hard references from always-loaded classes drag content in.
3. Textures: set max texture size per platform via *Device Profiles* / texture LOD groups; use proper compression
   settings (no `UserInterface2D` on world textures, no uncompressed `VectorDisplacementmap` unless needed).
4. Audio: lower compression quality on long music/ambience; stream long files.
5. `-compressed` with Oodle (*Packaging > Package Compression Format* `Oodle`, level `Optimal2` or higher for
   distribution builds, at the cost of longer packaging).
6. Shader permutations: disable unused rendering features in *Project Settings > Rendering* (e.g. forward shading
   variants, unused shading models) and enable *Share Material Shader Code*.
7. Split into chunks with *Primary Asset Labels* when a platform supports install-on-demand or DLC.

### 6. Patching and DLC basics

- First release: add `-createreleaseversion=1.0.0`. This saves the asset registry and pak info under
  `Releases/1.0.0/<Platform>/`. Commit or archive that folder - you need it for every later patch.
- Patch: `-basedonreleaseversion=1.0.0 -generatepatch` produces only changed content. Steam and most stores diff
  builds themselves, so many PC games skip UE patch paks and simply upload full builds.
- Encryption/signing of paks: *Project Settings > Crypto*. Keep keys out of public repos.

### 7. CI

- Use a dedicated build machine/agent with the same engine version and SDKs as developers. A launcher engine can be
  installed on CI, but source engines (or an *Installed Build* made from source with BuildGraph) are more common.
- Share the Derived Data Cache (Zen or shared DDC path in `DefaultEngine.ini`) or every CI cook recompiles all
  shaders. Shader compile time dominates first cooks.
- Run the same `BuildCookRun` line as locally, add `-unattended -nop4 -utf8output`, and treat a non-zero exit code
  as failure. Archive the `archivedirectory` output and the AutomationTool logs as build artefacts.
- Do a full (non-iterative) cook for release candidates; iterative for per-commit checks.
- For many targets/platforms, describe the pipeline in BuildGraph XML (`RunUAT BuildGraph -script=...`) instead of
  chaining shell commands.

### 8. Smoke-test the package

Launch the archived build on a clean machine (or VM) without the engine installed: does it start, load every
shipping map, save and load, and show no missing-material checkerboards? Packaged Development builds write logs
under `<Archive>/<Project>/Saved/Logs`; if that folder is not writable they go to
`%LOCALAPPDATA%\<Project>\Saved\Logs` on Windows.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| "Unable to build while Live Coding is active" | Editor open with Live Coding | Close editor or disable Live Coding before CLI build |
| Packaged game shows checkerboard / missing meshes | Assets loaded by string path not cooked | Asset Manager primary types or Additional Directories to Cook |
| Build is several GB larger than expected | All maps cooked, dev content, unused plugins | Explicit map list, never-cook folders, disable plugins |
| First CI cook takes hours | No shared DDC, shaders recompiled | Shared/Zen DDC on CI |
| Shipping crashes where Development works | Code relying on `check()` side effects or logging | Move side effects out of macros; test Shipping before release |
| Dedicated server target missing | Launcher engine | Use a source-built engine |
| Android package fails at SDK step | Wrong NDK/SDK version for engine | `Turnkey -command=VerifySdk -platform=Android`, install listed versions |
| Patch generation fails | `Releases/<version>` folder lost | Archive release metadata for every shipped version |

## Done when

- [ ] Packaging runs from one documented `RunUAT BuildCookRun` command (or `buildcookrun.py` output) without the editor open.
- [ ] Development and Shipping packages both build; `uat_log_scan.py` reports no errors.
- [ ] Every shipping map and dynamically loaded asset is included; the package was smoke-tested on a machine without the engine.
- [ ] Build size was checked against the previous build and large items were reviewed.
- [ ] For releases: release version metadata archived; CI artefacts include logs.
