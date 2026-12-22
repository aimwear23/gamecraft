---
name: unity-ui-toolkit
description: Builds runtime game UI with UI Toolkit (UXML, USS, UIDocument, queries, Unity 6 runtime data binding, ListView) and gamepad navigation, and decides when uGUI with a Canvas Scaler is still the right choice. Use when "make a main menu", "HUD", "settings screen", "UI Toolkit or uGUI", "UI doesn't scale on phones", "button clicks don't work", "gamepad can't navigate menu", "bind health bar to data", or converting Canvas UI.
---

# Unity UI Toolkit (runtime)

UI Toolkit separates structure (UXML), style (USS) and behaviour (C#), like web pages, and renders a whole screen in
very few draw calls. The working pattern: one `UIDocument` per screen, elements found once by name, events wired in
`OnEnable` and unwired in `OnDisable`, and values pushed to the UI either by small update methods or by runtime data
binding.

## Check first

- Written for **Unity 6 (6000.x)**. Runtime data binding (`SetBinding`, `[CreateProperty]`) needs Unity 6 (6000.0+).
  World-space UI Toolkit panels need **Unity 6.2+**. On **2022.3 LTS** UI Toolkit works for screen-space runtime UI
  but without runtime binding - push values from C# (step 4a).
- Existing UI: search for `Canvas` components and `.uxml` files. Don't mix both systems in one screen; mixing across
  screens is fine (for example uGUI world-space health bars + UI Toolkit menus).
- Input: if the project uses the Input System package, the scene's EventSystem must use
  `InputSystemUIInputModule`. Confirm one EventSystem exists in the first loaded scene.
- Text: UI Toolkit has its own text engine with font assets (`.asset` from a TTF). uGUI in Unity 6 includes
  TextMeshPro inside `com.unity.ugui` 2.0; on 2022.3 TMP is the separate `com.unity.textmeshpro` package.

### UI Toolkit or uGUI?

| Pick UI Toolkit | Pick uGUI (Canvas) |
|---|---|
| Menus, settings, inventory, HUD, data-heavy lists | World-space UI on 6.0/6.1 or older (6.2+ has UI Toolkit world space) |
| Many screens sharing one style sheet | UI that needs custom shaders/materials per element, or particle effects inside UI |
| Large scrolling lists (virtualized ListView) | Heavy Animator-driven UI animation already built |
| New project on Unity 6 | Existing uGUI project or team tooling built around Canvas |

## Playbook

### 1. Panel Settings (scaling)

Create **Panel Settings** (Create > UI Toolkit > Panel Settings Asset). Starting values:

- Scale Mode: **Scale With Screen Size**; Reference Resolution 1920 x 1080; Screen Match Mode: Match Width Or
  Height, Match 0.5 (landscape). Portrait phone games: reference 1080 x 1920.
- Theme Style Sheet: the default runtime theme (created with the asset) or your own.
- One Panel Settings asset shared by all screens = one panel = one batch of draw calls. Use `Sort Order` on
  separate Panel Settings only when a screen must render above another panel.

### 2. Structure in UXML, style in USS

`Assets/_Project/UI/MainMenu.uxml`:

```xml
<ui:UXML xmlns:ui="UnityEngine.UIElements" xmlns:uie="UnityEditor.UIElements">
    <Style src="MainMenu.uss" />
    <ui:VisualElement name="root" class="screen">
        <ui:Label text="Game Title" class="title" />
        <ui:Button name="play-button" text="Play" class="menu-button" />
        <ui:Button name="settings-button" text="Settings" class="menu-button" />
        <ui:Button name="quit-button" text="Quit" class="menu-button" />
    </ui:VisualElement>
</ui:UXML>
```

`MainMenu.uss`:

```css
.screen {
    flex-grow: 1;
    align-items: center;
    justify-content: center;
    background-color: rgba(0, 0, 0, 0.6);
}
.title { font-size: 72px; color: white; margin-bottom: 48px; -unity-font-style: bold; }
.menu-button {
    width: 420px; height: 72px; margin: 8px; font-size: 32px;
    border-radius: 8px; border-width: 3px; border-color: rgba(255, 255, 255, 0.2);
    transition-property: scale, border-color; transition-duration: 0.1s;
}
.menu-button:hover, .menu-button:focus { border-color: rgb(255, 200, 60); scale: 1.05 1.05; }
.hidden { display: none; }
```

- Layout is Flexbox; default `flex-direction` is **column**. Sizes in px are reference pixels scaled by Panel Settings.
- USS supports a subset of CSS: no `margin: auto` centering tricks, no grid, no `z-index` (order in the hierarchy
  decides drawing order). Use `-unity-` properties for text and slicing.
- `display: none` removes from layout and input; `visibility: hidden` keeps the space. Toggle classes with
  `element.EnableInClassList("hidden", !visible)` rather than setting inline styles everywhere.
- Build in **UI Builder** (Window > UI Toolkit > UI Builder) and hand-edit UXML when diffs matter; both round-trip.

### 3. Controller script

```csharp
using UnityEngine;
using UnityEngine.UIElements;

[RequireComponent(typeof(UIDocument))]
public class MainMenuController : MonoBehaviour
{
    private Button playButton, settingsButton, quitButton;

    private void OnEnable()
    {
        // rootVisualElement is rebuilt each time the UIDocument is enabled, so query here, not in Awake.
        VisualElement root = GetComponent<UIDocument>().rootVisualElement;
        playButton = root.Q<Button>("play-button");
        settingsButton = root.Q<Button>("settings-button");
        quitButton = root.Q<Button>("quit-button");

        playButton.clicked += OnPlay;
        settingsButton.clicked += OnSettings;
        quitButton.clicked += Application.Quit;

        playButton.Focus(); // gives gamepad/keyboard navigation a starting point
    }

    private void OnDisable()
    {
        if (playButton == null) return;
        playButton.clicked -= OnPlay;
        settingsButton.clicked -= OnSettings;
        quitButton.clicked -= Application.Quit;
    }

    private void OnPlay() { /* load game scene */ }
    private void OnSettings() { /* show settings screen */ }
}
```

- `Q<T>("name")` returns the first match or null; `Query<T>(className: "menu-button").ToList()` for many.
  Query once and keep references; queries walk the tree.
- Names in C# must match UXML `name` attributes exactly. A null from `Q` is almost always a typo or the wrong
  UIDocument.
- Show/hide whole screens by enabling/disabling the UIDocument GameObject, or by toggling a `.hidden` class on the
  screen root (cheaper, keeps state).

### 4. Getting data into the UI

**4a. Push (any version, simplest):** update when the value changes, never every frame.

```csharp
private Label scoreLabel;
private ProgressBar healthBar;

private void OnEnable()
{
    var root = GetComponent<UIDocument>().rootVisualElement;
    scoreLabel = root.Q<Label>("score");
    healthBar = root.Q<ProgressBar>("health");
    health.Changed += OnHealthChanged;            // event from gameplay
}
private void OnDisable() => health.Changed -= OnHealthChanged;
private void OnHealthChanged(int current, int max) { healthBar.highValue = max; healthBar.value = current; }
```

**4b. Runtime data binding (Unity 6):** bind element properties to a C# data source.

```csharp
using System;
using Unity.Properties;
using UnityEngine.UIElements;

public class HudData : INotifyBindablePropertyChanged
{
    public event EventHandler<BindablePropertyChangedEventArgs> propertyChanged;

    private int score;
    [CreateProperty]
    public int Score
    {
        get => score;
        set { if (score == value) return; score = value; Notify(nameof(Score)); }
    }

    private float healthPercent = 100f;
    [CreateProperty]
    public float HealthPercent
    {
        get => healthPercent;
        set { if (Math.Abs(healthPercent - value) < 0.001f) return; healthPercent = value; Notify(nameof(HealthPercent)); }
    }

    private void Notify(string property) =>
        propertyChanged?.Invoke(this, new BindablePropertyChangedEventArgs(property));
}

// In the HUD controller's OnEnable:
// var root = GetComponent<UIDocument>().rootVisualElement;
// root.dataSource = hudData;   // children inherit the data source
// root.Q<Label>("score").SetBinding("text", new DataBinding
// {
//     dataSourcePath = new PropertyPath(nameof(HudData.Score)),
//     bindingMode = BindingMode.ToTarget
// });
// root.Q<ProgressBar>("health").SetBinding("value", new DataBinding
// {
//     dataSourcePath = new PropertyPath(nameof(HudData.HealthPercent)),
//     bindingMode = BindingMode.ToTarget
// });
```

- Default binding mode is **TwoWay**; use **ToTarget** for display-only HUD values.
- Binding `int` to a `Label.text` (string) works through the built-in converters; add your own with
  `binding.sourceToUiConverters.AddConverter((ref int v) => $"{v:N0}")` for formatting.
- Without change notification (`INotifyBindablePropertyChanged`) the system has to check sources every frame; with
  it, updates happen only on change.
- Bindings can also be authored in UI Builder (right-click a property > Add binding) with a ScriptableObject data
  source; the C# above is the code-first equivalent.

### 5. Lists: virtualized ListView

```csharp
var list = root.Q<ListView>("inventory");
list.fixedItemHeight = 64;                        // starting value; fixed height is fastest
list.makeItem = () => itemTemplate.Instantiate(); // itemTemplate: [SerializeField] VisualTreeAsset
list.bindItem = (element, i) =>
{
    var stack = items[i];
    element.Q<Label>("name").text = stack.Definition.DisplayName;
    element.Q<Label>("count").text = stack.Count.ToString();
};
list.itemsSource = items;                         // IList; call list.RefreshItems() after changing it
list.selectionChanged += selected => { /* show details */ };
```

Only visible rows exist, so thousands of entries are fine. Never add one element per item into a ScrollView for
large lists.

### 6. Gamepad and keyboard navigation

- Ensure an **EventSystem** with **InputSystemUIInputModule** (its `UI` action map supplies Navigate/Submit/Cancel).
  UI Toolkit panels use it when present.
- Elements are navigable when `focusable = true` (Buttons, Toggles, Sliders are by default). Make labels and
  decorative containers non-focusable.
- Call `Focus()` on the first button whenever a screen opens; without a focused element, the gamepad does nothing.
- Style `:focus` as clearly as `:hover` - gamepad players never hover.
- Navigation order follows layout geometry. For custom order handle `NavigationMoveEvent`:

```csharp
playButton.RegisterCallback<NavigationMoveEvent>(e =>
{
    if (e.direction == NavigationMoveEvent.Direction.Up) { quitButton.Focus(); e.StopPropagation(); }
});
```

- Back/cancel: register `NavigationCancelEvent` on the screen root to close the screen.

### 7. uGUI essentials when uGUI is the right choice

- **Canvas Scaler**: UI Scale Mode = Scale With Screen Size, Reference Resolution 1920 x 1080, Match = 0.5
  (starting values; 0 = match width for portrait-locked games, 1 = match height for landscape-locked).
- Anchor every element to its corner/edge; test in the Game view at 16:9, 21:9, 4:3 and a phone notch preset.
  Wrap content in a Safe Area panel that sets anchors from `Screen.safeArea`.
- Split static and frequently-changing UI into separate Canvases (a changing child rebuilds its whole Canvas).
- Untick **Raycast Target** on images and texts that are not clickable.
- Gamepad: set `EventSystem.current.SetSelectedGameObject(firstButton)` when a menu opens; Button Navigation =
  Automatic or Explicit.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `Q<Button>()` returns null | Name typo, querying in Awake before the tree exists, wrong UIDocument | Query in OnEnable, check `name` in UXML |
| Click handlers stop working after re-enabling a screen | Tree rebuilt on enable; old element references | Re-query and re-subscribe in OnEnable |
| UI tiny on phones / huge on 4K | Panel Settings Constant Pixel Size | Scale With Screen Size + reference resolution |
| Gamepad does nothing in the menu | Nothing focused, or no EventSystem / wrong input module | `Focus()` first button; add InputSystemUIInputModule |
| Clicks pass through UI into the game | Gameplay reads raw input regardless of UI | Check `EventSystem.current.IsPointerOverGameObject()` or switch to UI action map while menus are open |
| Element covers buttons invisibly | Transparent overlay still picks | `pickingMode = PickingMode.Ignore` on overlays |
| Binding never updates | Missing `[CreateProperty]` or no notification | Add attribute; raise `propertyChanged` |
| Label text allocates every frame | Setting text in Update | Update on change, or bind |
| Style rule ignored | Selector specificity or unsupported CSS property | Check UI Toolkit Debugger (Window > UI Toolkit > Debugger) matching selectors |

## Done when

- [ ] Every screen has one UIDocument sharing a Scale-With-Screen-Size Panel Settings asset.
- [ ] Element queries happen in OnEnable; every `clicked +=` has a matching `-=`.
- [ ] Game view checked at 16:9, 21:9 and a portrait/phone resolution with nothing clipped.
- [ ] Full menu flow works with mouse, keyboard only and gamepad only; focused element is visibly highlighted.
- [ ] HUD values update on change (event or binding), not by per-frame string building.
- [ ] Large lists use ListView; UI Toolkit Debugger shows no unexpected inline styles.
