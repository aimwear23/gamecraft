---
name: raylib
description: Make games with raylib 5.5-6.x in C - window and game loop with a fixed step, textures and drawing, Camera2D and Camera3D, audio with music streaming, integer-scaled render textures for pixel art, gamepad and mouse input, CMake builds with FetchContent, and web builds with emscripten - plus notes for bindings in other languages. Use when someone says "raylib game", "raylib C", "raylib render texture upside down", "raylib pixel perfect", "raylib camera", "raylib music not playing", "raylib CMake", "raylib web build", "emscripten raylib", or "raylib-cs / pyray / raylib-rs".
---

# raylib

raylib is a small C library: open a window, then each frame poll input, update, and draw between `BeginDrawing()`
and `EndDrawing()`. There is no engine structure to fight, so the game's quality depends on a few habits: a fixed
simulation step, all world drawing into a low-resolution `RenderTexture2D` scaled by a whole number, music streams
updated every frame, assets loaded once after `InitWindow`/`InitAudioDevice`, and a loop function that can be handed
to emscripten for the web.

## Check first

- raylib version: `RAYLIB_VERSION` in `raylib.h`, the `GIT_TAG` in CMake, or the package manager entry. Written for
  **raylib 5.5 through 6.2** (6.2 is current as of late 2026; 6.0 shipped April 2026). Everything below compiles
  against the 6.2 header and uses functions that also exist in 5.5. Known differences to watch:
  - 6.0 redesigned HighDPI/fullscreen handling (`FLAG_WINDOW_HIGHDPI` must be set before `InitWindow`), moved the
    filesystem API into `rcore`, added software-renderer and memory backends, and redesigned skeletal animation
    (`ModelSkeleton`, `ModelAnimation`); check the header before using model animation code from older tutorials.
  - 6.2 redesigned `ImageDraw*()` (they take `Image *` first, mirroring screen drawing) and file functions now return
    0 on success (`ChangeDirectory` returns `int` in 6.x, `bool` in 5.5).
  - 4.x and older renamed many functions (e.g. `IsTextureValid` was `IsTextureReady`); compile errors usually mean an
    older tutorial.
- Language: this skill uses C99. For bindings (step 8) the function names and patterns are the same; types and
  naming follow the language.
- Build setup: CMake (`CMakeLists.txt`), Makefile, a package manager (vcpkg/Homebrew/apt), or prebuilt release
  binaries? Keep the project's approach; add FetchContent only for new projects.
- Linux build dependencies for the desktop backend: `libasound2-dev libx11-dev libxrandr-dev libxi-dev
  libgl1-mesa-dev libxcursor-dev libxinerama-dev libwayland-dev libxkbcommon-dev` (Debian/Ubuntu names).

## Playbook

### 1. Project layout and CMake

```
my_game/
  CMakeLists.txt
  src/main.c
  assets/          hero.png, jump.wav, theme.ogg (sample names)
```

```cmake
cmake_minimum_required(VERSION 3.20)
project(my_game C)
set(CMAKE_C_STANDARD 99)

include(FetchContent)
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)        # do not build raylib's examples
if (EMSCRIPTEN)
  set(PLATFORM Web CACHE STRING "" FORCE)          # raylib's own option for the web backend
endif()
FetchContent_Declare(raylib
  GIT_REPOSITORY https://github.com/raysan5/raylib.git
  GIT_TAG 6.2                                      # pin a release tag; match the version you target
  GIT_SHALLOW TRUE)
FetchContent_MakeAvailable(raylib)

add_executable(my_game src/main.c)
target_link_libraries(my_game PRIVATE raylib)      # raylib's target brings its system libraries/frameworks

# copy assets next to the executable so relative paths work
add_custom_command(TARGET my_game POST_BUILD
  COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_SOURCE_DIR}/assets $<TARGET_FILE_DIR:my_game>/assets)

if (EMSCRIPTEN)
  set_target_properties(my_game PROPERTIES SUFFIX ".html")
  target_link_options(my_game PRIVATE
    -sUSE_GLFW=3 -sGL_ENABLE_GET_PROC_ADDRESS=1 -sALLOW_MEMORY_GROWTH=1
    --preload-file ${CMAKE_SOURCE_DIR}/assets@/assets)  # packs assets into a .data file at /assets
endif()
```

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j
./build/my_game
```

On Windows with MSVC, `cmake --build build --config Release` and run `build\Release\my_game.exe`. To hide the console
window on Windows release builds, add `WIN32` to `add_executable` and link with `/ENTRY:mainCRTStartup` (MSVC) or
`-mwindows` (MinGW).

### 2. Complete starter: fixed step, pixel-perfect scaling, camera, audio

```c
// main.c - raylib starter: fixed step, integer-scaled render texture, Camera2D, audio
#include "raylib.h"
#include <math.h>
#ifdef __EMSCRIPTEN__
#include <emscripten/emscripten.h>
#endif

