---
name: love2d
description: Make 2D games in LÖVE (Love2D) 11.5 with Lua - conf.lua, callbacks, dt and fixed-step movement, love.graphics transforms and cameras, canvases for pixel-perfect integer scaling, quads and sprite batches, audio sources, gamepad input, love.filesystem saves, and packaging as .love and fused executables. Use when someone says "LÖVE game", "love2d", "love.update dt", "pixel art blurry in love2d", "love2d camera", "love2d save game", "love.filesystem", "make a .love file", "love2d exe", or "fused game".
---

# LÖVE 11.5

LÖVE runs your `main.lua`, calling `love.load` once and then `love.update(dt)` and `love.draw()` every frame. Good
LÖVE games keep update and draw strictly separate, scale all movement by `dt`, render the world into a small
canvas that is then scaled by a whole number, and write saves only through `love.filesystem` (the only writable
location LÖVE allows).

## Check first

- LÖVE version: `t.version` in `conf.lua`, or run `love --version`. Written for **LÖVE 11.5** (the current stable
  release; 11.x API is stable since 11.0). LÖVE 12 is in development and changes several APIs (e.g. new
  `love.graphics` features, filesystem and audio changes); do not mix 12.0 wiki examples into an 11.x project. Check
  that wiki pages you rely on are not marked "Available since LÖVE 12.0". For 0.10.x projects, colours were 0-255
  (11.0 uses 0-1) and many functions were renamed; port deliberately.
- Lua dialect: LÖVE uses LuaJIT (Lua 5.1 semantics plus some 5.2 extensions). No integer division operator `//`,
  no `goto` restrictions beyond LuaJIT's, `#` on tables with holes is undefined.
- Existing structure: libraries in `lib/` (common: a class library, a tween library, a camera or gamestate
  module)? Follow them rather than adding parallel systems.
- Resolution and art style come from the user's assets. Starting value if none: 320x180 pixel art in a 1280x720
  window.

## Playbook

### 1. conf.lua

```lua
-- conf.lua (runs before main.lua and before modules load)
function love.conf(t)
    t.identity = "my_game"           -- save folder name; set it or saves go to a generic folder
    t.version = "11.5"               -- warns players running a different LÖVE version
    t.console = false                -- true attaches a console on Windows (handy for print debugging)

    t.window.title = "My Game"
    t.window.width = 1280            -- starting value: 4x a 320x180 canvas
    t.window.height = 720
    t.window.resizable = true
    t.window.minwidth = 320
    t.window.minheight = 180
    t.window.vsync = 1
    t.window.highdpi = false         -- true on macOS retina only if you handle DPI scale yourself

    t.modules.physics = false        -- disable modules you do not use (faster startup)
    t.modules.video = false
end
```

### 2. main.lua skeleton with a pixel-perfect canvas

```lua
-- main.lua
local VIRTUAL_W, VIRTUAL_H = 320, 180       -- starting value: logical resolution
local canvas, scale, offsetX, offsetY

local function updateScale()
    local w, h = love.graphics.getDimensions()
    scale = math.max(1, math.floor(math.min(w / VIRTUAL_W, h / VIRTUAL_H)))  -- integer: crisp pixels
    offsetX = math.floor((w - VIRTUAL_W * scale) / 2)
    offsetY = math.floor((h - VIRTUAL_H * scale) / 2)
end

function love.load()
    love.graphics.setDefaultFilter("nearest", "nearest")   -- before loading any image or font
    love.graphics.setLineStyle("rough")                    -- pixel-crisp lines
    canvas = love.graphics.newCanvas(VIRTUAL_W, VIRTUAL_H)
    updateScale()

    Assets = {
        player = love.graphics.newImage("assets/player.png"),
        font = love.graphics.newFont("assets/pixel.ttf", 8),     -- sample asset names
        jump = love.audio.newSource("assets/sfx/jump.ogg", "static"),
        music = love.audio.newSource("assets/music/theme.ogg", "stream"),
    }
    love.graphics.setFont(Assets.font)
    Assets.music:setLooping(true)
    Assets.music:setVolume(0.5)                                  -- starting value
    Assets.music:play()
end

function love.resize(w, h)
    updateScale()
end

function love.update(dt)
    dt = math.min(dt, 1 / 20)      -- clamp: dragging the window or a hitch must not teleport objects
    Game.update(dt)
end

function love.draw()
    love.graphics.setCanvas(canvas)
    love.graphics.clear(0.1, 0.1, 0.15, 1)
    Game.draw()                    -- everything in virtual 320x180 coordinates
    love.graphics.setCanvas()

    love.graphics.clear(0, 0, 0, 1) -- letterbox colour
    love.graphics.setColor(1, 1, 1, 1)
    love.graphics.draw(canvas, offsetX, offsetY, 0, scale, scale)
end

-- convert window coordinates (mouse/touch) to virtual coordinates
function toVirtual(x, y)
    return (x - offsetX) / scale, (y - offsetY) / scale
end
```

