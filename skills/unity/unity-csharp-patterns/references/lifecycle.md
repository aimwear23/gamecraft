# Unity lifecycle and project templates

## Event order (one object, Unity 6)

| Phase | Callback / point | Notes |
|---|---|---|
| Load | `Awake` | Once, even if the component is disabled (but only if the GameObject is active). |
| Load | `OnEnable` | Each time the component becomes enabled and active. |
| Load | `SceneManager.sceneLoaded` handlers | After Awake/OnEnable of objects in the loaded scene. |
| First frame | `Start` | Once, before the first Update, only if enabled. Can be a coroutine (`IEnumerator Start`) or `async void Start`. |
| Physics (0..n per frame) | `FixedUpdate` | Fixed timestep, default 0.02 s (50 Hz). |
| Physics | internal simulation | |
| Physics | `OnTriggerEnter/Stay/Exit`, `OnCollisionEnter/Stay/Exit` (and `2D` variants) | |
| Physics | `yield return new WaitForFixedUpdate()` resumes; `Awaitable.FixedUpdateAsync()` resumes | |
| Input | Input System events (default update mode: dynamic update, before Update) | |
| Game logic | `Update` | |
| Game logic | `yield return null`, `WaitForSeconds`, `Awaitable.NextFrameAsync()` continuations | |
| Animation | Animator update, `OnAnimatorMove`, `OnAnimatorIK` | Unless Animator update mode is Animate Physics (then in the physics loop). |
| Game logic | `LateUpdate` | |
| Render | `OnBecameVisible/Invisible`, `OnWillRenderObject`, camera rendering | SRP: use `RenderPipelineManager.beginCameraRendering` instead of `OnPreRender`. |
| End of frame | `yield return new WaitForEndOfFrame()`, `Awaitable.EndOfFrameAsync()` | |
| Pause / quit | `OnApplicationPause(bool)`, `OnApplicationFocus(bool)`, `OnApplicationQuit` | Mobile: save in `OnApplicationPause(true)`; quit is not guaranteed. |
| Teardown | `OnDisable` | When disabled, destroyed, or on scene unload. |
| Teardown | `OnDestroy` | Only if the object was ever active. |

Order **between** objects for the same callback is undefined unless you set it with `[DefaultExecutionOrder(n)]` or
Project Settings > Script Execution Order. Lower numbers run first.

## Instantiate timing

`Instantiate` runs `Awake` and `OnEnable` of the new object **immediately, inside the Instantiate call**. `Start`
runs later, before that object's first Update. So set fields that `Awake` needs before the object is active:

```csharp
// Prefab saved inactive, or instantiate under an inactive parent
var enemy = Instantiate(enemyPrefab, spawnPoint.position, Quaternion.identity);
enemy.Init(stats);           // Awake has already run here; Start has not
```

If `Init` data must exist in `Awake`, instantiate with the prefab disabled, call `Init`, then `SetActive(true)`.

## Destroy timing

`Destroy(obj)` takes effect at the end of the current frame. The object still exists (and `obj != null` is true)
for the rest of the frame. `DestroyImmediate` is for editor code only.

## Coroutine rules

- `StartCoroutine` runs on the MonoBehaviour that started it. Disabling that GameObject stops all its coroutines;
  disabling only the component does **not**.
- Cache yield instructions used in loops: `private readonly WaitForSeconds tick = new(0.5f);`
- `StopCoroutine` needs the `Coroutine` handle returned by `StartCoroutine`.

## Test assembly template

`Assets/_Project/Tests/EditMode/MyGame.Tests.EditMode.asmdef`:

```json
{
  "name": "MyGame.Tests.EditMode",
  "rootNamespace": "MyGame.Tests",
  "references": ["MyGame.Runtime", "UnityEngine.TestRunner", "UnityEditor.TestRunner"],
  "includePlatforms": ["Editor"],
  "excludePlatforms": [],
  "allowUnsafeCode": false,
  "overrideReferences": true,
  "precompiledReferences": ["nunit.framework.dll"],
  "autoReferenced": false,
  "defineConstraints": ["UNITY_INCLUDE_TESTS"],
  "versionDefines": [],
  "noEngineReferences": false
}
```

Play mode tests: same file with `"includePlatforms": []` and drop `UnityEditor.TestRunner` unless the tests use
editor APIs. Requires the Test Framework package (`com.unity.test-framework`, included by default).

## version defines example

Compile an integration only when Cinemachine 3 is installed:

```json
"versionDefines": [
  { "name": "com.unity.cinemachine", "expression": "3.0.0", "define": "HAS_CINEMACHINE_3" }
]
```

Then wrap code in `#if HAS_CINEMACHINE_3`.

## .gitignore starting point

```
/[Ll]ibrary/
/[Tt]emp/
/[Oo]bj/
/[Bb]uild/
/[Bb]uilds/
/[Ll]ogs/
/[Uu]ser[Ss]ettings/
/[Mm]emoryCaptures/
*.csproj
*.sln
*.suo
*.user
*.pidb
*.booproj
.vs/
.idea/
# Do NOT ignore *.meta
```

Use Git LFS for large binaries (`*.psd`, `*.fbx`, `*.wav`, `*.png` above a few MB) and set
Project Settings > Editor > Asset Serialization to **Force Text** so scenes and prefabs merge.
