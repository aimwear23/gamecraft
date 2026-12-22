#!/usr/bin/env python3
"""Rough tower-defense economy check: can the gold you earn buy enough damage for each wave?

Reads a JSON wave file (see --example), then for every wave:
  1. spends banked gold on towers (best damage per gold first, keeping a reserve),
  2. compares the damage those towers can deal while enemies cross the map with the wave's total HP,
  3. pays bounties for the share of enemies killed, plus the clear bonus and interest,
  4. removes lives for the share that leaks.
A wave is FLAGGED when the towers you could afford deal less damage than the wave needs.
This is a first-pass model for tuning numbers, not a replacement for playtesting.
Exit codes: 0 every wave covered, 1 at least one wave flagged or lives ran out, 2 bad input.
"""
import argparse
import json
import sys

EXAMPLE = {
    "_comment": "SAMPLE numbers only; replace with your game's data.",
    "start_gold": 250,
    "start_lives": 20,
    "interest": {"rate": 0.05, "cap": 50},
    "path_time_s": 25,
    "enemies": {
        "runner": {"hp": 30, "bounty": 3, "leak": 1},
        "grunt": {"hp": 80, "bounty": 6, "leak": 1},
        "tank": {"hp": 600, "bounty": 40, "leak": 3},
    },
    "towers": {
        "dart": {"cost": 100, "dps": 18},
        "cannon": {"cost": 250, "dps": 50},
    },
    "waves": [
        {"spawns": [{"enemy": "runner", "count": 10}], "clear_bonus": 25},
        {"spawns": [{"enemy": "runner", "count": 12}, {"enemy": "grunt", "count": 4}], "clear_bonus": 30},
        {"spawns": [{"enemy": "grunt", "count": 12}], "clear_bonus": 35},
        {"spawns": [{"enemy": "grunt", "count": 10}, {"enemy": "tank", "count": 1}], "clear_bonus": 50},
        {"spawns": [{"enemy": "tank", "count": 4}], "clear_bonus": 60, "path_time_s": 30},
    ],
}


def fail(msg):
    print("error: " + msg, file=sys.stderr)
    sys.exit(2)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        fail(str(e))
    for key in ("start_gold", "enemies", "towers", "waves"):
        if key not in data:
            fail("missing top-level key '%s'" % key)
    if not data["towers"]:
        fail("no towers defined")
    for name, t in data["towers"].items():
        if t.get("cost", 0) <= 0 or t.get("dps", 0) <= 0:
            fail("tower '%s' needs positive cost and dps" % name)
    for i, w in enumerate(data["waves"], 1):
        for s in w.get("spawns", []):
            if s.get("enemy") not in data["enemies"]:
                fail("wave %d spawns unknown enemy '%s'" % (i, s.get("enemy")))
    return data


def simulate(data, efficiency, reserve):
    gold = float(data["start_gold"])
    lives = float(data.get("start_lives", 20))
    interest = data.get("interest", {"rate": 0.0, "cap": 0})
    default_time = float(data.get("path_time_s", 20))
    towers = sorted(data["towers"].items(), key=lambda kv: kv[1]["dps"] / kv[1]["cost"], reverse=True)
    owned_dps = 0.0
    rows = []
    for i, wave in enumerate(data["waves"], 1):
        # Buy towers greedily (best DPS per gold first, then cheaper ones with the change),
        # keeping the `reserve` share of gold banked.
        budget = gold * (1.0 - reserve)
        bought = {}
        for name, t in towers:
            while budget >= t["cost"]:
                budget -= t["cost"]
                gold -= t["cost"]
                owned_dps += t["dps"]
                bought[name] = bought.get(name, 0) + 1
        hp = bounty = leak = 0.0
        for s in wave.get("spawns", []):
            e = data["enemies"][s["enemy"]]
            n = s.get("count", 1)
            hp += e["hp"] * n * wave.get("hp_mult", 1.0)
            bounty += e.get("bounty", 0) * n
            leak += e.get("leak", 1) * n
        time_s = float(wave.get("path_time_s", default_time))
        damage = owned_dps * time_s * efficiency
        coverage = damage / hp if hp else float("inf")
        killed = min(1.0, coverage)
        earned = bounty * killed + (wave.get("clear_bonus", 0) if killed >= 1.0 else 0)
        lost = leak * (1.0 - killed)
        lives -= lost
        gold += earned
        intr = min(gold * interest.get("rate", 0.0), interest.get("cap", float("inf")))
        gold += intr
        rows.append({
            "wave": i, "hp": hp, "dps": owned_dps, "need_dps": hp / (time_s * efficiency) if hp else 0,
            "coverage": coverage, "earned": earned + intr, "bank": gold, "lives": lives,
            "bought": bought, "flag": coverage < 1.0,
        })
        if lives <= 0:
            break
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Simulate tower-defense gold income and spending over waves and flag waves the economy can't support.",
        epilog="Examples:\n  python3 wave_sim.py --example > waves.json\n  python3 wave_sim.py waves.json --efficiency 0.6 --reserve 0.1",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="wave JSON file")
    ap.add_argument("--example", action="store_true", help="print a sample wave file and exit")
    ap.add_argument("--efficiency", type=float, default=0.6,
                    help="share of tower DPS that lands on enemies (overkill, retargeting, range gaps). Default 0.6")
    ap.add_argument("--reserve", type=float, default=0.0,
                    help="share of banked gold the simulated player keeps unspent each wave (0-0.9). Default 0")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    args = ap.parse_args(argv)

    if args.example:
        print(json.dumps(EXAMPLE, indent=2))
        return 0
    if not args.file:
        ap.error("give a wave file, or --example")
    if not 0 < args.efficiency <= 1:
        fail("--efficiency must be in (0, 1]")
    if not 0 <= args.reserve < 1:
        fail("--reserve must be in [0, 1)")

    data = load(args.file)
    rows = simulate(data, args.efficiency, args.reserve)
    flagged = [r for r in rows if r["flag"]]
    died = rows and rows[-1]["lives"] <= 0

    if args.json:
        print(json.dumps({"waves": rows, "flagged": [r["wave"] for r in flagged], "lives_out": bool(died)}, indent=2))
    else:
        print("%4s %9s %8s %8s %8s %8s %8s %6s  %s" %
              ("wave", "total_hp", "dps", "need", "cover", "earned", "bank", "lives", "bought / note"))
        for r in rows:
            bought = ", ".join("%dx %s" % (n, k) for k, n in r["bought"].items()) or "-"
            note = "  <-- FLAG: short %.0f%% damage" % ((1 - r["coverage"]) * 100) if r["flag"] else ""
            print("%4d %9.0f %8.1f %8.1f %7.0f%% %8.0f %8.0f %6.1f  %s%s" % (
                r["wave"], r["hp"], r["dps"], r["need_dps"], min(r["coverage"], 9.99) * 100,
                r["earned"], r["bank"], r["lives"], bought, note))
        if flagged:
            print("\n%d wave(s) flagged: %s" % (len(flagged), ", ".join(str(r["wave"]) for r in flagged)))
            print("Fix one of: lower that wave's HP, raise earlier bounties/clear bonuses, cut tower costs, or add path time.")
        else:
            print("\nAll waves covered at efficiency %.2f." % args.efficiency)
        if died:
            print("Lives ran out at wave %d." % rows[-1]["wave"])
    return 1 if flagged or died else 0


if __name__ == "__main__":
    sys.exit(main())