`setColor` is global state and also tints images: reset it to `1, 1, 1, 1` after drawing coloured shapes, or
sprites drawn afterwards come out tinted. Colours are 0-1 floats in 11.x (`love.math.colorFromBytes(r, g, b)` if
you have 0-255 values).

### 3. Movement with dt, or a fixed step

```lua
local player = { x = 32, y = 32, vx = 0, vy = 0, speed = 90, onGround = false }   -- starting values

function Game.update(dt)
    local dx = 0
    if love.keyboard.isDown("left", "a") then dx = dx - 1 end
    if love.keyboard.isDown("right", "d") then dx = dx + 1 end
    player.vx = dx * player.speed
    player.vy = math.min(player.vy + 900 * dt, 400)   -- gravity, capped fall speed (starting values)
    player.x = player.x + player.vx * dt
    player.y = player.y + player.vy * dt
end
```

Jumps and other one-shot actions belong in the event callback, not in `isDown` polling:

```lua
function love.keypressed(key, scancode, isrepeat)
    if isrepeat then return end
    if key == "space" and player.onGround then
        player.vy = -300
        Assets.jump:clone():play()   -- clone: overlapping plays instead of restarting one source
    elseif key == "escape" then
        love.event.quit()
    end
end
```

Fixed step for deterministic physics (accumulator inside `love.update`; drawing still happens once per frame):

```lua
local STEP, acc = 1 / 60, 0
function love.update(dt)
    acc = acc + math.min(dt, 0.25)
    while acc >= STEP do
        Game.fixedUpdate(STEP)
        acc = acc - STEP
    end
end
```

### 4. Transforms and a camera

```lua
local camera = { x = 0, y = 0 }

function Game.draw()
    love.graphics.push()
    love.graphics.translate(-math.floor(camera.x), -math.floor(camera.y))  -- floor: no sub-pixel shimmer
    drawWorld()
    love.graphics.pop()
    drawHUD()                      -- after pop: screen-space, does not scroll
end

function Game.updateCamera(dt, levelW, levelH)
    local tx = player.x - VIRTUAL_W / 2
    local ty = player.y - VIRTUAL_H / 2
    local k = 1 - math.exp(-8 * dt)                 -- smoothing (starting value), frame-rate independent
    camera.x = camera.x + (tx - camera.x) * k
    camera.y = camera.y + (ty - camera.y) * k
    camera.x = math.max(0, math.min(camera.x, levelW - VIRTUAL_W))
    camera.y = math.max(0, math.min(camera.y, levelH - VIRTUAL_H))
end
```

Rotate or scale a sprite around its centre with the draw origin, not with transforms:
`love.graphics.draw(img, x, y, angle, sx, sy, img:getWidth() / 2, img:getHeight() / 2)`. Flip horizontally with
`sx = -1`. Every `push` needs a matching `pop` in the same frame, or the stack overflows after a few seconds.

Mouse in world space: `local vx, vy = toVirtual(love.mouse.getPosition())`, then add `camera.x`, `camera.y`.

