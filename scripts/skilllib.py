"""Shared helpers for gamecraft's repo scripts (standard library only)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

# Order and labels of the groups, as shown in the README, the catalog and the plugin bundles.
GROUPS = [
    ("gamecraft", "Router", "Start here: detects the engine and loads the right skills"),
    ("godot", "Godot", "Godot 4 (GDScript)"),
    ("unity", "Unity", "Unity 6 (C#)"),
    ("unreal", "Unreal", "Unreal Engine 5 (C++ and Blueprint)"),
    ("roblox", "Roblox", "Roblox (Luau)"),
    ("gamemaker", "GameMaker", "GameMaker (GML)"),
    ("web", "Web", "Browser games: Canvas, Phaser, PixiJS, three.js"),
    ("frameworks", "Code frameworks", "Bevy, pygame-ce, LÖVE, MonoGame, raylib"),
    ("systems", "Game systems", "Engine-neutral systems every game needs"),
    ("art-audio", "Art and audio", "Pixel art, sprite sheets, sound effects, licences"),
    ("genres", "Genres", "Design rules and numbers per genre"),
    ("production", "Production", "Jams, design docs, playtests and store releases"),
]
GROUP_KEYS = [g[0] for g in GROUPS]

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


@dataclass
class Skill:
    path: Path                     # folder of the skill
    group: str
    name: str = ""
    description: str = ""
    frontmatter: dict = field(default_factory=dict)
    body: str = ""
    lines: int = 0
    errors: list = field(default_factory=list)

    @property
    def rel(self) -> str:
        return self.path.relative_to(ROOT).as_posix()

    @property
    def summary(self) -> str:
        """Short catalog line taken from the description: the part before ' - ' or 'Use when'."""
        d = self.description
        cut = len(d)
        for marker in (" - ", " — ", " Use when", ". Use when"):
            i = d.find(marker)
            if 0 < i < cut:
                cut = i
        s = d[:cut].strip().rstrip(".,;:")
        return s


def parse_frontmatter(text: str):
    """Parse the simple `key: value` YAML frontmatter used by SKILL.md files."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end == -1:
        return None, text
    raw = text[4:end]
    body = text[end + 4:].lstrip("\n")
    data: dict = {}
    for line in raw.splitlines():
        if not line.strip() or line.startswith((" ", "\t", "#")):
            continue
        if ":" not in line:
            data.setdefault("__bad__", []).append(line)
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        data[key.strip()] = value
    return data, body


def load_skills() -> list[Skill]:
    skills = []
    for md in sorted(SKILLS.rglob("SKILL.md")):
        folder = md.parent
        rel = folder.relative_to(SKILLS).parts
        group = rel[0] if len(rel) > 1 else rel[0]
        s = Skill(path=folder, group=group)
        text = md.read_text(encoding="utf-8")
        s.lines = len(text.splitlines())
        fm, body = parse_frontmatter(text)
        if fm is None:
            s.errors.append("missing or unterminated --- frontmatter")
            fm = {}
        s.frontmatter = fm
        s.name = fm.get("name", "")
        s.description = fm.get("description", "")
        s.body = body
        skills.append(s)
    order = {k: i for i, k in enumerate(GROUP_KEYS)}
    skills.sort(key=lambda s: (order.get(s.group, 99), s.name))
    return skills
