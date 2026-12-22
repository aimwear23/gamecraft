---
name: steam-release
description: Prepares a game for release on Steam - the Steamworks setup steps the developer does, depots and SteamPipe/SteamCMD upload scripts (app_build VDF), beta branches, store page asset sizes, review and Coming Soon timing, and achievements and Steam Cloud basics, leaving payment, uploads, publishing and pricing to the developer. Use when the user says "release on Steam", "Steamworks setup", "upload my build to Steam", "SteamCMD", "SteamPipe", "app_build vdf", "Steam beta branch", "Steam store page images", "Steam achievements" or "Steam Cloud saves".
---

# Steam release

Shipping on Steam is mostly paperwork with deadlines plus one repeatable upload script. The agent's part is to prepare
everything that can be prepared in the project: build output folders, SteamPipe VDF files, an upload script, store page
text and an asset checklist, achievement and cloud settings in code. The developer does every step in the Steamworks
partner site or that sends anything to Valve (payment, tax and identity forms, uploads, review submissions, pricing,
pressing release), because those steps commit their account and money.

## Check first

- Has the developer already joined the Steamworks partner programme and paid the app fee for this game? If not, the
  timeline in step 1 starts there and nothing can be uploaded yet. Ask; do not assume.
- App ID and depot IDs: shown in the Steamworks site under the app. Ask the developer to read them out; never guess.
- Engine and how it builds for each platform (Windows/macOS/Linux, plus Steam Deck checks). Builds must already run
  outside the editor.
- Whether the Steamworks SDK is integrated (achievements, cloud, overlay need it). Engine plugins exist for Godot,
  Unity and Unreal; check the plugin's own docs for its version.
- Steam's rules, fees and asset sizes change. Facts below were checked against the Steamworks documentation in December
  2026. Before each step, tell the developer to re-check the current Steamworks documentation page for that topic and
  follow it where it differs from this skill.

## Playbook

### 1. Timeline the developer must plan around

| When | Developer does | Notes (check current docs) |
|---|---|---|
| As early as possible | Join Steamworks, complete identity, tax and bank forms, pay the Steam Direct fee for the app | Fee was 100 USD per app; for first titles there was a 30-day wait between paying and being able to release |
| 2+ weeks before "Coming Soon" | Fill store page, upload required assets, submit store page for review | Store page review took about 3-5 business days; submit at least 7 days before you want it public |
| At least 2 weeks before launch | Store page public as Coming Soon | Required minimum before release; wishlists build here |
| 1-2 weeks before launch | Upload release build, set launch options, submit build for review | Build review can only be submitted after the store page; allow several days |
| Launch day | Press Release in Steamworks | Developer only |

The agent can write a dated checklist from this table with the developer's target date, and flag if the date is
already too close.

### 2. Steamworks setup the developer does (agent prepares the values)

In the Steamworks app admin (developer actions):
- Installation: launch options per OS (executable path relative to the depot root, arguments), install folder name.
- Depots: usually one depot per OS (for example Windows, macOS, Linux) and optional shared-content depots. Note each
  depot ID.
- Redistributables (for example a Visual C++ runtime) if the build needs them.
- Steam Cloud, achievements, stats (steps 6 and 7).
- After changing app admin settings, they must be **published** in Steamworks (the Publish tab) or they do not take
  effect.

The agent prepares a `steam/README.md` in the project listing the exact values to enter: executable names per OS,
launch arguments, which folder maps to which depot.

### 3. SteamPipe scripts

Keep upload scripts in the project, without credentials:

```
steam/
  scripts/app_build_<APPID>.vdf
  content/windows/     <- build output copied here
  content/linux/
  content/macos/
  output/              <- SteamPipe logs and cache (git-ignored)
```

