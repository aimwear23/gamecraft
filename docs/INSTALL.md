# Installing gamecraft

## Skills CLI (any agent)

Needs Node.js 18 or newer.

```bash
npx skills add aimwear23/gamecraft                 # choose skills and agents interactively
npx skills add aimwear23/gamecraft --list          # list the skills without installing
npx skills add aimwear23/gamecraft -g              # install for your user account
npx skills add aimwear23/gamecraft -a claude-code  # target one agent
```

Installing only the router plus a few skills is fine: the router names skills it can't find and works with what is
installed.

## Claude Code plugin marketplace

```bash
claude plugin marketplace add aimwear23/gamecraft
claude plugin install gamecraft@gamecraft
```

Inside Claude Code the same commands work as `/plugin marketplace add aimwear23/gamecraft` and
`/plugin install gamecraft@gamecraft`. Smaller bundles carry one group plus the router:

| Bundle | Contents |
|---|---|
| `gamecraft` | Everything |
| `gamecraft-godot` | Godot 4 |
| `gamecraft-unity` | Unity 6 |
| `gamecraft-unreal` | Unreal Engine 5 |
| `gamecraft-roblox` | Roblox |
| `gamecraft-gamemaker` | GameMaker |
| `gamecraft-web` | Canvas, Phaser, PixiJS, three.js |
| `gamecraft-frameworks` | Bevy, pygame-ce, LÖVE, MonoGame, raylib |
| `gamecraft-systems` | Engine-neutral game systems |
| `gamecraft-art-audio` | Pixel art, sprite sheets, sound, licences |
| `gamecraft-genres` | Genre playbooks |
| `gamecraft-production` | Jams, design docs, playtests, store releases |

## Manual copy

Each skill is a self-contained folder. Copy the ones you want, keeping the folder name:

| Agent | Project folder | User folder |
|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |
| Cursor | `.cursor/skills/` | `~/.cursor/skills/` |
| Codex, Gemini CLI, GitHub Copilot | `.agents/skills/` | `~/.agents/skills/` |

```bash
git clone https://github.com/aimwear23/gamecraft
cp -r gamecraft/skills/gamecraft gamecraft/skills/godot/* .claude/skills/
```

Check your agent's documentation for its current skills folder; these paths change between releases.

## Requirements of the helper scripts

Scripts inside `skills/*/*/scripts/` need Python 3.9+ or Node 20+ and nothing else. They never use the network.
Run any of them with `--help` to see its options.
