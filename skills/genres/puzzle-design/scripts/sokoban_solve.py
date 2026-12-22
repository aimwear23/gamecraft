#!/usr/bin/env python3
"""Breadth-first Sokoban solver for small levels in the common text format.

Level characters:
  #  wall          (space) or -  floor     .  goal
  $  box           *  box on goal          @  player     +  player on goal

Levels in one file are separated by blank lines or by lines starting with ';'.
Output is a move string: lowercase u/d/l/r are walks, uppercase U/D/L/R are pushes.
The search is push-optimal (fewest pushes), with dead-square and 2x2 freeze pruning.
Exit codes: 0 solved, 1 unsolvable or state limit hit, 2 bad input.
"""
import argparse
import sys
from collections import deque

DIRS = {"u": (-1, 0), "d": (1, 0), "l": (0, -1), "r": (0, 1)}


def parse_levels(text):
    levels, cur = [], []
    for raw in text.splitlines():
        line = raw.rstrip("\n\r")
        if line.strip() == "" or line.lstrip().startswith(";"):
            if cur:
                levels.append(cur)
                cur = []
            continue
        cur.append(line)
    if cur:
        levels.append(cur)
    return levels


class Level:
    def __init__(self, rows):
        self.h = len(rows)
        self.w = max(len(r) for r in rows)
        self.walls, self.goals, boxes = set(), set(), set()
        self.player = None
        for y, row in enumerate(rows):
            for x, ch in enumerate(row.ljust(self.w)):
                p = (y, x)
                if ch == "#":
                    self.walls.add(p)
                if ch in ".*+":
                    self.goals.add(p)
                if ch in "$*":
                    boxes.add(p)
                if ch in "@+":
                    if self.player is not None:
                        raise ValueError("more than one player")
                    self.player = p
                if ch not in "#.*+$@ -_":
                    raise ValueError("unknown character %r at row %d col %d" % (ch, y + 1, x + 1))
        if self.player is None:
            raise ValueError("no player (@ or +)")
        if not boxes:
            raise ValueError("no boxes")
        if len(boxes) > len(self.goals):
            raise ValueError("%d boxes but only %d goals" % (len(boxes), len(self.goals)))
        self.boxes = frozenset(boxes)
        self.floor = self._reachable_floor()
        self.dead = self._dead_squares()

    def free(self, p):
        return 0 <= p[0] < self.h and 0 <= p[1] < self.w and p not in self.walls

    def _reachable_floor(self):
        seen, q = {self.player}, deque([self.player])
        while q:
            y, x = q.popleft()
            for dy, dx in DIRS.values():
                n = (y + dy, x + dx)
                if n not in seen and self.free(n):
                    seen.add(n)
                    q.append(n)
        return seen

    def _dead_squares(self):
        # A square is live if a box on it could be pushed to some goal ignoring other boxes.
        # Found by "pulling" boxes backwards from every goal.
        live, q = set(self.goals), deque(self.goals)
        while q:
            y, x = q.popleft()
            for dy, dx in DIRS.values():
                box_from = (y + dy, x + dx)        # box was here before the push
                player_at = (y + 2 * dy, x + 2 * dx)  # player stood here to push it
                if box_from not in live and self.free(box_from) and self.free(player_at):
                    live.add(box_from)
                    q.append(box_from)
        return {p for p in self.floor if p not in live}


def reach(level, start, boxes):
    seen, q = {start}, deque([start])
    while q:
        y, x = q.popleft()
        for dy, dx in DIRS.values():
            n = (y + dy, x + dx)
            if n not in seen and level.free(n) and n not in boxes:
                seen.add(n)
                q.append(n)
    return seen


def frozen_block(level, boxes, moved):
    """True if the moved box now sits in a 2x2 square of walls/boxes with a box off-goal."""
    y, x = moved
    for oy in (-1, 0):
        for ox in (-1, 0):
            cells = [(y + oy + a, x + ox + b) for a in (0, 1) for b in (0, 1)]
            if all((c in level.walls) or (c in boxes) for c in cells):
                if any(c in boxes and c not in level.goals for c in cells):
                    return True
    return False


