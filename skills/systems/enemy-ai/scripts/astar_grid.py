#!/usr/bin/env python3
"""Grid A* pathfinding with 4-way or 8-way movement and weighted cells.

Map format (text file, one row per line):
  .      floor, cost 1
  #      wall, impassable
  1-9    floor with that movement cost (e.g. 3 = mud)
  S      start (cost 1)
  G      goal  (cost 1)

Moving into a cell costs that cell's weight; a diagonal step costs weight * sqrt(2).
With --diagonal, corner cutting past walls is blocked unless --allow-corner-cut is given.

Examples:
  python3 astar_grid.py --demo
  python3 astar_grid.py --demo --diagonal
  python3 astar_grid.py --map level.txt --diagonal
  python3 astar_grid.py --map level.txt --start 0,0 --goal 9,4
  python3 astar_grid.py --self-test

Exit codes: 0 path found (or tests pass), 1 no path / test failure, 2 bad input.
Standard library only (Python 3.9+).
"""
import argparse
import heapq
import math
import sys
from typing import Dict, List, Optional, Tuple

Cell = Tuple[int, int]  # (x, y)

DEMO_MAP = """\
S.........#.........
.######...#..####...
......#...#.....#...
..33..#.......#.#...
..33..#####...#.#...
..33..........#.....
......#######.#.###.
.9999.#.......#...#.
.9999.#.#######.#.#.
......#.........#..G
"""

SQRT2 = math.sqrt(2.0)


class Grid:
    def __init__(self, rows: List[str]):
        if not rows:
            raise ValueError("map is empty")
        width = max(len(r) for r in rows)
        self.width = width
        self.height = len(rows)
        self.cost: List[List[Optional[float]]] = []
        self.start: Optional[Cell] = None
        self.goal: Optional[Cell] = None
        for y, row in enumerate(rows):
            line: List[Optional[float]] = []
            for x in range(width):
                ch = row[x] if x < len(row) else "#"  # pad short rows with wall
                if ch == "#":
                    line.append(None)
                elif ch in ".SG":
                    line.append(1.0)
                    if ch == "S":
                        self.start = (x, y)
                    elif ch == "G":
                        self.goal = (x, y)
                elif ch.isdigit() and ch != "0":
                    line.append(float(ch))
                else:
                    raise ValueError("unknown map character %r at %d,%d" % (ch, x, y))
            self.cost.append(line)

    def in_bounds(self, c: Cell) -> bool:
        return 0 <= c[0] < self.width and 0 <= c[1] < self.height

    def passable(self, c: Cell) -> bool:
        return self.in_bounds(c) and self.cost[c[1]][c[0]] is not None

    def weight(self, c: Cell) -> float:
        w = self.cost[c[1]][c[0]]
        assert w is not None
        return w


ORTHO = [(1, 0), (-1, 0), (0, 1), (0, -1)]
DIAG = [(1, 1), (1, -1), (-1, 1), (-1, -1)]


def neighbors(grid: Grid, c: Cell, diagonal: bool, corner_cut: bool):
    x, y = c
    for dx, dy in ORTHO:
        n = (x + dx, y + dy)
        if grid.passable(n):
            yield n, grid.weight(n)
    if not diagonal:
        return
    for dx, dy in DIAG:
        n = (x + dx, y + dy)
        if not grid.passable(n):
            continue
        side_a, side_b = (x + dx, y), (x, y + dy)
        if not corner_cut and not (grid.passable(side_a) and grid.passable(side_b)):
            continue  # would clip a wall corner
        yield n, grid.weight(n) * SQRT2


def heuristic(a: Cell, b: Cell, diagonal: bool, min_cost: float) -> float:
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    if diagonal:  # octile distance
        return min_cost * ((dx + dy) + (SQRT2 - 2.0) * min(dx, dy))
    return min_cost * (dx + dy)  # manhattan


def astar(grid: Grid, start: Cell, goal: Cell, diagonal: bool = False,
          corner_cut: bool = False) -> Tuple[Optional[List[Cell]], float, int]:
    """Return (path or None, total cost, nodes expanded)."""
    if not grid.passable(start) or not grid.passable(goal):
        return None, math.inf, 0
    # Admissible heuristic: scale by the cheapest cell so weights never make it overestimate.
    min_cost = min(w for row in grid.cost for w in row if w is not None)
    open_heap: List[Tuple[float, float, int, Cell]] = []
    counter = 0  # FIFO tie-break keeps results deterministic
    g: Dict[Cell, float] = {start: 0.0}
    came_from: Dict[Cell, Cell] = {}
    heapq.heappush(open_heap, (heuristic(start, goal, diagonal, min_cost), 0.0, counter, start))
    closed = set()
    expanded = 0
    while open_heap:
        _f, neg_g, _n, current = heapq.heappop(open_heap)
        if current in closed:
            continue  # stale duplicate entry (lazy deletion)
        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path, g[goal], expanded
        closed.add(current)
        expanded += 1
        for nxt, step in neighbors(grid, current, diagonal, corner_cut):
            if nxt in closed:
                continue
            tentative = g[current] + step
            if tentative < g.get(nxt, math.inf):
                g[nxt] = tentative
                came_from[nxt] = current
                counter += 1
                f = tentative + heuristic(nxt, goal, diagonal, min_cost)
                # prefer larger g on equal f: pushes toward the goal, fewer expansions
                heapq.heappush(open_heap, (f, -tentative, counter, nxt))
    return None, math.inf, expanded


