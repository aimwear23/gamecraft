---
name: unity-addressables
description: Loads and unloads Unity content with Addressables without leaks - group layout, keys and labels, AssetReference fields, every load paired with a release, instantiating and releasing instances, remote catalogs and content updates, and build steps for CI. Use when "replace Resources.Load", "memory keeps growing", "assets never unload", "download content from CDN", "DLC / live content update", "Addressables build fails in CI", or "InvalidKeyException".
---

# Unity Addressables

Addressables load assets by key and keep a reference count per asset bundle. Memory is only freed when every handle
that loaded something has been released. The whole discipline is one rule: **whoever loads owns the handle and
must release it exactly once**; everything else (groups, labels, remote catalogs) is configuration.

## Check first

- Written for **Addressables 2.x on Unity 6** (`com.unity.addressables` in `Packages/manifest.json`). Newer Unity
  6 releases may offer a later major version; the load/release APIs shown here are long-standing, but read the
  package changelog before a major upgrade. 2022.3 LTS uses 1.21+: same APIs, but play mode scripts differ (step 7).
- Is Addressables initialized in the project? Look for `Assets/AddressableAssetsData/AddressableAssetSettings.asset`.
- Inventory existing `Resources/` folders and `Resources.Load` calls (they bypass Addressables and duplicate assets
  that are also addressable).
- Where will content be hosted? Local only (shipped with the build) or remote (CDN)? Remote changes the profile and
  catalog settings.
- Run the shipped scanner (bottom of the playbook) to find loads with no visible release before changing code.

## Playbook

### 1. Group layout