def walk_path(level, start, goal, boxes):
    if start == goal:
        return ""
    prev, q = {start: None}, deque([start])
    while q:
        cur = q.popleft()
        for name, (dy, dx) in DIRS.items():
            n = (cur[0] + dy, cur[1] + dx)
            if n not in prev and level.free(n) and n not in boxes:
                prev[n] = (cur, name)
                if n == goal:
                    out = []
                    while prev[n] is not None:
                        n, step = prev[n]
                        out.append(step)
                    return "".join(reversed(out))
                q.append(n)
    raise RuntimeError("internal error: no walk path")


def solve(level, max_states):
    start_reach = reach(level, level.player, level.boxes)
    start_key = (level.boxes, min(start_reach))
    # A state is (box set, smallest cell the player can reach); parent maps it to
    # (previous state, cell the player stood on to push, push direction).
    parent = {start_key: None}
    q = deque([(start_key, level.player)])
    goals = level.goals
    if level.boxes <= goals:
        return "", 1
    while q:
        key, ppos = q.popleft()
        boxes = key[0]
        region = reach(level, ppos, boxes)
        for b in boxes:
            for name, (dy, dx) in DIRS.items():
                stand = (b[0] - dy, b[1] - dx)
                dest = (b[0] + dy, b[1] + dx)
                if stand not in region or not level.free(dest) or dest in boxes:
                    continue
                if dest in level.dead:
                    continue
                nb = (boxes - {b}) | {dest}
                if frozen_block(level, nb, dest):
                    continue
                nreach = reach(level, b, nb)
                nkey = (nb, min(nreach))
                if nkey in parent:
                    continue
                parent[nkey] = (key, stand, name)
                if nb <= goals:
                    return rebuild(level, parent, nkey), len(parent)
                if len(parent) >= max_states:
                    return None, len(parent)
                q.append((nkey, b))
    return False, len(parent)


def rebuild(level, parent, key):
    pushes = []
    while parent[key] is not None:
        prev_key, stand, name = parent[key]
        pushes.append((prev_key, stand, name))
        key = prev_key
    pushes.reverse()
    moves = []
    pos = level.player
    boxes = set(level.boxes)
    for _prev_key, stand, name in pushes:
        moves.append(walk_path(level, pos, stand, boxes))
        dy, dx = DIRS[name]
        box = (stand[0] + dy, stand[1] + dx)
        boxes.remove(box)
        boxes.add((box[0] + dy, box[1] + dx))
        pos = box
        moves.append(name.upper())
    return "".join(moves)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Solve small Sokoban levels (fewest pushes) with dead-square and freeze pruning.",
        epilog="Example: python3 sokoban_solve.py levels.txt --level 2   |   cat level.txt | python3 sokoban_solve.py -")
    ap.add_argument("file", help="level file in the standard text format, or - for stdin")
    ap.add_argument("--level", type=int, default=0,
                    help="1-based level number to solve; 0 (default) solves every level in the file")
    ap.add_argument("--max-states", type=int, default=2_000_000,
                    help="give up after this many distinct push states (default 2000000)")
    args = ap.parse_args(argv)

    try:
        text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
    except OSError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    levels = parse_levels(text)
    if not levels:
        print("error: no levels found", file=sys.stderr)
        return 2
    if args.level:
        if not 1 <= args.level <= len(levels):
            print("error: file has %d level(s)" % len(levels), file=sys.stderr)
            return 2
        chosen = [(args.level, levels[args.level - 1])]
    else:
        chosen = list(enumerate(levels, 1))

    worst = 0
    for num, rows in chosen:
        try:
            level = Level(rows)
        except ValueError as e:
            print("level %d: error: %s" % (num, e), file=sys.stderr)
            worst = max(worst, 2)
            continue
        result, states = solve(level, args.max_states)
        if result is None:
            print("level %d: gave up after %d states (raise --max-states or simplify)" % (num, states))
            worst = max(worst, 1)
        elif result is False:
            print("level %d: unsolvable (%d states searched)" % (num, states))
            worst = max(worst, 1)
        else:
            pushes = sum(1 for c in result if c.isupper())
            print("level %d: solved in %d moves, %d pushes (%d states)" % (num, len(result), pushes, states))
            print(result if result else "(already solved)")
    return worst


if __name__ == "__main__":
    sys.exit(main())
