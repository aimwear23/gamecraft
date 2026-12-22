---
name: godot-ui
description: Build Godot 4 game UI that scales and works with mouse, keyboard and gamepad - Control anchors and containers, size flags, a project-wide Theme with type variations, focus and focus neighbours for controller navigation, pause menus, stretch mode and aspect settings for any resolution, and RichTextLabel effects. Use when "UI doesn't scale", "menu not working with gamepad/controller", "buttons overlap at other resolutions", "make a theme", "HUD layout", "pause menu", "pixel art UI scaling", "typewriter text", or "clicks don't reach the button".
---

# Game UI in Godot 4

Control nodes lay themselves out; the bugs come from fighting that system with hand-placed positions. The one
idea: let **containers** place children, use **anchors** only for the container roots, put every colour, font and
margin in one **Theme**, and give every menu an initial focus so a gamepad can drive it.

## Check first

- Written for **Godot 4.4+**. 4.5 adds `FoldableContainer` and screen-reader support (AccessKit, experimental);
  4.6 separates mouse/touch focus from keyboard/gamepad focus visuals; 4.7 adds a `VirtualJoystick` node and
  `RichTextLabel` font-relative images (`[img height=1em]`).
- Read `project.godot` `[display]`: `window/size/viewport_width/height`, `window/stretch/mode`,
  `window/stretch/aspect`, `window/stretch/scale_mode`. Decide them (step 1) before laying out anything.
- Check `[gui]` `theme/custom` for an existing project theme and reuse it.
- Check the Input Map: `ui_accept`, `ui_cancel`, `ui_up/down/left/right` drive built-in focus navigation and
  include gamepad bindings by default. Do not delete them.

## Playbook

### 1. Resolution and stretch

| Game | `stretch/mode` | `stretch/aspect` | `scale_mode` | Base size (starting value) |
|---|---|---|---|---|
| HD 2D/3D, any art | `canvas_items` | `expand` | `fractional` | 1920x1080 or 1280x720 |
| Pixel art, crisp pixels | `viewport` | `keep` (black bars) or `expand` | `integer` | 320x180 / 640x360 |
| Pixel art game + smooth HD UI | `canvas_items` for the window; render the game in a SubViewport | `expand` | `fractional` | 1920x1080 |

```ini
[display]

window/size/viewport_width=1920
window/size/viewport_height=1080
window/stretch/mode="canvas_items"
window/stretch/aspect="expand"
```

With `expand`, extra space goes to the sides or top/bottom, so anchor HUD pieces to edges (step 2) instead of
assuming a fixed size. Test at 16:9, 16:10, 21:9 and 4:3 by resizing the running window.

### 2. Anchors for roots, containers for everything inside

```
HUD (CanvasLayer)                         layer 1, so world cameras do not move it
└── Root (Control)                        anchors preset Full Rect, mouse_filter Ignore
    ├── TopLeft (MarginContainer)         anchors Top Left; theme margins 24
    │   └── HBoxContainer
    │       ├── HeartIcon (TextureRect)   expand_mode Ignore Size, stretch_mode Keep Aspect Centered
    │       └── HealthBar (ProgressBar)   custom_minimum_size (200, 0), size_flags_vertical Shrink Center
    └── BottomCenter (PanelContainer)     anchors Center Bottom, grow_horizontal Both, grow_vertical Begin
        └── Label
```

- Set anchors with the toolbar's Anchor preset menu (or `set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)`).
- Inside a container, a child's position and size are controlled by the container; edit
  `size_flags_horizontal/vertical` (`SIZE_FILL`, `SIZE_EXPAND_FILL`, `SIZE_SHRINK_CENTER`) and
  `custom_minimum_size` instead.
- Containers to know: `VBoxContainer`/`HBoxContainer` (rows/columns), `GridContainer` (inventory),
  `MarginContainer` (padding), `PanelContainer` (background panel), `CenterContainer`, `ScrollContainer`,
  `AspectRatioContainer`, `FlowContainer`, `FoldableContainer` (4.5+).
- Decorative full-screen Controls must have `mouse_filter = MOUSE_FILTER_IGNORE`, or they swallow clicks meant
  for the game or buttons beneath.

### 3. One project Theme

1. Create `res://ui/theme.tres` (New Resource > Theme) and set Project Settings > GUI > Theme > Custom to it.
2. In the Theme editor add types (`Button`, `Label`, `PanelContainer`, `ProgressBar`) and set fonts, font sizes,
   colours, StyleBoxes (`StyleBoxFlat` with corner radius and content margins).
3. For variants (big title, danger button), add a **type variation**: Theme editor > Add Type > name `TitleLabel`,
   base type `Label`. On the node set `theme_type_variation = &"TitleLabel"`.
4. Set Project Settings > GUI > Theme > Custom Font for the default font (and enable MSDF on the font import for
   text that scales a lot).

Per-node tweaks in code only when dynamic:

```gdscript
label.add_theme_color_override(&"font_color", Color.RED)
label.add_theme_font_size_override(&"font_size", 48)
label.remove_theme_color_override(&"font_color")
```

### 4. Focus and gamepad navigation