`steam/scripts/app_build_<APPID>.vdf` (replace IDs with the developer's real ones):

```vdf
"AppBuild"
{
    "AppID"       "<APPID>"
    "Desc"        "v0.9.3 release candidate"
    "ContentRoot" "../content/"
    "BuildOutput" "../output/"
    "Preview"     "0"
    "SetLive"     ""
    "Depots"
    {
        "<WINDOWS_DEPOT_ID>"
        {
            "FileMapping"
            {
                "LocalPath" "windows/*"
                "DepotPath" "."
                "recursive" "1"
            }
            "FileExclusion" "*.pdb"
        }
        "<LINUX_DEPOT_ID>"
        {
            "FileMapping"
            {
                "LocalPath" "linux/*"
                "DepotPath" "."
                "recursive" "1"
            }
        }
    }
}
```

- `Preview "1"` makes a dry run that builds manifests without uploading; use it to check mappings.
- `SetLive` can name a non-default branch (for example `"beta"`) to make the build live there after upload. The
  default branch cannot be set live from the script; the developer does that on the Builds page.
- Put `Desc` from the version number so builds are identifiable later.

Upload command (the developer runs it; SteamCMD asks for their password and Steam Guard code interactively):

```
steamcmd +login <build_account_name> +run_app_build "$(pwd)/steam/scripts/app_build_<APPID>.vdf" +quit
```

- Suggest a dedicated Steam account for builds with only the permissions needed for uploading, and never commit
  passwords, Steam Guard codes or `config.vdf` files to the repository.
- Check `steam/output/` logs after the upload. The new build appears on the app's Builds page in Steamworks, where the
  developer can set it live on a branch.
- For CI uploads, the developer must decide how to handle credentials; the agent should not store them.

### 4. Branches

- `default` is what players get. Keep it on the last good release.
- A `beta` branch (optionally password-protected) for testers. Players opt in from the game's properties in their
  Steam library.
- Upload every build to a non-default branch first, test it from a clean install via Steam on each OS, then the
  developer sets it live on `default`.
- Keep a note of which build ID is on which branch in the changelog; rolling back is setting an older build live.

### 5. Store page and assets

Asset sizes (from the Steamworks store assets documentation, re-check before making art):

| Asset | Size (px) |
|---|---|
| Header capsule | 920 x 430 |
| Small capsule | 462 x 174 |
| Main capsule | 1232 x 706 |
| Vertical capsule | 748 x 896 |
| Page background (optional) | 1438 x 810 |
| Screenshots | at least 1920 x 1080, 16:9 |
| Library capsule | 600 x 900 |
| Library header | 920 x 430 |
| Library hero | 3840 x 1240 (PNG) |
| Library logo | 1280 wide and/or 720 tall (PNG, transparent) |
| Shortcut icon | 256 x 256 (.ico or .png) |
| App icon | 184 x 184 (.jpg) |

Steam changed several sizes in 2024 and rejected old ones, which is why re-checking matters.

Content rules that commonly cause rejections: capsule art must show the game's logo/name and not be cluttered with
review quotes, awards or discount text; screenshots must show actual gameplay. Read the current asset rules page.

Text the agent can draft for the developer to paste and approve: short description, long description with gameplay
sections, feature list, system requirements (measured on real hardware, not guessed), supported languages, controller
support, and content survey answers drafted from what the developer tells you. Pricing, release date and discounts
are the developer's choices.

Trailer: lead with gameplay in the first seconds; check the current trailer guidelines in Steamworks for formats.

### 6. Achievements and stats

- The developer defines achievements in Steamworks (Stats & Achievements): API name (for example `ACH_FIRST_BOSS`),
  display name, description, hidden flag, achieved and unachieved icons. Then publishes the change.
- In code, through the SDK or the engine plugin: initialise Steam at startup (fail gracefully when Steam is not
  running in dev builds), call the unlock with the API name, then store stats so it is saved:

```text
SteamAPI_Init() at startup; SteamAPI_RunCallbacks() every frame (or the plugin's equivalent)
SteamUserStats()->SetAchievement("ACH_FIRST_BOSS");
SteamUserStats()->StoreStats();
```

- Keep API names in one constants file mapped to game events; never unlock from many scattered places.
- Test with a development account; clearing achievements for testing is done from the SDK or Steamworks tools.

### 7. Steam Cloud

Two options:
- **Auto-Cloud** (no code): the developer sets root paths in Steamworks (for example the save folder under the user's
  app data with a filename pattern), a byte quota and file count. Saves must be written to that exact folder on every
  OS. Good for most games.
- **Steam Cloud API** (ISteamRemoteStorage): the game reads and writes cloud files itself. Use only if saves need
  custom handling.

Either way: keep saves small, write them atomically (temp file then rename), include a version number, and handle a
conflict dialog from Steam by keeping the format forward-compatible. Load `save-systems` for the save format itself.

### 8. Before submitting the build for review (developer submits)

- [ ] Clean install through Steam from the target branch launches on each supported OS (and on Steam Deck if claimed).
- [ ] The game runs without the developer's machine-specific paths or tools; no debug menus or test keys in release.
- [ ] Achievements unlock and show in the overlay; cloud saves sync between two machines.
- [ ] Store page text, assets, system requirements and content survey match the build.
- [ ] Stop and ask the developer to submit the build for review in Steamworks; releasing, pricing and discounts stay
      their actions.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Upload succeeds but players get an old build | Build not set live on `default` | Developer sets it live on the Builds page |
| Game fails to launch from Steam | Launch option path does not match the depot layout | Match the executable path to `DepotPath`; re-publish app admin |
| Settings changes have no effect | App admin changes not published | Publish in Steamworks after edits |
| Store assets rejected | Old 2024-era sizes or text-heavy capsules | Current sizes table and asset rules |
| Achievements never appear | Missing `StoreStats`, Steam not initialised, or names mismatched | Init at startup, store after setting, constants file for names |
| Cloud saves do not sync | Auto-Cloud root path differs from where the game writes | Make save path match the configured root on each OS |
| Release date slips | Fee wait, Coming Soon minimum, reviews not planned | Dated checklist from step 1 started early |
| Credentials leaked in the repo | SteamCMD config or passwords committed | Git-ignore `steam/output` and config files; never store passwords |

## Done when

- [ ] A dated release checklist exists, built from the current Steamworks timeline and the developer's target date.
- [ ] `steam/scripts/app_build_<APPID>.vdf` maps each OS build to its depot, and a `Preview "1"` dry run is ready for
      the developer to try.
- [ ] Upload command and branch workflow are documented; no credentials are in the repository.
- [ ] Store text is drafted and the asset list with current sizes is checked against the current Steamworks pages.
- [ ] Achievements (if any) and Steam Cloud are wired and tested on a development account.
- [ ] Every Steamworks action (fee, forms, uploads, review submissions, pricing, release) is listed as the developer's.
