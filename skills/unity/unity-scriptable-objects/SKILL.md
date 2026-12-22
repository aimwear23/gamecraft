---
name: unity-scriptable-objects
description: Uses ScriptableObjects for game data and decoupling - item/enemy/config definitions with CreateAssetMenu, runtime sets, event channels, and the rule that SO assets are read-only templates at runtime. Use when "where should item stats live", "data-driven enemies", "ScriptableObject event system", "my SO values reset in the build", "changes in play mode saved to the asset", "runtime set of enemies", or replacing singletons with assets.
---

# Unity ScriptableObjects

A ScriptableObject (SO) is an asset that holds data and can be referenced from any scene or prefab. Use SOs as
**definitions** (what a Goblin is) and as **shared channels** (an "enemy died" event), never as the save file or the
live state of one particular goblin. Treat SO assets as read-only at runtime and put mutable state in plain C#
objects or in copies.

## Check first

- Written for **Unity 6 (6000.x)**; everything here also works on 2022.3 LTS.
- Look for an existing data folder (`Assets/_Project/Data/`, `Assets/ScriptableObjects/`) and menu naming
  (`[CreateAssetMenu(menuName = "Game/...")]`) and follow it.
- Check **Enter Play Mode Settings**: with domain reload disabled, SO instances and their non-serialized fields
  survive between play sessions and `OnEnable` is not called again - runtime sets and event channels must be cleaned
  up by their users (steps 4 and 5).
- If the project uses Addressables, SOs referenced from Addressable content are duplicated into bundles unless they
  are Addressable themselves (see the unity-addressables skill).

## Playbook

### 1. Definitions with CreateAssetMenu

```csharp
using UnityEngine;

[CreateAssetMenu(fileName = "NewItem", menuName = "Game/Item Definition", order = 0)]
public class ItemDefinition : ScriptableObject
{
    [SerializeField] private string id;            // stable save ID, filled once (see below)
    [SerializeField] private string displayName;
    [SerializeField, TextArea] private string description;
    [SerializeField] private Sprite icon;
    [SerializeField, Min(1)] private int maxStack = 1;
    [SerializeField, Min(0)] private int price;

    public string Id => id;
    public string DisplayName => displayName;
    public string Description => description;
    public Sprite Icon => icon;
    public int MaxStack => maxStack;
    public int Price => price;
}
```

- Read-only properties stop gameplay code from editing the asset by accident.
- Use `OnValidate()` to clamp or derive values in the editor (runs on load and on every Inspector edit; keep it cheap
  and never create objects there).
- Stable IDs for saving: fill `id` once in the editor. Save files store the ID, not the asset name or path.
  Duplicating an asset copies its ID - clear the field on the copy so a new one is generated.

```csharp
#if UNITY_EDITOR
    private void OnValidate()
    {
        if (string.IsNullOrEmpty(id))
        {
            id = System.Guid.NewGuid().ToString("N");
            UnityEditor.EditorUtility.SetDirty(this);
        }
    }
#endif
```

  Look IDs up through a catalog SO:

```csharp
[CreateAssetMenu(menuName = "Game/Item Catalog")]
public class ItemCatalog : ScriptableObject
{
    [SerializeField] private ItemDefinition[] items;
    private System.Collections.Generic.Dictionary<string, ItemDefinition> byId;

    public ItemDefinition Get(string id)
    {
        if (byId == null)
        {
            byId = new System.Collections.Generic.Dictionary<string, ItemDefinition>(items.Length);
            foreach (var item in items) byId[item.Id] = item;
        }
        return byId.TryGetValue(id, out var def) ? def : null;
    }
}
```

### 2. Never mutate SO assets at runtime - here is why

| Where | What happens when code writes to an SO asset |
|---|---|
| Editor play mode | The change stays in memory after you stop playing and is written to disk on the next save. Your tuned values are silently overwritten. |
| Build | The change lives only while the asset is loaded. When nothing references it (scene change, `Resources.UnloadUnusedAssets`) it is unloaded and reloads with the original values. Behaviour differs from the editor. |

So: **definitions are immutable, state lives elsewhere.**

```csharp
// Per-instance mutable state in plain C#, referencing the immutable definition
[System.Serializable]
public class ItemStack
{
    public ItemDefinition Definition;
    public int Count;
}

// Or, if a copy of the whole SO is genuinely convenient (e.g. modified enemy stats per run):
EnemyStats runtimeStats = Instantiate(baseStats);  // a new in-memory instance; the asset is untouched
// ... and Destroy(runtimeStats) when done, or it leaks until the next UnloadUnusedAssets.
```

### 3. Config assets instead of magic numbers

```csharp
[CreateAssetMenu(menuName = "Game/Config/Player Movement")]
public class PlayerMovementConfig : ScriptableObject
{
    [Min(0)] public float walkSpeed = 4f;   // starting values; designers tune in the asset
    [Min(0)] public float runSpeed = 7f;
    [Min(0)] public float jumpHeight = 1.2f;
}
```

Public fields are acceptable on pure config assets that code only reads; it keeps the Inspector simple. Tuning these
in play mode **is** the point - the changes persisting after play is the feature here, not a bug. Make that
explicit to the team.

