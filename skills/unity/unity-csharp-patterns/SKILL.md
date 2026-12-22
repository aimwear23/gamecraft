---
name: unity-csharp-patterns
description: Writes idiomatic, bug-resistant Unity C# - lifecycle order, serialized private fields, Unity null semantics, cached components, coroutines vs async Awaitable, .meta/GUID safety and assembly definitions. Use when writing or reviewing MonoBehaviours, "Awake vs Start", "GetComponent in Update", "missing reference after moving files", "broken .meta", "should I use async or coroutine", or adding .asmdef files.
---

# Unity C# patterns

Most Unity bugs that look mysterious come from four things: code running in an order you did not expect, Unity's
fake-null objects, references that break because a `.meta` file was lost, and per-frame allocations. This skill gives
one safe default for each, so new scripts are correct the first time and reviews have a fixed checklist.

## Check first

- Written for **Unity 6 (6000.0 to 6000.7)**. Read `ProjectSettings/ProjectVersion.txt` for the exact version.
- **2022.3 LTS**: `Awaitable` does not exist (it arrived in 2023.1) - use coroutines, or UniTask if the project already
  has it. `destroyCancellationToken` exists from 2022.2.
- **Unity 6.5+**: `FindObjectsByType<T>(FindObjectsSortMode)` is obsolete; call `FindObjectsByType<T>()` instead.
  On 6000.0-6000.3 and 2022.3, pass `FindObjectsSortMode.None`. Check the 6.4 docs or compiler warnings if on 6.4.
- **Unity 6.5+**: `InstanceID` APIs are replaced by `EntityId` (old use becomes a compile error). In new code key
  dictionaries by the object reference itself, not by `GetInstanceID()`.
- **Unity 6.4+**: `Destroy()` also calls `OnDisable` on grandchildren (matching `DestroyImmediate`); `OnDisable` code
  in deeply nested objects now runs where it did not before - keep it safe to run during destruction.
- Look at existing conventions before adding files: namespaces, folder layout (`Assets/_Project/Scripts/...`),
  existing `.asmdef` files, naming of private fields (`_speed`, `m_Speed`, `speed`). Match them.
- Check **Edit > Project Settings > Editor > Enter Play Mode Settings**. If domain reload is off, static fields and
  static events survive between play sessions and must be reset by hand (step 6).
- If you are working outside the editor (an agent creating files on disk), read step 7 before creating, moving or
  renaming anything under `Assets/`.

## Playbook

### 1. Know the lifecycle and put code in the right callback

Per object: `Awake` -> `OnEnable` -> `Start` (before its first Update) -> loop -> `OnDisable` -> `OnDestroy`.
Per frame: `FixedUpdate` (0..n times) -> physics callbacks -> `Update` -> coroutines after `yield return null` ->
`LateUpdate` -> render -> `WaitForEndOfFrame` coroutines. Full table: [references/lifecycle.md](references/lifecycle.md).

| Put here | What |
|---|---|
| `Awake` | Cache own components, init own state. Never read another object's state - its Awake may not have run. |
| `OnEnable` / `OnDisable` | Subscribe / unsubscribe events. Always paired. |
| `Start` | Read other objects (all Awakes in the scene have run). |
| `FixedUpdate` | Physics forces and Rigidbody moves. |
| `Update` | Input reading, timers, non-physics movement. |
| `LateUpdate` | Camera follow, anything that must see final positions. |

Awake order between objects is undefined. When one system must init first, give it an explicit order instead of
relying on hierarchy order:

```csharp
[DefaultExecutionOrder(-100)] // runs before scripts at 0; keep these few
public class GameServices : MonoBehaviour { }
```

### 2. Serialize private fields, expose read-only properties

```csharp
using UnityEngine;

public class Health : MonoBehaviour
{
    [SerializeField, Min(1)] private int maxHealth = 100;     // starting value, tune in Inspector
    [SerializeField] private ParticleSystem hitVfx;

    public int Current { get; private set; }
    public event System.Action<int, int> Changed;              // (current, max)

    private void Awake() => Current = maxHealth;

    public void TakeDamage(int amount)
    {
        if (amount <= 0 || Current <= 0) return;
        Current = Mathf.Max(0, Current - amount);
        if (hitVfx) hitVfx.Play();
        Changed?.Invoke(Current, maxHealth);
    }
}
```

- `public` fields leak mutability to every script; `[SerializeField] private` keeps Inspector editing.
- Renaming a serialized field loses its saved value. Keep data with
  `[UnityEngine.Serialization.FormerlySerializedAs("oldName")]` on the renamed field.
