---
name: godot-shaders
description: Write Godot 4 shaders in the Godot shading language - canvas_item for 2D and spatial for 3D, uniforms with hints, setting parameters from GDScript, per-instance and global uniforms, and ready effects (hit flash, dissolve, outline, water, rim light, screen distortion), plus when to use VisualShader. Use when "make a hit flash shader", "dissolve effect", "sprite outline", "water shader in Godot", "shader parameter not changing", "all enemies flash at once", "convert Godot 3 shader", or "write a .gdshader".
---

# Shaders in Godot 4

Godot shaders are GLSL-like `.gdshader` files with a `shader_type` and entry functions (`vertex`, `fragment`,
`light`). The one idea: keep the shader small and data-driven through **uniforms**, and decide up front whether
each parameter is shared (material uniform), per object (instance uniform or unique material), or world-wide
(global uniform).

## Check first

- Written for **Godot 4.4+**. 4.3 switched 3D to reversed-Z depth (matters only if you read the depth texture,
  see the water shader in the references). 4.5 adds stencil support and the export-time shader baker; 4.6 changes
  glow to apply before tonemapping (scenes may look different; shaders stay valid).
- Renderer: Project Settings > Rendering > Renderer (`Forward+`, `Mobile`, `Compatibility`). Web and many low-end
  devices use Compatibility (OpenGL/WebGL 2): no compute, more limited screen/depth reads.
- Godot 3 shaders need renames (`hint_color` to `source_color`, `SCREEN_TEXTURE` to a
  `hint_screen_texture` sampler, `WORLD_MATRIX` to `MODEL_MATRIX`); see the table in `godot-gdscript-style`'s
  references.
- Find existing shaders (`*.gdshader`, `*.gdshaderinc`, VisualShader `.tres`) and reuse their uniform naming.

## Playbook

### 1. File skeletons

```glsl
// res://shaders/example_2d.gdshader
shader_type canvas_item;
render_mode blend_mix;        // default; blend_add for glows, unshaded to ignore 2D lights

void vertex() {
	// VERTEX is in local pixel space; UV, COLOR available
}

void fragment() {
	// COLOR arrives as texture colour * modulate; write COLOR to output
}
```

```glsl
// res://shaders/example_3d.gdshader
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

void vertex() {
	// VERTEX/NORMAL in model space here
}

void fragment() {
	ALBEDO = vec3(0.8);
	ROUGHNESS = 0.6;
	// Writing ALPHA makes the material transparent (sorted, more expensive)
}
```

Apply: on a `CanvasItem`/`MeshInstance3D`, set Material (or Material Override / Surface Material) to a new
`ShaderMaterial` and assign the shader. Shared code goes in `.gdshaderinc` files with `#include "res://..."`.

### 2. Uniforms and hints

```glsl
uniform vec4 tint : source_color = vec4(1.0);           // colour picker, sRGB-correct
uniform float amount : hint_range(0.0, 1.0, 0.01) = 0.0;
uniform sampler2D noise_tex : repeat_enable, filter_linear;
uniform sampler2D normal_tex : hint_normal;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform sampler2D depth_tex : hint_depth_texture;          // spatial only
instance uniform float flash : hint_range(0.0, 1.0) = 0.0;  // per instance; 2D too on newer versions (step 3)
global uniform vec3 player_position;                        // defined in Project Settings > Shader Globals
group_uniforms Waves;                                       // groups in the inspector
uniform float wave_speed = 1.0;
group_uniforms;
```

Colour uniforms without `source_color` are treated as linear and look washed out or too dark.

### 3. Set parameters from GDScript

```gdscript
@onready var _sprite: Sprite2D = $Sprite2D
var _mat: ShaderMaterial

func _ready() -> void:
	# Each enemy needs its own copy, or every enemy flashes together.
	_mat = (_sprite.material as ShaderMaterial).duplicate()
	_sprite.material = _mat

func flash() -> void:
	var tween := create_tween()
	tween.tween_method(func(v: float) -> void: _mat.set_shader_parameter(&"flash_amount", v), 1.0, 0.0, 0.15)
```

Ways to make a parameter per-object, cheapest first:
1. 3D: `instance uniform` + `mesh.set_instance_shader_parameter(&"flash", 1.0)`; no material copies, batches well.
2. 2D: `instance uniform` + `sprite.set_instance_shader_parameter(...)` where `CanvasItem` has that method (checked on
   4.8). Otherwise pass data through `modulate`/`self_modulate` (arrives in `COLOR`) when one colour or float is enough.
3. Enable **Local to Scene** on the material resource (each scene instance gets its own copy), or `duplicate()` in
   code as above.

