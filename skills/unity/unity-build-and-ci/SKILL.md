---
name: unity-build-and-ci
description: Makes Unity builds reproducible from the command line and CI - Build Profiles in Unity 6, batchmode builds with -executeMethod, IL2CPP vs Mono, managed stripping and link.xml, GitHub Actions with GameCI, and build-size reduction using the Editor log build report. Use when "build from command line", "set up CI for Unity", "GitHub Actions Unity build", "IL2CPP build crashes but Mono works", "type stripped / missing method in build", "reduce build size", or "build profiles".
---

# Unity build and CI

A build is reproducible when one command, with no human clicking in the editor, produces the same player and fails
loudly on any error. Achieve that with a static build method in an Editor script, invoked in batchmode with an
explicit target or Build Profile, wrapped in a CI job that caches `Library/` and archives the Editor log.

## Check first

- Written for **Unity 6 (6000.x)**: Build Profiles (File > Build Profiles) replace the Build Settings window.
  On **2022.3 LTS** there are no Build Profiles: use `-buildTarget` and `BuildPlayerOptions` only (step 2a).
- Read `ProjectSettings/ProjectVersion.txt` (exact editor version, needed by CI) and list
  `Assets/Settings/Build Profiles/*.asset` (or wherever the team saved profiles).
- Which platforms ship? IL2CPP builds can generally only be made on the matching host OS (Windows IL2CPP on Windows,
  iOS/macOS on macOS); Linux CI runners cover Android, WebGL, Linux and Windows-Mono.
- Licence for CI: GameCI needs `UNITY_LICENSE` (Personal: contents of a manually activated `.ulf`) or serial,
  plus `UNITY_EMAIL` and `UNITY_PASSWORD` as repository secrets. Never commit them.
- Editor log location: Unity 6.5+ writes `<project>/Logs/Editor.log`; earlier versions write the per-user log
  (Windows `%LOCALAPPDATA%\Unity\Editor\Editor.log`, macOS `~/Library/Logs/Unity/Editor.log`, Linux
  `~/.config/unity3d/Editor.log`). In batchmode always pass `-logFile <path>` so the location is explicit.

## Playbook

### 1. Build Profiles (Unity 6)

- Create one profile per shipping configuration (`Windows-Release`, `Windows-Dev`, `Android-Release`, `WebGL`) in
  File > Build Profiles. A profile can override the scene list, scripting defines, and selected Player Settings.
- Save profiles as assets in a committed folder (for example `Assets/Settings/Build Profiles/`) so CI can use them.
- Platform settings that profiles don't override still live in Player Settings - keep those committed too
  (`ProjectSettings/ProjectSettings.asset`).

### 2. The build script

`Assets/Editor/CiBuild.cs` (any folder named `Editor`, or an Editor-only asmdef):

```csharp
using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Profile;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class CiBuild
{
    // 2a. Plain target build (Unity 6 and 2022.3)
    // Unity -batchmode -quit -projectPath . -buildTarget StandaloneWindows64 \
    //       -executeMethod CiBuild.BuildWindows -outputPath Builds/Win/Game.exe -logFile build.log
    public static void BuildWindows() => BuildForTarget(BuildTarget.StandaloneWindows64, "Builds/Windows/Game.exe");

    // GameCI passes -buildTarget <name> and -customBuildPath <path>
    public static void BuildFromGameCI()
    {
        string name = Arg("-buildTarget") ?? throw new ArgumentException("-buildTarget is required");
        var target = (BuildTarget)Enum.Parse(typeof(BuildTarget), name);
        BuildForTarget(target, $"build/{name}/{name}"); // fallback only; GameCI always passes -customBuildPath
    }

    public static void BuildForTarget(BuildTarget target, string defaultPath)
    {
        var options = new BuildPlayerOptions
        {
            scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray(),
            locationPathName = Arg("-outputPath") ?? Arg("-customBuildPath") ?? defaultPath,
            target = target,
            targetGroup = BuildPipeline.GetBuildTargetGroup(target),
            options = HasArg("-development") ? BuildOptions.Development : BuildOptions.None,
        };
        Report(BuildPipeline.BuildPlayer(options));
    }

    // 2b. Build Profile build (Unity 6 only; on 2022.3 delete this method and the UnityEditor.Build.Profile using)
    // Unity -batchmode -quit -projectPath . -activeBuildProfile "Assets/Settings/Build Profiles/Windows-Release.asset" \
    //       -executeMethod CiBuild.BuildWithProfile -profile "Assets/Settings/Build Profiles/Windows-Release.asset" \
    //       -outputPath Builds/Win/Game.exe -logFile build.log
    public static void BuildWithProfile()
    {
        string profilePath = Arg("-profile") ?? throw new ArgumentException("-profile <asset path> is required");
        var profile = AssetDatabase.LoadAssetAtPath<BuildProfile>(profilePath)
                      ?? throw new ArgumentException("No BuildProfile at " + profilePath);
        var options = new BuildPlayerWithProfileOptions
        {
            buildProfile = profile,
            locationPathName = Arg("-outputPath") ?? throw new ArgumentException("-outputPath is required"),
            options = BuildOptions.None,
        };
        Report(BuildPipeline.BuildPlayer(options));
    }

    private static void Report(BuildReport report)
    {
        BuildSummary s = report.summary;
        Debug.Log($"[CiBuild] {s.result} | {s.platform} | {s.totalSize / (1024f * 1024f):F1} MB | " +
                  $"{s.totalTime.TotalSeconds:F0}s | errors {s.totalErrors} warnings {s.totalWarnings} | {s.outputPath}");
        if (s.result != BuildResult.Succeeded)
            EditorApplication.Exit(1);   // non-zero exit code so CI fails
    }

    private static string Arg(string name)
    {
        string[] args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, name);
        return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
    }

    private static bool HasArg(string name) => Environment.GetCommandLineArgs().Contains(name);
}
```