- Auto-properties serialize only with `[field: SerializeField]`, and the saved name is the backing field
  (`<Name>k__BackingField`) - avoid for data you will rename.

### 3. Respect Unity's null

`UnityEngine.Object` overrides `==`. A destroyed object is not C# null but compares equal to null.

```csharp
if (target != null) { }  // correct: Unity-aware
if (target) { }          // correct: same check, shorter
target?.Hit();           // WRONG on UnityEngine.Object: ?. bypasses the override, calls into a destroyed object
var t = target ?? fallback; // WRONG for the same reason
if (target is null) { }  // only true C# null; misses destroyed objects
```

Use `?.` / `??` / `is null` only on plain C# types (including interfaces that are not Unity objects).
For optional components use `TryGetComponent(out T c)` - no allocation and no fake-null in the editor.

### 4. Cache components; never search per frame

```csharp
[RequireComponent(typeof(Rigidbody))]
public class Mover : MonoBehaviour
{
    private Rigidbody body;
    private void Awake() => body = GetComponent<Rigidbody>();
}
```

- `GetComponent`, `Find`, `FindObjectsByType`, `Camera.main` (cached internally since 2020.2 but still a lookup),
  string-based `SendMessage` and LINQ do not belong in `Update`.
- Prefer Inspector references (`[SerializeField] private Rigidbody body;`) over runtime lookup for cross-object links.
- Avoid per-frame allocations: no `new List<>` in Update (reuse a field and `Clear()`), no string concat for UI every
  frame (update text only when the value changes), no closures capturing locals in hot paths.

### 5. Coroutines vs `async Awaitable` (Unity 6)

Default: **`Awaitable` for new code that returns a value or chains steps; coroutines for simple timed loops tied to
an object's active state.**

```csharp
using System.Threading;
using UnityEngine;

public class DoorController : MonoBehaviour
{
    [SerializeField] private float openSeconds = 0.6f; // starting value

    public async Awaitable OpenAsync()
    {
        CancellationToken ct = destroyCancellationToken; // cancels when this object is destroyed
        Vector3 from = transform.localPosition, to = from + Vector3.up * 3f;
        for (float t = 0; t < 1f; t += Time.deltaTime / openSeconds)
        {
            transform.localPosition = Vector3.Lerp(from, to, t);
            await Awaitable.NextFrameAsync(ct); // throws OperationCanceledException on destroy
        }
        transform.localPosition = to;
    }

    private async void Start() // async void only at an entry point; catch everything here
    {
        try { await OpenAsync(); }
        catch (System.OperationCanceledException) { /* object destroyed mid-animation: fine */ }
    }
}
```

| | Coroutine | Awaitable |
|---|---|---|
| Stops when object disabled | Yes, automatically | No - pass a token |
| Stops when object destroyed | Yes | Only with `destroyCancellationToken` |
| Returns a value | No | `Awaitable<T>` |
| Background thread work | No | `await Awaitable.BackgroundThreadAsync()` then `MainThreadAsync()` |
| Allocations | `yield return new WaitForSeconds` allocates (cache it) | Pooled, low alloc |

Rules for Awaitable: never `await` the same instance twice (instances are pooled); never touch Unity APIs on a
background thread; `async void` only for top-level entry points with try/catch, otherwise return `Awaitable`.
Fire-and-forget calls hide failures from the caller - await them, or start them from one guarded entry point.

### 6. Statics and Enter Play Mode without domain reload

```csharp
public static class ScoreBoard
{
    public static int Score;
    public static event System.Action<int> ScoreChanged;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    private static void ResetStatics() { Score = 0; ScoreChanged = null; }
}
```

Add this to every class with static state. Singletons follow the same rule: clear `Instance` here.

### 7. `.meta` and GUID discipline (when editing files outside the editor)

Every asset and folder under `Assets/` (and in embedded packages) has a `.meta` holding its GUID. Scenes, prefabs
and ScriptableObjects reference scripts and assets **by GUID**, not path.

- **Move/rename**: move the `.meta` with the file, same new name + `.meta`. Folders have `.meta` files too.
  `git mv Foo.cs Bar/Foo.cs && git mv Foo.cs.meta Bar/Foo.cs.meta`.
- **Rename a MonoBehaviour**: the class name must match the file name. Rename both, keep the `.meta` - the GUID stays,
  so components in scenes keep working.
- **Never delete a `.meta` to "fix" something**: Unity generates a new GUID and every reference becomes "Missing".
- **Never copy a `.meta`** to make a new file; duplicate GUIDs make Unity reassign one at random.
- **Creating new files**: best is to let the editor import them (it writes the `.meta`). If the editor is closed and
  you must create one, a minimal `.meta` with a fresh random GUID is enough; Unity fills in importer settings:

  ```yaml
  fileFormatVersion: 2
  guid: 3f1c2a9b8e7d4c6fa1b2c3d4e5f60718
  ```

