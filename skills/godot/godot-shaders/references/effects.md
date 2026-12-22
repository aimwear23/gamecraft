# Shader effects for Godot 4.4+

All numeric defaults are starting values. Each block is a complete `.gdshader` file.

## 2D outline

Draws a coloured border around opaque pixels. Needs transparent padding around the sprite (at least
`outline_width` pixels), or the outline is clipped at the texture edge.

```glsl
shader_type canvas_item;

uniform vec4 outline_color : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float outline_width : hint_range(0.0, 8.0, 1.0) = 1.0;   // in texture pixels

void fragment() {
	vec4 base = COLOR;                                   // texture * modulate
	vec2 px = TEXTURE_PIXEL_SIZE * outline_width;
	float a = texture(TEXTURE, UV + vec2(px.x, 0.0)).a;
	a = max(a, texture(TEXTURE, UV - vec2(px.x, 0.0)).a);
	a = max(a, texture(TEXTURE, UV + vec2(0.0, px.y)).a);
	a = max(a, texture(TEXTURE, UV - vec2(0.0, px.y)).a);
	// diagonals give rounder corners for widths > 1
	a = max(a, texture(TEXTURE, UV + px).a);
	a = max(a, texture(TEXTURE, UV - px).a);
	a = max(a, texture(TEXTURE, UV + vec2(px.x, -px.y)).a);
	a = max(a, texture(TEXTURE, UV + vec2(-px.x, px.y)).a);
	vec4 outline = vec4(outline_color.rgb, outline_color.a * a);
	COLOR = mix(outline, base, base.a);
}
```

Toggle it per sprite (hover highlight) with `outline_width` 0/1 on a duplicated material.

## 3D dissolve with glowing edge

```glsl
shader_type spatial;
render_mode cull_disabled;                     // show inner faces while dissolving

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;
uniform sampler2D noise_tex : repeat_enable;
uniform float progress : hint_range(0.0, 1.0) = 0.0;
uniform float edge_width : hint_range(0.0, 0.2) = 0.04;
uniform vec4 edge_color : source_color = vec4(0.3, 0.8, 1.0, 1.0);
uniform float edge_energy : hint_range(0.0, 16.0) = 6.0;

void fragment() {
	float n = texture(noise_tex, UV).r;
	float cut = progress * (1.0 + edge_width) - edge_width;
	if (n < cut) {
		discard;
	}
	float edge = 1.0 - smoothstep(cut, cut + edge_width, n);
	ALBEDO = texture(albedo_tex, UV).rgb;
	EMISSION = edge_color.rgb * edge * edge_energy;    // glows with Glow enabled in the Environment
	ROUGHNESS = 0.7;
}
```

For world-space dissolve (bottom to top), replace `n` with
`n = texture(noise_tex, UV).r * 0.3 + (world_y - min_y) / height` using a varying set in `vertex()` from
`(MODEL_MATRIX * vec4(VERTEX, 1.0)).y`.

## Stylized water with depth colour and shore foam

Works in Forward+ and Mobile. Put it on a subdivided PlaneMesh (e.g. 64x64 subdivisions) so vertex waves show.