### 5. Sprite sheets, quads, batches

```lua
local function makeQuads(image, fw, fh)
    local quads, iw, ih = {}, image:getDimensions()
    for y = 0, ih - fh, fh do
        for x = 0, iw - fw, fw do
            quads[#quads + 1] = love.graphics.newQuad(x, y, fw, fh, iw, ih)
        end
    end
    return quads
end

-- in love.load:
runQuads = makeQuads(Assets.player, 16, 16)             -- frame size from the user's sheet
-- in drawWorld:
local frame = 1 + math.floor(love.timer.getTime() * 10) % #runQuads
love.graphics.draw(Assets.player, runQuads[frame], math.floor(player.x), math.floor(player.y))
```

Tile maps and particle-heavy scenes: a `SpriteBatch` sends thousands of quads in one draw call.

```lua
local batch = love.graphics.newSpriteBatch(tilesImage, 4096, "static")   -- rebuild only when the map changes
for ty = 1, mapH do
    for tx = 1, mapW do
        local id = map[ty][tx]
        if id > 0 then batch:add(tileQuads[id], (tx - 1) * 16, (ty - 1) * 16) end
    end
end
-- in draw: love.graphics.draw(batch)
```

Use `love.graphics.getStats().drawcalls` to verify batching.

### 6. Gamepads

```lua
local pad
function love.joystickadded(j) if j:isGamepad() then pad = pad or j end end
function love.joystickremoved(j) if j == pad then pad = nil end end
function love.gamepadpressed(j, button)          -- "a", "b", "x", "y", "start", "dpleft", ...
    if button == "a" then tryJump() end
end
-- in update:
if pad then
    local ax = pad:getGamepadAxis("leftx")
    if math.abs(ax) > 0.2 then dx = ax end        -- deadzone (starting value)
end
```

Gamepad names follow the SDL controller database, so "a" is the bottom face button on Xbox, PlayStation and most
others. Unknown controllers report `isGamepad() == false`; add mappings with
`love.joystick.loadGamepadMappings("gamecontrollerdb.txt")` if needed.

### 7. Saves with love.filesystem

LÖVE can only write inside its save directory (`love.filesystem.getSaveDirectory()`), e.g.
`%APPDATA%/LOVE/my_game` on Windows (`%APPDATA%/my_game` when fused), `~/.local/share/love/my_game` on Linux,
`~/Library/Application Support/LOVE/my_game` on macOS. Reads search the save directory first, then the game.

```lua
-- save.lua: serialise plain tables (numbers, strings, booleans, nested tables)
local Save = {}

local function serialize(v, indent)
    indent = indent or ""
    local t = type(v)
    if t == "number" then
        assert(v == v and v ~= math.huge and v ~= -math.huge, "cannot save NaN or infinity")
        return string.format("%.17g", v)
    elseif t == "boolean" then return tostring(v)
    elseif t == "string" then return string.format("%q", v)
    elseif t == "table" then
        local parts, inner = {}, indent .. "  "
        for k, val in pairs(v) do
            local key = type(k) == "string" and string.format("[%q]", k) or "[" .. tostring(k) .. "]"
            parts[#parts + 1] = inner .. key .. " = " .. serialize(val, inner)
        end
        return "{\n" .. table.concat(parts, ",\n") .. "\n" .. indent .. "}"
    end
    error("cannot save value of type " .. t)
end

function Save.write(name, data)
    local text = "return " .. serialize(data)
    if love.filesystem.getInfo(name) then             -- keep the previous good save as a fallback
        love.filesystem.write(name .. ".bak", love.filesystem.read(name))
    end
    return love.filesystem.write(name, text)
end

local function readFile(name)
    if not love.filesystem.getInfo(name) then return nil end
    local chunk = loadstring(love.filesystem.read(name), name)
    if not chunk then return nil end                   -- corrupt file
    setfenv(chunk, {})                                 -- no access to globals: data only
    local ok, data = pcall(chunk)
    return (ok and type(data) == "table") and data or nil
end

function Save.read(name, defaults)
    return readFile(name) or readFile(name .. ".bak") or defaults
end

return Save
```