#define VIRTUAL_W 320            // starting value: logical resolution
#define VIRTUAL_H 180
#define STEP (1.0f / 60.0f)      // fixed simulation step

typedef struct { Vector2 pos, prev, vel; } Player;

static RenderTexture2D target;
static Camera2D camera;
static Player player;
static Texture2D heroTex;
static Sound jumpSnd;
static Music music;
static float acc = 0.0f;

static float ScaleFactor(void) {
    float s = fminf((float)GetScreenWidth() / VIRTUAL_W, (float)GetScreenHeight() / VIRTUAL_H);
    return s >= 1.0f ? floorf(s) : s;          // integer scale when the window is big enough
}

static Rectangle DestRect(void) {
    float s = ScaleFactor();
    float w = VIRTUAL_W * s, h = VIRTUAL_H * s;
    return (Rectangle){ floorf((GetScreenWidth() - w) / 2), floorf((GetScreenHeight() - h) / 2), w, h };
}

static Vector2 VirtualMouse(void) {
    Rectangle d = DestRect();
    Vector2 m = GetMousePosition();
    float s = ScaleFactor();
    return (Vector2){ (m.x - d.x) / s, (m.y - d.y) / s };
}

static void FixedUpdate(float dt) {
    player.prev = player.pos;
    float dx = (float)(IsKeyDown(KEY_RIGHT) || IsKeyDown(KEY_D)) - (float)(IsKeyDown(KEY_LEFT) || IsKeyDown(KEY_A));
    if (IsGamepadAvailable(0)) {
        float ax = GetGamepadAxisMovement(0, GAMEPAD_AXIS_LEFT_X);
        if (fabsf(ax) > 0.2f) dx = ax;                     // deadzone (starting value)
    }
    player.vel.x = dx * 90.0f;                             // px/s (starting value)
    player.pos.x += player.vel.x * dt;
    player.pos.y += player.vel.y * dt;
}

static void UpdateDrawFrame(void) {
    UpdateMusicStream(music);                              // must run every frame or music stutters
    if (IsKeyPressed(KEY_SPACE) || IsGamepadButtonPressed(0, GAMEPAD_BUTTON_RIGHT_FACE_DOWN)) PlaySound(jumpSnd);

    acc += fminf(GetFrameTime(), 0.25f);
    while (acc >= STEP) { FixedUpdate(STEP); acc -= STEP; }
    float alpha = acc / STEP;
    Vector2 drawPos = { player.prev.x + (player.pos.x - player.prev.x) * alpha,
                        player.prev.y + (player.pos.y - player.prev.y) * alpha };

    camera.target = (Vector2){ floorf(drawPos.x), floorf(drawPos.y) };
    Vector2 world = GetScreenToWorld2D(VirtualMouse(), camera);   // mouse in world space

    BeginTextureMode(target);
        ClearBackground(DARKBLUE);
        BeginMode2D(camera);
            DrawTexture(heroTex, (int)floorf(drawPos.x), (int)floorf(drawPos.y), WHITE);
            DrawCircleV(world, 2, GOLD);
        EndMode2D();
        DrawText("HUD", 4, 4, 10, RAYWHITE);               // after EndMode2D: screen space
    EndTextureMode();

    BeginDrawing();
        ClearBackground(BLACK);                             // letterbox bars
        Rectangle src = { 0, 0, (float)target.texture.width, -(float)target.texture.height }; // flip Y
        DrawTexturePro(target.texture, src, DestRect(), (Vector2){ 0, 0 }, 0.0f, WHITE);
    EndDrawing();
}

int main(void) {
    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_VSYNC_HINT);
    InitWindow(1280, 720, "My Game");
    SetWindowMinSize(VIRTUAL_W, VIRTUAL_H);
    SetExitKey(KEY_NULL);                                   // Esc no longer closes the window
#ifndef __EMSCRIPTEN__
    ChangeDirectory(GetApplicationDirectory());             // assets/ next to the exe, whatever the cwd
#endif
    InitAudioDevice();

    target = LoadRenderTexture(VIRTUAL_W, VIRTUAL_H);
    SetTextureFilter(target.texture, TEXTURE_FILTER_POINT);
    heroTex = LoadTexture("assets/hero.png");               // sample asset names
    jumpSnd = LoadSound("assets/jump.wav");
    music = LoadMusicStream("assets/theme.ogg");
    PlayMusicStream(music);

    camera = (Camera2D){ .offset = { VIRTUAL_W / 2.0f, VIRTUAL_H / 2.0f }, .target = { 0, 0 }, .rotation = 0.0f, .zoom = 1.0f };
    player = (Player){ .pos = { 0, 0 } };
    player.prev = player.pos;

