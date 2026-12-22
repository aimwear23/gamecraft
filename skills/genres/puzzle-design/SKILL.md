---
name: puzzle-design
description: Designs and builds puzzle games - match-3 boards with cascades and move detection, Sokoban-style block pushing, grid logic puzzles, teaching mechanics through level order, and proving levels solvable with a solver, including a BFS Sokoban solver script with deadlock pruning. Use when the user says "make a puzzle game", "match-3", "sokoban", "block pushing puzzle", "is this level solvable", "level progression for puzzles", "teach the mechanic without a tutorial" or "generate puzzles".
---

# Puzzle design

A puzzle is a small rule set plus a level that makes the player discover one consequence of those rules. Two things
make a puzzle game hold up: levels ordered so each one teaches or tests exactly one idea, and a solver that proves
every shipped level can be solved (and tells you how short the solution is). Hand-made levels and generated levels both
go through the solver before they ship.

## Check first

- Which family: swap-and-match (match-3), push puzzles (Sokoban and relatives), or deduction grids (nonograms, logic
  grids, sudoku-likes). The playbook has one section per family; skip the others.
- Level format today. Text-based level files (one character per cell) are easy to diff, review and feed to a solver;
  prefer them over levels stored only in a scene. The Sokoban solver reads the common text format (step 5).
- Is there an undo? Push and deduction puzzles need unlimited undo and restart on one key; match-3 usually does not.
- Engine-neutral. Load `canvas-game-loop` or an engine skill for input and rendering, `game-juice` for match and
  push feedback, `save-systems` for level progress and stars, `procedural-generation` if levels are generated.
- The solver script needs Python 3.9+ (standard library only).

## Playbook

### 1. Rules first, on paper

Write the full rule set in a few lines before building levels: what the player can do, what blocks them, what wins.
Then list the interesting consequences ("a box against a wall can only move along it", "a match of 4 makes a line
clear"). Each consequence is a candidate level idea. If the list is short, the mechanic is thin; add one rule
rather than more levels.

### 2. Teach through level order

Order levels in a repeating pattern for each new idea:

1. **Introduce** - a tiny level where the idea is the only way forward, with no way to fail badly.
2. **Practise** - the idea again with one small twist.
3. **Combine** - the new idea plus one the player already knows.
4. **Test** - a harder level that needs the idea without any hint.

Rules of thumb:
- One new idea per introduce level. If a level needs two new ideas, split it.
- Show the goal state or the key interaction on screen in the first level instead of a text tutorial.
- Difficulty is a sawtooth: after a hard test level, the next introduce level is easy again.
- Keep a spreadsheet of levels with columns: idea introduced, ideas used, solver move count, playtest solve time,
  restarts. Move count from the solver is a rough difficulty measure; playtest time is the real one.
- Let players skip ahead: 2-3 levels unlocked at once so one stuck level does not end the game.

### 3. Match-3 core

Grid of tile ids, `-1` for empty. The turn is: swap, find matches, clear, apply gravity, refill, repeat until no
matches (cascade), then check that a move exists.

```ts
function findMatches(g: number[][]): Set<string> {
  const hit = new Set<string>(), H = g.length, W = g[0].length;
  for (let y = 0; y < H; y++)                                 // horizontal runs
    for (let x = 0; x < W - 2; x++) {
      const t = g[y][x];
      if (t >= 0 && g[y][x + 1] === t && g[y][x + 2] === t)
        for (let k = x; k < W && g[y][k] === t; k++) hit.add(`${y},${k}`);
    }
  for (let x = 0; x < W; x++)                                 // vertical runs
    for (let y = 0; y < H - 2; y++) {
      const t = g[y][x];
      if (t >= 0 && g[y + 1][x] === t && g[y + 2][x] === t)
        for (let k = y; k < H && g[k][x] === t; k++) hit.add(`${k},${x}`);
    }
  return hit;
}
```

- Generate the starting board with no matches: when filling cell (x, y), exclude a colour that would make three with
  the two to the left or the two above.
- After each settle, check for any valid move (try every adjacent swap, test `findMatches` on the two lines touched).
  If none, shuffle the existing tiles (keeping counts) until a move exists and no match is present.
- A swap that makes no match swaps back with a short animation.
- Special tiles: 4 in a line makes a line clear, an L/T shape makes a bomb, 5 in a line makes a colour clear. Decide
  where the special appears (the swapped cell if it is part of the match).
- Five or six colours on an 8x8 board is the usual range; fewer colours means more cascades.
- Seed the RNG per level if levels must be replayable or fair across players.

### 4. Sokoban / push puzzles

- Rules: the player moves in four directions, pushes one box at a time, cannot pull, wins when every goal has a box.
- Unlimited undo (keep a stack of moves) and instant restart are required features, not extras.
- Design from the goal backwards: place boxes on goals, then "pull" them away in a level editor to create the start
  state. Every pulled state is solvable by construction; still run the solver to find shorter solutions and
  accidental shortcuts.
- Common deadlocks the player must learn: a box in a corner that is not a goal, two boxes side by side against a wall,
  a 2x2 block of boxes and walls. Early levels should make the corner deadlock obvious and cheap.
- Good levels have a small number of boxes (2-5) and few open cells; big open rooms add search, not insight.

### 5. Prove solvability with the solver

`scripts/sokoban_solve.py` solves small levels in the standard text format with breadth-first search over pushes, so
the solution found has the fewest pushes. It prunes dead squares (cells a box can never leave towards a goal) and
frozen 2x2 blocks.

Level format: `#` wall, space or `-` floor, `.` goal, `$` box, `*` box on goal, `@` player, `+` player on goal.
Separate levels with a blank line; lines starting with `;` are comments.

```
python3 scripts/sokoban_solve.py --help
python3 scripts/sokoban_solve.py levels.txt              # every level in the file
python3 scripts/sokoban_solve.py levels.txt --level 3    # one level
cat level.txt | python3 scripts/sokoban_solve.py -       # from stdin
```

Output per level is `solved in N moves, P pushes` followed by the move string (lowercase `udlr` walk, uppercase
`UDLR` push), or `unsolvable`, or `gave up after N states`. Exit code 0 means every level solved, 1 means at least
one did not, 2 means bad input. Add it to CI over the shipped level files.

What to do with the result:
- `unsolvable`: fix the level before anything else.
- Very few pushes compared with your intended solution: there is a shortcut; block it or accept it as the real puzzle.
- `gave up`: the level is too big for plain BFS (roughly more than 6-8 boxes in an open room). Raise `--max-states`,
  or check it by hand and by playtest; for generated levels, discard it.
- Keep the solution strings next to the levels; they make a free replay test for the game's own move code (play the
  string through the game and assert it is won).