### 4. Runtime sets (who is alive right now)

```csharp
using System.Collections.Generic;
using UnityEngine;

public abstract class RuntimeSet<T> : ScriptableObject
{
    [System.NonSerialized] private readonly List<T> items = new();
    public IReadOnlyList<T> Items => items;

    public void Add(T item) { if (!items.Contains(item)) items.Add(item); }
    public void Remove(T item) => items.Remove(item);
}

[CreateAssetMenu(menuName = "Game/Runtime Sets/Enemy Set")]
public class EnemySet : RuntimeSet<Enemy> { }

public class Enemy : MonoBehaviour
{
    [SerializeField] private EnemySet allEnemies;
    private void OnEnable()  => allEnemies.Add(this);
    private void OnDisable() => allEnemies.Remove(this);
}
```

- `[NonSerialized]` keeps the list out of the asset file.
- Members add in `OnEnable` and remove in `OnDisable`, so the set empties itself when play mode stops, even with
  domain reload disabled.
- Iterate backwards if a loop may destroy members: `for (int i = set.Items.Count - 1; i >= 0; i--)`.
- `Contains` is O(n); for hundreds of members swap the list for a `HashSet<T>` plus a list for iteration.

### 5. Event channels (decoupled messaging)

```csharp
using System;
using UnityEngine;

public abstract class EventChannel<T> : ScriptableObject
{
    public event Action<T> Raised;
    public void Raise(T value) => Raised?.Invoke(value);

#if UNITY_EDITOR
    // Domain reload off: drop stale subscribers from destroyed objects when play mode ends.
    private void OnEnable() => UnityEditor.EditorApplication.playModeStateChanged += OnPlayModeChanged;
    private void OnDisable() => UnityEditor.EditorApplication.playModeStateChanged -= OnPlayModeChanged;
    private void OnPlayModeChanged(UnityEditor.PlayModeStateChange change)
    {
        if (change == UnityEditor.PlayModeStateChange.ExitingPlayMode) Raised = null;
    }
#endif
}

[CreateAssetMenu(menuName = "Game/Events/Int Event")]
public class IntEventChannel : EventChannel<int> { }

// Publisher
public class ScoreKeeper : MonoBehaviour
{
    [SerializeField] private IntEventChannel scoreChanged;
    private int score;
    public void Add(int points) { score += points; scoreChanged.Raise(score); }
}

// Listener
public class ScoreLabel : MonoBehaviour
{
    [SerializeField] private IntEventChannel scoreChanged;
    [SerializeField] private TMPro.TMP_Text label;
    private void OnEnable()  => scoreChanged.Raised += Show;
    private void OnDisable() => scoreChanged.Raised -= Show;
    private void Show(int score) => label.text = score.ToString();
}
```

- Use channels for cross-scene, one-to-many notifications (score changed, player died, level loaded). For tight
  parent-child communication a direct C# event or method call is simpler and easier to debug.
- For a no-argument channel, make a `VoidEventChannel : ScriptableObject` with `event Action Raised`.
- Debugging tip: add `[SerializeField] private bool logRaises;` and log in `Raise` when on.
- Don't let channels become a hidden global bus with 80 assets; group by feature and name them as past-tense facts
  (`PlayerDied`, `ItemPurchased`).

### 6. Loading SOs at runtime

- Default: reference them through serialized fields so the build includes them automatically.
- `Resources.Load<T>("Path")` only for assets in a `Resources` folder; avoid for large data (everything in Resources
  ships and its index loads at startup). Prefer Addressables for on-demand loading.
- Creating SOs in code (`ScriptableObject.CreateInstance<T>()`) is fine for temporary runtime data; save them as
  assets only in editor code with `AssetDatabase.CreateAsset`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Tuned values changed after a play session | Gameplay code wrote to the SO asset | Read-only properties; mutable state in C# objects or `Instantiate` copies |
| Values reset after a scene change in the build only | Asset unloaded and reloaded | Same - don't store state in assets |
| Runtime set still has entries on the next play | Domain reload off and members never removed | Add in OnEnable, remove in OnDisable; `[NonSerialized]` list |
| `MissingReferenceException` from an event handler | Destroyed listener still subscribed | Unsubscribe in OnDisable; clear on ExitingPlayMode |
| Asset menu item missing | No `[CreateAssetMenu]` or compile error | Add attribute; fix Console errors |
| Save file breaks when an asset is renamed | Saved by name/path | Save a stable `id` field |
| Two copies of the same config in memory | Referenced from Addressables and from a scene | Make the SO Addressable too, or reference from one place |
| `OnValidate` slows the editor | Heavy work on every Inspector change | Keep it to clamping and simple derivation |

## Done when

- [ ] Every SO class has `[CreateAssetMenu]` with a menu path matching the project's convention.
- [ ] Definition SOs expose read-only properties; no gameplay code assigns to their fields (search for writes).
- [ ] Per-instance state is in plain C# classes or `Instantiate` copies that are destroyed when done.
- [ ] Runtime sets and event channels are cleaned up by their users in OnDisable.
- [ ] Entering and exiting play mode twice in a row behaves the same both times (tests the domain-reload-off case).
- [ ] A development build behaves the same as the editor after loading a second scene and returning.