#ifdef __EMSCRIPTEN__
    emscripten_set_main_loop(UpdateDrawFrame, 0, 1);       // browser drives the loop
#else
    int hz = GetMonitorRefreshRate(GetCurrentMonitor());
    SetTargetFPS(hz > 0 ? hz : 60);                         // cap in case the driver ignores vsync
    while (!WindowShouldClose()) UpdateDrawFrame();
#endif

    UnloadMusicStream(music);
    UnloadSound(jumpSnd);
    UnloadTexture(heroTex);
    UnloadRenderTexture(target);
    CloseAudioDevice();
    CloseWindow();
    return 0;
}
```

Why each piece:
- `SetConfigFlags` must come before `InitWindow`; flags set later need `SetWindowState`.
- Load textures only after `InitWindow` (needs the GL context) and sounds only after `InitAudioDevice`.
- `RenderTexture2D` contents are stored bottom-up (OpenGL), so the source rectangle uses a **negative height** to
  draw it the right way up. Forgetting this is the classic "my game is upside down".
- `TEXTURE_FILTER_POINT` is the default for loaded textures, but set it explicitly on the render texture so
  scaling stays crisp.
- `UpdateMusicStream` refills the stream buffer; call it every frame while music plays.
- `LoadSoundAlias(jumpSnd)` gives extra voices of the same sample for overlapping plays (5.0+).
- Interpolating `prev`/`pos` with `alpha` keeps motion smooth on 120/144 Hz displays while gameplay runs at 60 Hz.

### 3. Drawing and textures

- Sprite sheet frame: `DrawTextureRec(sheet, (Rectangle){ frame * 16.0f, 0, 16, 16 }, pos, WHITE);` flip by
  passing a negative width in the source rectangle.
- Rotation/scale around the centre: `DrawTexturePro(tex, src, (Rectangle){ x, y, w, h }, (Vector2){ w / 2, h / 2 },
  angleDegrees, WHITE);` (dest x, y is where the origin lands).
- Draw order is call order; there is no depth sorting in 2D. Sort entities by y yourself for top-down games.
- Use `Font f = LoadFontEx("assets/font.ttf", 16, NULL, 0)` for custom fonts; for pixel fonts load at the native
  size and set `SetTextureFilter(f.texture, TEXTURE_FILTER_POINT)`.
- Check loads: `if (!IsTextureValid(tex)) { TraceLog(LOG_ERROR, "missing hero.png"); }`.

### 4. Camera2D

```c
camera.offset = (Vector2){ VIRTUAL_W / 2.0f, VIRTUAL_H / 2.0f };   // screen point the target maps to
camera.target = player.pos;                                         // world point to follow
camera.zoom = 1.0f;                                                  // >1 zooms in
// clamp to level bounds (levelW/levelH from the user's map)
camera.target.x = fmaxf(VIRTUAL_W / 2.0f, fminf(camera.target.x, levelW - VIRTUAL_W / 2.0f));
camera.target.y = fmaxf(VIRTUAL_H / 2.0f, fminf(camera.target.y, levelH - VIRTUAL_H / 2.0f));
```

Smooth follow, frame-rate independent: `camera.target.x += (player.pos.x - camera.target.x) * (1 - expf(-8 * dt));`
(8 = stiffness, starting value). Convert positions with `GetScreenToWorld2D`/`GetWorldToScreen2D`; when rendering
into a render texture, pass **virtual** mouse coordinates as the starter does.

### 5. Camera3D

```c
Camera3D cam3 = {
    .position = { 8.0f, 6.0f, 8.0f }, .target = { 0.0f, 1.0f, 0.0f }, .up = { 0.0f, 1.0f, 0.0f },
    .fovy = 45.0f, .projection = CAMERA_PERSPECTIVE };
Model model = LoadModel("assets/level.glb");          // .glb/.gltf, .obj, .iqm, .vox, .m3d

// per frame
UpdateCamera(&cam3, CAMERA_ORBITAL);                  // built-in modes: FREE, ORBITAL, FIRST_PERSON, THIRD_PERSON; CUSTOM = you move it
BeginDrawing();
    ClearBackground(RAYWHITE);
    BeginMode3D(cam3);
        DrawModel(model, (Vector3){ 0, 0, 0 }, 1.0f, WHITE);
        DrawGrid(20, 1.0f);
    EndMode3D();
    DrawFPS(10, 10);                                  // 2D overlay after EndMode3D