Starting layout (adjust to the game's real loading units):

| Group | Contents | Bundle Mode | Why |
|---|---|---|---|
| `Shared_UI` | Fonts, common sprites, UI prefabs | Pack Together | Always loaded together |
| `Level_<Name>` | One group per level/scene and its unique assets | Pack Together | Load and unload as a unit |
| `Characters` | Character prefabs, each with its own textures | Pack Separately | Load only the characters in use |
| `Audio_Music` | Music tracks | Pack Separately | Large, one at a time |
| `Remote_<Season>` | Downloadable content | Pack Together By Label | Fetched later from the CDN |

- An asset bundle unloads only when **every** asset loaded from it is released. Huge "pack everything together"
  groups keep memory pinned; one-asset-per-bundle groups bloat the catalog and request count. Group by what loads
  and unloads together.
- Run **Window > Asset Management > Addressables > Analyze** with "Check Duplicate Bundle Dependencies" and fix
  duplicates (a texture used by two groups gets copied into both unless it is addressable itself).

### 2. Keys: addresses, labels, AssetReference

- **AssetReference fields** are the default: drag-and-drop in the Inspector, survive renames, typed variants.

```csharp
[SerializeField] private AssetReferenceGameObject enemyPrefab;
[SerializeField] private AssetReferenceT<AudioClip> music;
[SerializeField] private AssetReferenceSprite icon;
```

- **String addresses** for data-driven content (item IDs in a table). Keep them in one place (constants or the
  data asset), never typed inline in many scripts.
- **Labels** for sets (`enemies_forest`, `preload`, `season2`).

### 3. Load and release: the owner pattern

```csharp
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;

public class MusicPlayer : MonoBehaviour
{
    [SerializeField] private AssetReferenceT<AudioClip> track;
    [SerializeField] private AudioSource source;

    private AsyncOperationHandle<AudioClip> handle;

    private async void Start()
    {
        handle = Addressables.LoadAssetAsync<AudioClip>(track);
        await handle.Task;                       // or: handle.Completed += OnLoaded;
        if (this == null) return;                // destroyed while loading; OnDestroy already released
        if (handle.Status != AsyncOperationStatus.Succeeded)
        {
            Debug.LogError($"Failed to load {track.RuntimeKey}: {handle.OperationException}");
            return;
        }
        source.clip = handle.Result;
        source.Play();
    }

    private void OnDestroy()
    {
        if (handle.IsValid()) Addressables.Release(handle); // exactly once, by the owner
    }
}
```

- Every `LoadAssetAsync` / `LoadAssetsAsync` / `LoadSceneAsync` / `DownloadDependenciesAsync` returns a handle that
  must be released. Store it in a field; a handle kept only in a local variable is a leak waiting to happen.
- `handle.IsValid()` guards against double release (releasing an already-released handle throws).
- Loading the same key twice gives two handles and a ref count of 2: release both.
- Don't release in the same frame you start using the result elsewhere; ownership must be clear. If several systems
  share an asset, give it one owner (a cache service) that hands out the loaded object and releases at the end.

### 4. Instantiating prefabs

```csharp
// usings for this and the following snippets: System.Collections.Generic, UnityEngine,
// UnityEngine.AddressableAssets, UnityEngine.ResourceManagement.AsyncOperations
private readonly List<GameObject> spawned = new();

public async Awaitable SpawnAsync(AssetReferenceGameObject prefab, Vector3 position)
{
    AsyncOperationHandle<GameObject> h = prefab.InstantiateAsync(position, Quaternion.identity);
    await h.Task;
    if (h.Status == AsyncOperationStatus.Succeeded) spawned.Add(h.Result);
}

public void DespawnAll()
{
    foreach (var go in spawned)
        if (go != null) Addressables.ReleaseInstance(go); // destroys the object AND drops the ref count
    spawned.Clear();
}
```

- `Destroy(go)` on an Addressables-instantiated object does not reliably decrement the ref count; use
  `Addressables.ReleaseInstance(go)` for objects created by `InstantiateAsync`.
- For many copies (bullets, enemies), load the prefab **once** with `LoadAssetAsync<GameObject>`, then use normal
  `Instantiate` / pooling, and release the single handle when the level ends. That is faster and simpler to
  track than one `InstantiateAsync` per bullet.

### 5. Loading by label

```csharp
private AsyncOperationHandle<IList<EnemyDefinition>> enemiesHandle;

public async Awaitable LoadForestEnemiesAsync()
{
    enemiesHandle = Addressables.LoadAssetsAsync<EnemyDefinition>("enemies_forest", def => { /* per item */ });
    await enemiesHandle.Task;
    // enemiesHandle.Result holds all of them; release enemiesHandle once to free them all.
}
```

- Several labels: `Addressables.LoadAssetsAsync<T>(new List<string> { "enemies", "forest" }, null,
  Addressables.MergeMode.Intersection)`.
- To know what a label contains without loading: `Addressables.LoadResourceLocationsAsync("enemies_forest")`
  (release that handle too).

### 6. Scenes

```csharp
private AsyncOperationHandle<SceneInstance> sceneHandle;

public async Awaitable LoadLevelAsync(string address)
{
    sceneHandle = Addressables.LoadSceneAsync(address, UnityEngine.SceneManagement.LoadSceneMode.Additive);
    await sceneHandle.Task;
}

public async Awaitable UnloadLevelAsync()
{
    if (sceneHandle.IsValid()) await Addressables.UnloadSceneAsync(sceneHandle).Task;
}
```

(`SceneInstance` is in `UnityEngine.ResourceManagement.ResourceProviders`.) Unload additive scenes through
Addressables, not `SceneManager.UnloadSceneAsync`, or their bundles stay loaded.

### 7. Play mode scripts (editor)

In the Addressables Groups window, Play Mode Script:

- **Use Asset Database (fastest)** - daily iteration; no bundles built; hides missing-dependency bugs.
- **Use Existing Build** - loads real bundles; rebuild content first. Use this before every release and when
  debugging memory. (1.x on 2022.3 also has "Simulate Groups", removed in 2.0.)

### 8. Remote content and catalog updates

1. Profile (Addressables Profiles window): set `Remote.BuildPath` = `ServerData/[BuildTarget]`,
   `Remote.LoadPath` = `https://<your-cdn>/<game>/[BuildTarget]` (placeholder - use the real host).
2. Remote groups: Build & Load Paths = Remote.
3. Addressable Asset Settings: tick **Build Remote Catalog** (with the remote paths), and tick
   **Only update catalogs manually** if you want to control when updates happen.
4. At startup, before loading remote content:

```csharp
public static async Awaitable UpdateContentAsync()
{
    await Addressables.InitializeAsync().Task;
    AsyncOperationHandle<List<string>> check = Addressables.CheckForCatalogUpdates(false);
    await check.Task;
    List<string> catalogs = check.Status == AsyncOperationStatus.Succeeded ? check.Result : null;
    Addressables.Release(check);

    if (catalogs != null && catalogs.Count > 0)
    {
        var update = Addressables.UpdateCatalogs(catalogs, false);
        await update.Task;
        Addressables.Release(update);
    }
}

public static async Awaitable<long> GetDownloadSizeAsync(string label)
{
    var size = Addressables.GetDownloadSizeAsync(label);
    await size.Task;
    long bytes = size.Result;                // 0 = already cached
    Addressables.Release(size);
    return bytes;
}
```

Show the size, ask the player, then `Addressables.DownloadDependenciesAsync(label, true)` (the `true` auto-releases
the handle once complete).

5. **Content update builds**: keep the `addressables_content_state.bin` produced by each **player** release (under
   `Assets/AddressableAssetsData/<Platform>/`) in version control or CI artifacts. Patch with
   *Build > Update a Previous Build* using that file; a fresh full build changes bundle hashes and forces players to
   re-download everything.

### 9. Build steps

- Content must be built before the player build. Default in 2.x: Addressable Asset Settings > **Build Addressables
  on Player Build** = enabled (Use global settings). Keep it on unless CI builds content separately.
- Explicit build in a CI editor script:

```csharp
using UnityEditor.AddressableAssets.Settings;
using UnityEditor.AddressableAssets.Build;

public static class AddressablesBuild
{
    public static void BuildContent()
    {
        AddressableAssetSettings.CleanPlayerContent();               // optional: force a clean content build
        AddressableAssetSettings.BuildPlayerContent(out AddressablesPlayerBuildResult result);
        if (!string.IsNullOrEmpty(result.Error))
            throw new System.Exception("Addressables build failed: " + result.Error); // non-zero exit in batchmode
    }
}
```

Call it with `-executeMethod AddressablesBuild.BuildContent` before the player build (see unity-build-and-ci).
Upload `ServerData/<Platform>/` to the CDN after a remote build.

### Script: `scripts/find_unreleased_handles.py`

Heuristic scanner for C# files that load or instantiate through Addressables but never release in the same file.

```
python3 scripts/find_unreleased_handles.py Assets/            # exit 1 if suspicious files found
python3 scripts/find_unreleased_handles.py Assets/ --json      # machine-readable output
python3 scripts/find_unreleased_handles.py --help
```

It cannot prove a leak (the release may live in another class); treat each hit as a question to answer.

### Diagnosing leaks

- Enable **Addressable Asset Settings > Diagnostics > Enable Profiler Support**, then open the Profiler's
  **Addressable Assets** module in a Use Existing Build session: it lists loaded bundles, assets and ref counts.
- Repeatedly load and unload a level: bundle count and memory must return to the baseline.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Memory grows every level | Handles never released | Owner releases in OnDestroy / on unload |
| `InvalidKeyException` | Asset not addressable, wrong address, or catalog not built | Check Groups window; rebuild content |
| Works in editor, fails in build | Play Mode Script = Use Asset Database hid it | Test with Use Existing Build |
| Texture loaded twice in memory | Implicit dependency in two groups | Analyze > Check Duplicate Bundle Dependencies; make it addressable |
| Error "Attempting to use an invalid operation handle" | Double release | Release once; guard with `IsValid()` |
| Instances destroyed but bundle stays | Used `Destroy` instead of `ReleaseInstance` | `Addressables.ReleaseInstance` |
| Players re-download everything after a patch | Full rebuild instead of content update | Keep content state file; Update a Previous Build |
| Remote load 404s | `Remote.LoadPath` wrong or `[BuildTarget]` folder not uploaded | Compare the URL in the error with the CDN layout |
| Scene unload leaves memory | Unloaded with SceneManager | `Addressables.UnloadSceneAsync(handle)` |

## Done when

- [ ] Every load/instantiate call has an owner that releases it; scanner hits are each explained or fixed.
- [ ] No `Resources.Load` remains for assets that are also addressable.
- [ ] Analyze shows no duplicate bundle dependencies (or each is accepted on purpose).
- [ ] Load -> unload -> load of a level in a Use Existing Build session returns bundle count and memory to baseline.
- [ ] CI builds Addressables content before the player (setting or explicit step) and fails on content errors.
- [ ] For remote content: catalog update and download-size prompt work against the real CDN path, and the content
      state file of the shipped build is archived.