- Pass `-buildTarget` or `-activeBuildProfile` on the command line as well; switching platform from inside the
  script is unreliable in batchmode, and one Unity process builds one target.
- An exception thrown from an `-executeMethod` method also makes Unity exit with a non-zero code; `Exit(1)` covers a
  failed build that did not throw.
- `-customBuildPath` is the argument GameCI passes, so the same method works locally and on GameCI.
- To build Addressables first, call the content build at the start of the method or as a separate
  `-executeMethod` run (unity-addressables skill).
- Without a custom script, Unity 6 can also build directly: `-activeBuildProfile <path> -build <outputPath>`.

### 3. IL2CPP vs Mono

| | Mono | IL2CPP |
|---|---|---|
| Build time | Fast | Much slower (C++ compile) |
| Runtime speed | Good | Faster CPU code, smaller memory |
| Required for | - | iOS, consoles, WebGL; Google Play 64-bit (ARM64) |
| Code stripping | Optional | Always on (at least Minimal) |
| Reflection / generics surprises | Rare | Stripped types, missing AOT generic instantiations |

Default: Mono for development desktop builds, IL2CPP for release and for any platform that requires it.
Set in Player Settings > Other Settings > Scripting Backend, or in a build script:
`PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone, ScriptingImplementation.IL2CPP);`
(`NamedBuildTarget` is in `UnityEditor.Build`).

### 4. Managed stripping and link.xml

Player Settings > Managed Stripping Level: Minimal / Low / Medium / High. Starting value: **Low** for IL2CPP, raise
to Medium/High only with a full test pass, because stripping removes code reached only by reflection
(JSON serializers, dependency injection, `Type.GetType("Name")`, `AddComponent(string)`).

Keep what reflection needs with `Assets/link.xml` (any folder under Assets works):

```xml
<linker>
  <!-- Keep everything in our save data assembly (types are created by a JSON serializer) -->
  <assembly fullname="MyGame.SaveData" preserve="all"/>
  <!-- Keep one type and all its members -->
  <assembly fullname="MyGame.Runtime">
    <type fullname="MyGame.Net.ServerMessage" preserve="all"/>
  </assembly>
</linker>
```

Or in code, mark a type or member with `[UnityEngine.Scripting.Preserve]`. Symptoms of over-stripping only show in
player builds: `MissingMethodException`, `ExecutionEngineException: Attempting to call method ... for which no
ahead of time (AOT) code was generated`, or a serializer returning default values.

### 5. GitHub Actions with GameCI

`.github/workflows/build.yml` (starting point; matrix values are samples):