EndDrawing();
// shutdown: UnloadModel(model);
```

For a game camera write position/target yourself each frame and keep `CAMERA_CUSTOM` (UpdateCamera does nothing in
that mode). Picking: `GetScreenToWorldRay(GetMousePosition(), cam3)` with `GetRayCollisionMesh`/`GetRayCollisionBox`.

### 6. Input

- Held: `IsKeyDown`; one-shot: `IsKeyPressed` (once per press), `IsKeyPressedRepeat` for text-field style repeats.
- Mouse: `IsMouseButtonPressed(MOUSE_BUTTON_LEFT)`, `GetMouseWheelMove()`.
- Gamepad: check `IsGamepadAvailable(0)` every frame (hot-plug), `GAMEPAD_BUTTON_RIGHT_FACE_DOWN` is A/Cross,
  `GetGamepadAxisMovement(0, GAMEPAD_AXIS_LEFT_X)` returns -1..1; apply your own deadzone.
- `IsKeyPressed` is per rendered frame. With several fixed steps per frame, read one-shot input in `UpdateDrawFrame`
  (as the starter does for jump) or buffer it into a flag consumed by the next fixed step.
- `SetExitKey(KEY_NULL)` so Esc can open a pause menu instead of quitting.

### 7. Web build with emscripten

```bash
# once: install and activate the emsdk, then in each shell: source ./emsdk_env.sh
emcmake cmake -S . -B build-web -DCMAKE_BUILD_TYPE=Release
cmake --build build-web -j
emrun build-web/my_game.html          # or: python3 -m http.server -d build-web
```

- Use `emscripten_set_main_loop(UpdateDrawFrame, 0, 1)` (as in the starter) rather than a `while` loop; a blocking
  loop freezes the tab unless built with `-sASYNCIFY`, which costs size and speed.
- `--preload-file assets@/assets` bundles files into `my_game.data`; paths in code stay `assets/...`.
- Browsers block audio until a user gesture: show a title screen and start music after the first click or key
  press, and test sound in Chrome, Firefox and Safari.
- `-sGL_ENABLE_GET_PROC_ADDRESS=1` is required with recent emscripten versions for raylib's GL loader.
- Ship `my_game.html`, `.js`, `.wasm` and `.data` together (rename the html to `index.html` for itch.io and zip
  the folder contents). raylib 6.0 also has an experimental direct-emscripten backend without GLFW; stay on
  `PLATFORM=Web` unless you need it.

### 8. Bindings

The same API exists in many languages; function names match the C ones with language-style casing:
- C#: `Raylib-cs` (NuGet). Python: `pip install raylib`, `import pyray as rl` for a Pythonic layer.
- Rust: `raylib` crate (safe wrapper; check which raylib version the crate bundles). Go: `raylib-go`.
- Odin: `vendor:raylib` ships with the compiler. Zig: `raylib-zig`. Nim: `naylib`.
Bindings often lag the C release by weeks to months: read the binding's README for its raylib version and use that
version's API, not the newest C header.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Render texture draws upside down | OpenGL stores it bottom-up | Negative source height in `DrawTexturePro` |
| Pixel art blurry or uneven when scaled | Linear filter, or fractional scale | `TEXTURE_FILTER_POINT`; integer scale; floor positions |
| Segfault or blank texture on load | Loading before `InitWindow` | Load after `InitWindow` |
| Assets not found when double-clicking the exe | Working directory is not the exe folder | `ChangeDirectory(GetApplicationDirectory())`; copy assets post-build |
| Music stutters or stops | `UpdateMusicStream` not called every frame | Call it at the top of each frame |
| Same sound cuts itself off | One `Sound` played repeatedly | `LoadSoundAlias` pool |
| Game speed depends on monitor | Movement per frame | Fixed step with `GetFrameTime()` accumulator |
| Jump press sometimes lost | `IsKeyPressed` read inside fixed steps | Read once per frame, buffer it |
| Web build freezes the tab | `while (!WindowShouldClose())` on the web | `emscripten_set_main_loop` |
| Web build: GL function errors at startup | Missing `-sGL_ENABLE_GET_PROC_ADDRESS=1` | Add the link flag |
| Mouse picks the wrong spot with a render texture | Using window mouse coords in virtual space | Convert with the dest rect and scale (`VirtualMouse`) |
| Tutorial code does not compile | Function renamed between raylib versions | Check names in your version's `raylib.h` |

## Done when

- [ ] The raylib version is pinned (CMake tag or package version) and all calls exist in that version's header.
- [ ] Desktop build runs from a double-click (assets found) on each target OS.
- [ ] Pixel art is crisp and the right way up at several window sizes, including fullscreen.
- [ ] Gameplay speed is identical at 60 Hz and 144 Hz; one-shot input never drops.
- [ ] Music loops without gaps; overlapping effects do not cut each other off.
- [ ] Every `Load*` has a matching `Unload*` before `CloseWindow()`.
- [ ] If the web is a target: the emscripten build runs from a local server and from the itch.io upload.