- Commit `.meta` files with their assets, always. `.gitignore` should ignore `Library/`, `Temp/`, `Logs/`, `obj/`,
  `UserSettings/`, `*.csproj`, `*.sln` - never `*.meta`.
- Check with the shipped script (below) before committing.

### 8. Assembly definitions

Split code once the project has more than a few dozen scripts or compile times pass a few seconds. Starting layout:

```
Assets/_Project/Scripts/Runtime/MyGame.Runtime.asmdef
Assets/_Project/Scripts/Editor/MyGame.Editor.asmdef      (Editor platform only)
Assets/_Project/Tests/EditMode/MyGame.Tests.EditMode.asmdef
```

```json
{
  "name": "MyGame.Runtime",
  "rootNamespace": "MyGame",
  "references": ["Unity.InputSystem", "Unity.Addressables", "Unity.ResourceManager"],
  "includePlatforms": [],
  "excludePlatforms": [],
  "allowUnsafeCode": false,
  "overrideReferences": false,
  "precompiledReferences": [],
  "autoReferenced": true,
  "defineConstraints": [],
  "versionDefines": [],
  "noEngineReferences": false
}
```

- Editor asmdef: `"includePlatforms": ["Editor"]` and reference `MyGame.Runtime`.
- Package code needs an explicit reference by assembly name (`Unity.InputSystem`, `Unity.TextMeshPro`,
  `Unity.Cinemachine`...). "Type or namespace not found" after adding an asmdef almost always means a missing reference.
- Scripts outside any asmdef go into `Assembly-CSharp`, which can see asmdef assemblies (if `autoReferenced`) but
  asmdef assemblies can never see `Assembly-CSharp`. Move shared code into the asmdef, not the other way.
- Use `versionDefines` to compile code only when a package exists, instead of `#if` guesses.
- Test asmdef template: [references/lifecycle.md](references/lifecycle.md) ("Test assembly template").

### Script: `scripts/check_meta.py`

Finds assets without a `.meta`, orphan `.meta` files, and duplicate GUIDs. Optionally writes minimal `.meta` files.

```
python3 scripts/check_meta.py /path/to/UnityProject            # report, exit 1 if problems
python3 scripts/check_meta.py /path/to/UnityProject --create-missing   # also write minimal .meta files
python3 scripts/check_meta.py --help
```

Only use `--create-missing` when the editor is closed and the files are new; for anything that was moved, restore
the original `.meta` from git instead so the GUID is preserved.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `NullReferenceException` in Awake reading another object | Other object's Awake has not run | Read others in `Start`, or `[DefaultExecutionOrder]` |
| `MissingReferenceException` despite `?.` | `?.` skips Unity's destroyed check | Use `if (obj)` / `!= null` |
| Component shows "Missing (Mono Script)" | `.meta` lost or regenerated, or class name != file name | Restore `.meta` from git; match class and file names |
| Inspector values reset after renaming a field | Serialized name changed | `[FormerlySerializedAs("old")]` |
| Score/events carry over between play sessions | Domain reload disabled | `RuntimeInitializeOnLoadMethod(SubsystemRegistration)` reset |
| Async loop keeps running after scene change | No cancellation token | `destroyCancellationToken` / `Application.exitCancellationToken` |
| `InvalidOperationException` / odd results awaiting twice | Awaitable instances are pooled | Await each Awaitable once |
| "Type or namespace could not be found" after adding asmdef | Missing assembly reference | Add the package assembly to `references` |
| GC spikes every few seconds | Allocations in Update (LINQ, strings, new lists, boxing) | Profile GC.Alloc, reuse buffers |
| Event handlers fire on destroyed objects | Subscribed in Awake/Start, never removed | Subscribe in `OnEnable`, unsubscribe in `OnDisable` |

## Done when

- [ ] Project compiles with no new warnings in the Console (obsolete API warnings included).
- [ ] Every new MonoBehaviour: file name = class name, serialized fields private, components cached in `Awake`.
- [ ] No `?.`/`??` on `UnityEngine.Object` types; no `GetComponent`/`Find` in per-frame methods.
- [ ] Every event subscription has a matching unsubscription in `OnDisable`/`OnDestroy`.
- [ ] Async methods take or use a cancellation token; `async void` only at entry points with try/catch.
- [ ] Static state has a `SubsystemRegistration` reset.
- [ ] `check_meta.py` reports no missing, orphan or duplicate `.meta` files; `.meta` files are staged with assets.