```yaml
name: Build
on:
  push:
    branches: [main]
  pull_request:

jobs:
  build:
    name: Build ${{ matrix.targetPlatform }}
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        targetPlatform: [StandaloneLinux64, StandaloneWindows64, WebGL, Android]
    steps:
      - uses: actions/checkout@v4
        with:
          lfs: true

      - uses: actions/cache@v4
        with:
          path: Library
          key: Library-${{ matrix.targetPlatform }}-${{ hashFiles('Assets/**', 'Packages/**', 'ProjectSettings/**') }}
          restore-keys: |
            Library-${{ matrix.targetPlatform }}-

      - uses: game-ci/unity-builder@v4
        env:
          UNITY_LICENSE: ${{ secrets.UNITY_LICENSE }}
          UNITY_EMAIL: ${{ secrets.UNITY_EMAIL }}
          UNITY_PASSWORD: ${{ secrets.UNITY_PASSWORD }}
        with:
          targetPlatform: ${{ matrix.targetPlatform }}
          # unityVersion defaults to "auto" (reads ProjectSettings/ProjectVersion.txt)
          buildMethod: CiBuild.BuildFromGameCI   # optional; omit to use GameCI's default build

      - uses: actions/upload-artifact@v4
        with:
          name: Build-${{ matrix.targetPlatform }}
          path: build/${{ matrix.targetPlatform }}
```

- `buildMethod` points at `CiBuild.BuildFromGameCI` from step 2, which reads GameCI's `-buildTarget` and
  `-customBuildPath`. The class must be in an Editor folder or Editor asmdef.
- Run tests before building with `game-ci/unity-test-runner@v4` in a separate job (`testMode: all`).
- Windows IL2CPP and iOS need `windows-latest` / `macos-latest` runners (or self-hosted); check GameCI docs for
  the runner requirements of each platform before adding it to the matrix.
- Use LFS for large binaries and enable LFS caching, or checkout dominates the job time.
- Ubuntu runners have limited disk; big projects may need to free disk space at the start of the job.

### 6. Build size reduction

Read the build report first: after every build, the Editor log contains "Uncompressed usage by category" and the
largest assets. Parse it with the shipped script:

```
python3 scripts/parse_build_log.py build.log                 # categories + top 20 assets
python3 scripts/parse_build_log.py build.log --top 50 --json
python3 scripts/parse_build_log.py build.log --max-mb 150    # CI gate: exit 1 if the build is larger
python3 scripts/parse_build_log.py --help
```

Give each build its own `-logFile`; the script reads the last build report but scans the whole file for errors.

Then fix the biggest category first:

| Category | Levers (most effective first) |
|---|---|
| Textures | Max Size per platform (2048 -> 1024 for most props), platform compression (ASTC on mobile, BC7/DXT on desktop), Crunch for downloads, remove unused alpha, sprite atlases |
| Meshes | Mesh Compression, disable Read/Write, strip unused vertex channels (Player Settings > Optimize Mesh Data) |
| Sounds | Vorbis/ADPCM, Force To Mono for SFX, lower sample rate (22050 Hz is enough for many SFX) |
| Shaders | Strip unused URP features in the URP asset, shader variant stripping, remove unused shaders from Always Included |
| Scripts / DLLs | IL2CPP with higher stripping level (step 4), remove unused packages |
| Resources folder | Everything in `Resources/` ships, used or not - move to direct references or Addressables |

Also: Player Settings > Strip Engine Code (IL2CPP) on, remove unused packages from `Packages/manifest.json`, and for
WebGL use Brotli compression and Code Optimization = Disk Size (LTO).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| CI job passes but no build produced | Build failed without non-zero exit | Check `report.summary.result`; `EditorApplication.Exit(1)` |
| "executeMethod class not found" | Script not in an Editor assembly, or compile error | Put in Editor folder/asmdef; read compile errors in the log |
| Builds the wrong platform | No `-buildTarget`/`-activeBuildProfile`; last-used platform loaded | Always pass it on the command line |
| `MissingMethodException` / AOT errors only in IL2CPP | Stripping removed reflected code | link.xml / `[Preserve]`, lower stripping level |
| Licence activation fails in CI | Secret missing, wrong licence type, special characters in password | Recreate secrets; follow GameCI activation docs |
| CI very slow | No Library cache, LFS not cached | Cache `Library/` per platform, cache LFS objects |
| Build much larger than expected | `Resources/` folders, uncompressed textures/audio, unused packages | Read build report; fix top category |
| Scene missing in player | Not in the profile's / build settings scene list | Add scene; check profile scene list override |

## Done when

- [ ] One command builds each shipping platform locally in batchmode, with `-logFile` set.
- [ ] A failed build (introduce a compile error to test) makes the command and the CI job fail.
- [ ] CI builds on push/PR, caches `Library/`, and uploads the player and the Editor log as artifacts.
- [ ] IL2CPP release build launches and passes a smoke test; stripping level and link.xml are committed.
- [ ] `parse_build_log.py` output is reviewed; the largest category has been addressed or accepted.
- [ ] No secrets or licence files are committed (search the repo for `.ulf` and `UNITY_PASSWORD` values).