```gdscript
class_name MainMenu
extends Control

@onready var _play: Button = %PlayButton
@onready var _options: Button = %OptionsButton
@onready var _quit: Button = %QuitButton

func _ready() -> void:
	_play.pressed.connect(_on_play)
	_quit.pressed.connect(get_tree().quit)
	visibility_changed.connect(_on_visibility_changed)
	_play.grab_focus.call_deferred()          # deferred: focus after the layout settles

func _on_visibility_changed() -> void:
	if is_visible_in_tree():
		_play.grab_focus.call_deferred()

func _on_play() -> void:
	get_tree().change_scene_to_file("res://levels/level_1.tscn")   # sample path
```

- Buttons in a `VBoxContainer` navigate up/down automatically. For irregular layouts set
  `focus_neighbor_top/bottom/left/right` (NodePaths) and `focus_next`/`focus_previous` for Tab order.
- Wrap-around: set the last button's `focus_neighbor_bottom` to the first button and vice versa.
- Non-interactive Controls should have `focus_mode = FOCUS_NONE`; interactive custom controls `FOCUS_ALL`.
- Give the theme a visible `focus` StyleBox on Button; without one, gamepad users cannot see where they are.
  (4.6+ shows the focus style for keyboard/gamepad focus and not for mouse clicks.)
- Every screen that opens must grab focus on something, and closing a submenu must return focus to the button that
  opened it.

### 5. Pause menu

```gdscript
# pause_menu.gd on a Control inside a CanvasLayer; Process > Mode = Always
extends Control

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	hide()

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"pause"):         # add a "pause" action (Esc, gamepad Start)
		_set_paused(not get_tree().paused)
		get_viewport().set_input_as_handled()

func _set_paused(paused: bool) -> void:
	get_tree().paused = paused
	visible = paused
	if paused:
		%ResumeButton.grab_focus()
```

Nodes with the default `PROCESS_MODE_INHERIT` under a paused tree stop; the menu runs because it is `ALWAYS`.
Give gameplay nodes `PROCESS_MODE_PAUSABLE` explicitly only if their parent is `ALWAYS`.

### 6. Responsive tweaks

- Safe area on phones: read `DisplayServer.get_display_safe_area()` and add the inset to the root
  MarginContainer's theme margins.
- UI scale option: expose a setting that changes `get_tree().root.content_scale_factor` (e.g. 0.75-1.5).
- Long translated strings: let Labels wrap (`autowrap_mode = TextServer.AUTOWRAP_WORD_SMART`) inside containers
  with a minimum width, or use `text_overrun_behavior` to ellipsize.

### 7. RichTextLabel

```gdscript
@onready var _dialog: RichTextLabel = %DialogText

func show_line(bbcode: String, chars_per_second: float = 40.0) -> void:
	_dialog.bbcode_enabled = true
	_dialog.text = bbcode                            # e.g. "[b]Guard:[/b] The [color=gold]key[/color] is gone."
	_dialog.visible_ratio = 0.0
	var duration: float = _dialog.get_total_character_count() / chars_per_second
	var tween := create_tween()
	tween.tween_property(_dialog, "visible_ratio", 1.0, duration)
```

- Links: `[url=shop]Open shop[/url]` and `meta_clicked.connect(func(meta: Variant) -> void: ...)`.
- `fit_content = true` makes the label grow with its text inside containers.
- Built-in effects: `[wave]`, `[shake]`, `[rainbow]`, `[pulse]`, `[tornado]`, `[fade]`.
- Custom effect:

```gdscript
@tool
class_name RichTextJitter
extends RichTextEffect

var bbcode: String = "jitter"      # use as [jitter amp=2]text[/jitter]

func _process_custom_fx(char_fx: CharFXTransform) -> bool:
	var amp: float = char_fx.env.get("amp", 1.5)
	char_fx.offset = Vector2(randf_range(-amp, amp), randf_range(-amp, amp))
	return true
```

Add the effect resource to the label's `custom_effects` array.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Buttons do not react to clicks | A full-screen Control above them has `mouse_filter` Stop | Set decorative/root Controls to Ignore |
| Child size/position resets | Child of a container | Use size flags and `custom_minimum_size` |
| UI stretched or cut off at other aspect ratios | Fixed positions, `aspect` keep with edge-placed HUD | Anchors + `expand`; test several window sizes |
| Pixel UI blurry | `canvas_items` with fractional scale for pixel art | `viewport` mode + `integer` scale_mode, Nearest filter |
| Gamepad does nothing in menus | No control has focus | `grab_focus.call_deferred()` when the menu opens |
| Focus jumps to odd buttons | Automatic neighbour guess in custom layouts | Set focus neighbours explicitly |
| Can't see focused button | Theme has an empty `focus` StyleBox | Add a visible focus StyleBox |
| Menu frozen while paused | Menu inherits pause | `process_mode = PROCESS_MODE_ALWAYS` |
| Theme changes ignored on one node | Local override on that node | Clear overrides (revert arrow) or use a type variation |
| HUD moves with the camera | HUD not under a CanvasLayer | Put it in a CanvasLayer |

## Done when

- [ ] Stretch mode/aspect are set for the game's art style; UI looks right at 16:9, 21:9 and 4:3.
- [ ] Layout uses containers; only container roots use anchors; no overlapping at small sizes.
- [ ] Colours, fonts and margins come from the project Theme (variations for special cases).
- [ ] Every menu is fully usable with a gamepad alone: initial focus, visible focus style, sensible neighbours, back
      with `ui_cancel`.
- [ ] Pause menu works while the tree is paused and returns focus correctly.