def render(rows: List[str], grid: Grid, path: List[Cell]) -> str:
    out = [list(r.ljust(grid.width, "#")) for r in rows]
    for x, y in path[1:-1]:
        out[y][x] = "*"
    return "\n".join("".join(r) for r in out)


def parse_cell(text: str) -> Cell:
    try:
        x, y = text.split(",")
        return int(x), int(y)
    except ValueError:
        raise argparse.ArgumentTypeError("expected x,y such as 3,4")


def self_test() -> int:
    failures = 0

    def check(name: str, ok: bool):
        nonlocal failures
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            failures += 1

    g = Grid(["S...", "....", "...G"])
    p, cost, _ = astar(g, g.start, g.goal)
    check("4-way open field cost = manhattan (5)", p is not None and cost == 5.0 and len(p) == 6)
    p, cost, _ = astar(g, g.start, g.goal, diagonal=True)
    check("8-way open field cost = octile", p is not None and abs(cost - (1 + 2 * SQRT2)) < 1e-9)

    g = Grid(["S#G"])
    p, _, _ = astar(g, g.start, g.goal)
    check("walled off returns None", p is None)

    g = Grid(["S.", "#G"])
    p, _, _ = astar(g, g.start, g.goal, diagonal=True)
    check("no corner cutting: goes around (3 cells)", p is not None and len(p) == 3)
    p, _, _ = astar(g, g.start, g.goal, diagonal=True, corner_cut=True)
    check("corner cutting allowed: direct diagonal (2 cells)", p is not None and len(p) == 2)

    g = Grid(["S9G", "..."])
    p, cost, _ = astar(g, g.start, g.goal)
    check("weights: detours around cost-9 cell (cost 4)", p is not None and cost == 4.0)

    g = Grid(DEMO_MAP.splitlines())
    p4, c4, _ = astar(g, g.start, g.goal)
    p8, c8, _ = astar(g, g.start, g.goal, diagonal=True)
    check("demo map solvable both ways", p4 is not None and p8 is not None)
    check("8-way never costs more than 4-way", c8 <= c4 + 1e-9)
    again, c4b, _ = astar(g, g.start, g.goal)
    check("deterministic: same path twice", again == p4 and c4b == c4)

    print("all tests passed" if failures == 0 else "%d test(s) failed" % failures)
    return 0 if failures == 0 else 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Grid A* with 4/8-way movement and weighted cells. Prints the path as ASCII.",
        epilog="Map chars: . floor, # wall, 1-9 weighted floor, S start, G goal.",
    )
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--demo", action="store_true", help="use the built-in sample map")
    src.add_argument("--map", metavar="FILE", help="read a map from a text file")
    src.add_argument("--self-test", action="store_true", help="run built-in tests and exit")
    ap.add_argument("--diagonal", action="store_true", help="allow 8-way movement")
    ap.add_argument("--allow-corner-cut", action="store_true",
                    help="with --diagonal, allow squeezing diagonally past wall corners")
    ap.add_argument("--start", type=parse_cell, help="override start as x,y")
    ap.add_argument("--goal", type=parse_cell, help="override goal as x,y")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.demo and not args.map:
        ap.print_help()
        return 2
    try:
        if args.map:
            with open(args.map, encoding="utf-8") as fh:
                rows = [ln.rstrip("\n\r") for ln in fh if ln.strip()]
        else:
            rows = DEMO_MAP.splitlines()
        grid = Grid(rows)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    start = args.start or grid.start
    goal = args.goal or grid.goal
    if start is None or goal is None:
        print("error: map needs S and G, or pass --start and --goal", file=sys.stderr)
        return 2
    path, cost, expanded = astar(grid, start, goal, args.diagonal, args.allow_corner_cut)
    mode = "8-way" if args.diagonal else "4-way"
    if path is None:
        print("no path from %s to %s (%s, %d nodes expanded)" % (start, goal, mode, expanded))
        return 1
    print(render(rows, grid, path))
    print("%s path: %d cells, cost %.2f, %d nodes expanded" % (mode, len(path), cost, expanded))
    return 0


if __name__ == "__main__":
    sys.exit(main())