```glsl
shader_type spatial;
render_mode cull_back, specular_schlick_ggx;

uniform vec4 shallow_color : source_color = vec4(0.25, 0.75, 0.8, 0.55);
uniform vec4 deep_color : source_color = vec4(0.02, 0.18, 0.32, 0.92);
uniform vec4 foam_color : source_color = vec4(1.0);
uniform float depth_fade : hint_range(0.1, 20.0) = 3.0;     // metres until fully deep colour
uniform float foam_distance : hint_range(0.0, 2.0) = 0.35;  // metres of foam at the shore
uniform float wave_height = 0.08;
uniform float wave_scale = 0.6;
uniform float wave_speed = 1.2;
uniform float normal_scale = 0.08;
uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_texture : hint_depth_texture, filter_linear_mipmap;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.y += sin(world_pos.x * wave_scale + TIME * wave_speed)
			* cos(world_pos.z * wave_scale + TIME * wave_speed * 0.8) * wave_height;
}

void fragment() {
	vec2 uv = world_pos.xz * normal_scale;
	vec3 n1 = texture(normal_a, uv + vec2(TIME * 0.02, TIME * 0.01)).rgb;
	vec3 n2 = texture(normal_b, uv * 1.4 - vec2(TIME * 0.015, -TIME * 0.02)).rgb;
	NORMAL_MAP = normalize(mix(n1, n2, 0.5));

	// Linear depth of the opaque scene behind the water (reversed-Z safe: the projection handles it).
	float raw_depth = texture(depth_texture, SCREEN_UV).r;
	vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, raw_depth);         // Forward+ / Mobile
	// Compatibility renderer instead: vec3 ndc = vec3(SCREEN_UV, raw_depth) * 2.0 - 1.0;
	vec4 view = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	view.xyz /= view.w;
	float scene_depth = -view.z;
	float water_depth = scene_depth - (-VERTEX.z);            // VERTEX is view space in fragment()

	float t = clamp(water_depth / depth_fade, 0.0, 1.0);
	vec4 col = mix(shallow_color, deep_color, t);
	float foam = 1.0 - smoothstep(0.0, foam_distance, water_depth);

	ALBEDO = mix(col.rgb, foam_color.rgb, foam);
	ALPHA = mix(col.a, 1.0, foam);                             // writing ALPHA makes it transparent
	ROUGHNESS = mix(0.04, 0.6, foam);
	METALLIC = 0.0;
}
```

Use two different seamless normal textures (or one NoiseTexture2D with `as_normal_map = true` twice with different
seeds). Waves move only vertices, so collision/buoyancy must use the same formula in GDScript if objects float.

## Fresnel rim light (3D)

```glsl
shader_type spatial;

uniform vec4 base_color : source_color = vec4(0.4, 0.4, 0.45, 1.0);
uniform vec4 rim_color : source_color = vec4(0.4, 0.8, 1.0, 1.0);
uniform float rim_power : hint_range(0.5, 8.0) = 3.0;
uniform float rim_strength : hint_range(0.0, 8.0) = 2.0;

void fragment() {
	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), rim_power);
	ALBEDO = base_color.rgb;
	EMISSION = rim_color.rgb * fresnel * rim_strength;
	ROUGHNESS = 0.5;
}
```

As a selection highlight on any mesh, put a version that writes only `EMISSION` and `ALPHA = fresnel` with
`render_mode blend_add, unshaded;` into `material_overlay`.

## 2D shockwave (screen distortion)

Put on a `ColorRect` covering the screen inside a CanvasLayer above the game. Animate `progress` 0 to 1 with a
Tween and set `center` (0-1 screen UV) to the explosion's screen position:
`center = get_viewport().get_canvas_transform() * world_pos / get_viewport().get_visible_rect().size`.

```glsl
shader_type canvas_item;

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform vec2 center = vec2(0.5);
uniform float progress : hint_range(0.0, 1.0) = 0.0;
uniform float max_radius = 0.35;     // in screen-height units
uniform float thickness = 0.06;
uniform float strength = 0.03;

void fragment() {
	vec2 aspect = vec2(SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x, 1.0);
	vec2 to_px = (SCREEN_UV - center) * aspect;
	float dist = length(to_px);
	float radius = progress * max_radius;
	float ring = smoothstep(radius - thickness, radius, dist) * (1.0 - smoothstep(radius, radius + thickness, dist));
	vec2 offset = (dist > 0.0001 ? normalize(to_px) : vec2(0.0)) * ring * strength * (1.0 - progress);
	COLOR = texture(screen_tex, SCREEN_UV - offset / aspect);
}
```

Set the ColorRect's `mouse_filter` to Ignore so it does not block input.