Global uniforms (wind, player position for grass bending): add them in Project Settings > Shader Globals, then
`RenderingServer.global_shader_parameter_set(&"player_position", global_position)` every frame from one place.

### 4. Hit flash (2D)

```glsl
shader_type canvas_item;

uniform vec4 flash_color : source_color = vec4(1.0);
uniform float flash_amount : hint_range(0.0, 1.0) = 0.0;

void fragment() {
	COLOR.rgb = mix(COLOR.rgb, flash_color.rgb, flash_amount);   // alpha untouched, so the silhouette stays
}
```

For 3D, put a flash shader in the mesh's `material_overlay` (keeps the original material) and drive an
`instance uniform`.

### 5. Dissolve (2D)

```glsl
shader_type canvas_item;

uniform sampler2D noise_tex : repeat_enable;   // NoiseTexture2D + FastNoiseLite, same size as the sprite or larger
uniform float progress : hint_range(0.0, 1.0) = 0.0;   // 0 = intact, 1 = gone
uniform float edge_width : hint_range(0.0, 0.3) = 0.06;
uniform vec4 edge_color : source_color = vec4(1.0, 0.55, 0.1, 1.0);

void fragment() {
	float n = texture(noise_tex, UV).r;
	float cut = progress * (1.0 + edge_width) - edge_width;   // fully gone exactly at progress = 1
	if (n < cut) {
		discard;
	}
	float edge = 1.0 - smoothstep(cut, cut + edge_width, n);
	COLOR.rgb = mix(COLOR.rgb, edge_color.rgb, edge);
}
```

Drive `progress` with a Tween, then `queue_free()` when it reaches 1. For sprite sheets, `UV` covers the whole
sheet; sample noise with a separate scale uniform if the pattern looks too fine.

### 6. More effects

Outline (2D), 3D dissolve with emissive edge, stylized water with depth foam, fresnel rim light, and a 2D
screen-space shockwave are in [references/effects.md](references/effects.md).

### 7. VisualShader or text?

| Choose | When |
|---|---|
| VisualShader | Artists iterate on look; node previews help; simple material logic |
| Text `.gdshader` | Loops, many branches, includes, code review in git diffs, effects shared across many materials |

VisualShader `.tres` files diff poorly. The visual editor can show its generated code, which can be copied into a
`.gdshader` when an effect outgrows the graph. `StandardMaterial3D` can be converted with the resource menu's
**Convert to ShaderMaterial** to start from Godot's own code.

### 8. Performance notes

- `discard` and `ALPHA` disable some optimizations; prefer `ALPHA_SCISSOR_THRESHOLD` for cutouts in 3D.
- Reading `hint_screen_texture` in 2D copies the screen; many such sprites in one frame cost a copy each unless
  grouped with a `BackBufferCopy` node.
- First-use shader compile stutter: 4.4+ precompiles pipelines (ubershaders) to reduce it; for exports enable the
  shader baker in the export preset (4.5+) and show a short warm-up scene that renders every material once.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| All enemies flash together | One shared ShaderMaterial | Instance uniform, Local to Scene, or `duplicate()` |
| `set_shader_parameter` has no effect | Name typo or set on a different material (override vs surface) | Match the uniform name exactly; check which material slot is used |
| Colours look washed out / too dark | Colour uniform missing `source_color` | Add `: source_color` |
| Outline cut off at sprite edge | No transparent padding around the frame | Add 1-2 px padding in the texture or atlas |
| Outline shows neighbour frames from sheet | Sampling outside the frame region | Pad frames, or clamp UVs to the region passed as a uniform |
| Water depth/foam wrong after upgrade | Reversed-Z in 4.3+ or Compatibility renderer | Use the NDC formula for your renderer (references) |
| 3D refraction/water shows no scene behind it | Screen and depth textures hold the opaque pass; an opaque material is drawn inside that pass | Make the material transparent (write `ALPHA`) so it draws after opaque objects |
| Godot 3 shader errors (`hint_color`, `SCREEN_TEXTURE`) | Renamed in 4.0 | Apply the rename table |
| Shader works in editor, black on Web | Feature not in Compatibility renderer | Test with the Compatibility renderer; simplify |

## Done when

- [ ] Shader compiles with no errors in the shader editor for the renderer the game ships with.
- [ ] Every colour uniform has `source_color`; tunables have `hint_range` and sensible defaults.
- [ ] Per-object parameters do not leak between instances.
- [ ] Parameters are driven from code by exact uniform names (or via instance/global uniforms).
- [ ] Effect checked on the target renderer (Compatibility for Web/mobile builds).