For other push variants (ice, keys, multiple players), copy the same structure: state = what moves plus the player's
reachable region, BFS over meaningful moves, a dead-state check.

### 6. Grid logic puzzles

Nonograms, logic grids and sudoku-likes are solved by constraint propagation plus search:

1. Each cell keeps a set of possible values.
2. Apply every rule to remove impossible values until nothing changes (propagation).
3. If cells remain open, pick the cell with the fewest options, try each, recurse (backtracking).
4. Count solutions, stopping at 2.

Ship a puzzle only when it has **exactly one solution**. Also record whether propagation alone solved it: if
backtracking was needed, the puzzle requires guessing, which most players dislike. Difficulty tracks how many rule
types and how many propagation passes were needed.

### 7. Generated levels

Generate, then filter: generate a candidate, run the solver, keep it only if it is solvable (or uniquely solvable),
its solution length is in the target range for its slot in the level order, and it uses the idea that slot teaches.
Hand-review a sample; generators produce many solvable-but-dull levels.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Match-3 board starts with matches | Random fill without checks | Exclude colours that complete a run while filling |
| Board ends with no possible moves | No move check after settle | Check all swaps; shuffle tiles until a move exists |
| Players stuck on one level and quit | Linear unlocks, difficulty spike | Unlock 2-3 levels at once; move the level later |
| A level has a trivial shortcut | Not checked by a solver | Compare solver push count with the intended solution |
| Players need to guess in a logic puzzle | Puzzle needs backtracking or has several solutions | Ship only unique, propagation-solvable puzzles |
| Sokoban player trapped with no feedback | No undo or restart | Unlimited undo and one-key restart |
| Solver gives up | Level too open, too many boxes | Smaller rooms, fewer boxes, or raise `--max-states` |

## Done when

- [ ] The rule set is written down and each level is tagged with the idea it introduces or tests.
- [ ] Level order follows introduce, practise, combine, test for every idea, with more than one level open at a time.
- [ ] Match-3 (if used): no starting matches, cascades resolve, no-move boards reshuffle.
- [ ] Push puzzles (if used): undo and restart work; `scripts/sokoban_solve.py` passes on every shipped level.
- [ ] Logic puzzles (if used): every puzzle has exactly one solution reachable by propagation.
- [ ] Solver results (move counts) are recorded in the level list and compared with playtest times.