```lua
local Save = require("save")
local progress = Save.read("progress.lua", { level = 1, coins = 0, volume = 0.8 })
progress.level = progress.level + 1
Save.write("progress.lua", progress)
```

Save on level completion and in `love.quit()` (return `false` from it to allow quitting). Include a version field
in saved data so later releases can migrate old saves.

### 8. Packaging

A `.love` file is a zip of the game folder contents with `main.lua` at the root:

```bash
cd mygame && zip -9 -r ../MyGame.love . -x "*.git*" && cd ..
love MyGame.love        # test it exactly as players will run it
```

Fused executables (players do not need LÖVE installed; download the 11.5 release builds from love2d.org):
- Windows: `copy /b love.exe+MyGame.love MyGame.exe` (PowerShell:
  `cmd /c copy /b love.exe+MyGame.love MyGame.exe`). Ship `MyGame.exe` with every `.dll` from the LÖVE folder
  (`love.dll`, `lua51.dll`, `SDL2.dll`, `OpenAL32.dll`, `mpg123.dll`, `msvcp120.dll`, `msvcr120.dll`) and
  `license.txt`. Zip the folder.
- macOS: copy `love.app` to `MyGame.app`, put `MyGame.love` in `MyGame.app/Contents/Resources/`, edit
  `Contents/Info.plist` (`CFBundleIdentifier`, `CFBundleName`; remove the `UTExportedTypeDeclarations` block).
  Unsigned apps need right-click > Open the first time; notarisation needs an Apple developer account.
- Linux: ship the `.love` with instructions, or build a fused AppImage from the official 11.5 AppImage following the
  LÖVE wiki "Game Distribution" page.
- Web: community ports (love.js) run many 11.x games in the browser with limits (no threads in some builds,
  restricted filesystem); test early if the web is a target.

`love.filesystem.isFused()` tells you which mode you are in (the save path changes, see step 7).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Pixel art blurry | Default linear filter, or image loaded before `setDefaultFilter` | Call `setDefaultFilter("nearest", "nearest")` first in `love.load` |
| Uneven pixel sizes when scaled | Non-integer canvas scale or fractional draw positions | Integer `scale`; `math.floor` positions and camera |
| Everything tinted a colour | `setColor` left set after drawing shapes | Reset to `1, 1, 1, 1` before drawing images |
| Colours far too bright/white | 0-255 values from 0.10.x code | Use 0-1, or `love.math.colorFromBytes` |
| Speed differs between machines | Movement without `dt` | Multiply by `dt` or fixed step |
| Jump fires many times | Using `isDown` for a one-shot action | Use `love.keypressed`, ignore `isrepeat` |
| "stack overflow" in `love.graphics.push` | `push` without `pop` (often an early `return` in draw) | Balance them; avoid early returns between them |
| Overlapping sound effect restarts | Playing the same Source twice | `source:clone():play()` or a small pool |
| Saves vanish or land in the wrong folder | No `t.identity`, or fused vs unfused path change | Set identity; test saves in the fused build |
| "No code to run" when opening the .love | Zipped the folder itself, so `main.lua` is not at the root | Zip the folder's contents |
| Fused exe crashes on another PC | DLLs not shipped next to the exe | Ship all DLLs from the LÖVE 11.5 folder |

## Done when

- [ ] `conf.lua` sets `identity`, `version = "11.5"`, window size and disables unused modules.
- [ ] Pixel art stays crisp and evenly sized at several window sizes and in fullscreen.
- [ ] Movement is dt-based or fixed-step; behaviour is the same with vsync on and off.
- [ ] Saves round-trip (write, quit, relaunch, read), survive a corrupted file, and work in the fused build.
- [ ] `love MyGame.love` runs the packaged game with no missing assets (paths are case-sensitive inside zips).
- [ ] The fused build starts on a machine without LÖVE installed.
