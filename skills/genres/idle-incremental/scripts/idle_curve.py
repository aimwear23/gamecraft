#!/usr/bin/env python3
"""Print how long an idle game's player waits for each purchase, and flag plateaus.

Model (classic tiered generators):
  tier i (1..N) first costs   base_cost * cost_step**(i-1)
  each purchase of a tier multiplies its price by growth (exponential cost scaling)
  each owned tier-i generator produces base_prod * prod_step**(i-1) currency per second
The simulated player buys whichever affordable-soonest option has the best payback
(price / added production), waiting when nothing is affordable. Click income is ignored.

Pacing is read from income doublings: how long income takes to go 2x, 4x, 8x ...
A PLATEAU is a doubling that takes more than --plateau-factor times the previous one
(and longer than --plateau-min seconds), including an unfinished doubling at the horizon.
Exit codes: 0 no plateau, 1 plateau(s) found or a tier never unlocked, 2 bad arguments.
"""
import argparse
import json
import math
import statistics
import sys


def fmt_time(s):
    if s == math.inf:
        return "never"
    s = int(round(s))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return "%dd%02dh%02dm" % (d, h, m)
    if h:
        return "%dh%02dm%02ds" % (h, m, s)
    if m:
        return "%dm%02ds" % (m, s)
    return "%ds" % s


SUFFIXES = ["", "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No", "Dc"]


def fmt_num(x):
    if x < 1000:
        return "%.1f" % x
    exp = int(math.log10(x) // 3)
    if exp < len(SUFFIXES):
        return "%.2f%s" % (x / 1000 ** exp, SUFFIXES[exp])
    return "%.2e" % x


def fmt_mult(m):
    return ("%dx" % m) if m < 10000 else (fmt_num(m).replace(".00", "") + "x")


def simulate(a):
    n = a.generators
    price = [a.base_cost * a.cost_step ** i for i in range(n)]
    prod = [a.base_prod * a.prod_step ** i for i in range(n)]
    owned = [0] * n
    cash = a.start_currency
    t = 0.0
    rate = 0.0
    purchases = []  # (time, tier, count_after, price, wait)
    first_buy = [math.inf] * n
    last_t = 0.0
    while len(purchases) < a.max_purchases:
        best = None
        for i in range(n):
            wait = 0.0 if cash >= price[i] else (math.inf if rate == 0 else (price[i] - cash) / rate)
            if wait == math.inf:
                continue
            # Score: time until affordable + payback time of the purchase itself.
            score = wait + price[i] / prod[i]
            if best is None or score < best[0]:
                best = (score, i, wait)
        if best is None:
            break
        _, i, wait = best
        if t + wait > a.horizon:
            break
        t += wait
        cash += rate * wait
        cash -= price[i]
        owned[i] += 1
        rate += prod[i]
        purchases.append((t, i + 1, owned[i], price[i], t - last_t))
        if first_buy[i] == math.inf:
            first_buy[i] = t
        last_t = t
        price[i] *= a.growth
    return purchases, first_buy, rate, t


def doublings(purchases, prod_of_tier, end_t):
    """Times at which income first reaches 2x, 4x, 8x ... the income after the first purchase."""
    rate, target, last, out = 0.0, None, 0.0, []
    for t, tier, _cnt, _price, _wait in purchases:
        rate += prod_of_tier[tier - 1]
        if target is None:
            target, last = rate * 2, t
            continue
        while rate >= target:
            out.append({"multiple": 2 ** (len(out) + 1), "at": t, "took": t - last})
            last, target = t, target * 2
    tail = end_t - last  # time spent on the doubling that never finished
    return out, tail


def find_plateaus(dbl, tail, factor, min_s):
    flags = []
    for k in range(1, len(dbl)):
        took, before = dbl[k]["took"], dbl[k - 1]["took"]
        if took > min_s and before > 0 and took > factor * before:
            flags.append((dbl[k]["multiple"], took, before, False))
    if dbl and tail > min_s and tail > factor * dbl[-1]["took"]:
        flags.append((dbl[-1]["multiple"] * 2, tail, dbl[-1]["took"], True))
    return flags


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Time-to-buy table for N idle-game generators with exponential cost scaling; flags plateaus.",
        epilog="Example: python3 idle_curve.py --generators 6 --base-cost 10 --cost-step 11 --growth 1.15 "
               "--base-prod 0.5 --prod-step 8 --horizon 86400")
    ap.add_argument("--generators", type=int, default=5, help="number of generator tiers (default 5)")
    ap.add_argument("--base-cost", type=float, default=10.0, help="first price of tier 1 (default 10)")
    ap.add_argument("--cost-step", type=float, default=12.0, help="price ratio between tiers (default 12)")
    ap.add_argument("--growth", type=float, default=1.15, help="price multiplier per purchase (default 1.15)")
    ap.add_argument("--base-prod", type=float, default=0.5, help="per-second output of one tier-1 generator (default 0.5)")
    ap.add_argument("--prod-step", type=float, default=8.0, help="output ratio between tiers (default 8)")
    ap.add_argument("--start-currency", type=float, default=10.0, help="currency at t=0 (default 10, enough for one tier-1)")
    ap.add_argument("--horizon", type=float, default=6 * 3600, help="simulated seconds (default 21600 = 6 h)")
    ap.add_argument("--max-purchases", type=int, default=5000, help="stop after this many purchases (default 5000)")
    ap.add_argument("--plateau-factor", type=float, default=2.5,
                    help="a doubling this many times slower than the previous one is a plateau (default 2.5)")
    ap.add_argument("--plateau-min", type=float, default=120.0,
                    help="ignore doublings shorter than this many seconds (default 120)")
    ap.add_argument("--every", type=int, default=0, help="also print every k-th purchase (0 = only tier unlocks and plateaus)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of tables")
    a = ap.parse_args(argv)

    if a.generators < 1 or a.base_cost <= 0 or a.base_prod <= 0 or a.growth <= 1 or a.cost_step <= 0 or a.prod_step <= 0:
        print("error: generators >= 1, positive costs/production, and growth > 1 are required", file=sys.stderr)
        return 2
    if a.start_currency < a.base_cost:
        print("warning: start currency can't buy tier 1, and there is no click income, so nothing happens",
              file=sys.stderr)

    purchases, first_buy, rate, end_t = simulate(a)
    prod_of_tier = [a.base_prod * a.prod_step ** i for i in range(a.generators)]
    dbl, tail = doublings(purchases, prod_of_tier, end_t)
    plateaus = find_plateaus(dbl, tail, a.plateau_factor, a.plateau_min)
    never = [i + 1 for i, t in enumerate(first_buy) if t == math.inf]

    if a.json:
        print(json.dumps({
            "unlock_times_s": [None if t == math.inf else round(t, 1) for t in first_buy],
            "purchases": len(purchases), "end_time_s": round(end_t, 1), "final_rate": rate,
            "doublings": [{"multiple": d["multiple"], "at_s": round(d["at"], 1), "took_s": round(d["took"], 1)}
                          for d in dbl],
            "plateaus": [{"multiple": m, "took_s": round(w, 1), "previous_s": round(b, 1), "unfinished": u}
                         for m, w, b, u in plateaus],
            "never_unlocked": never,
        }, indent=2))
        return 1 if plateaus or never else 0

    print("Tier unlocks (first purchase of each generator):")
    print("%5s %12s %12s %10s" % ("tier", "first_price", "unlocked_at", "gap"))
    prev = 0.0
    for i, t in enumerate(first_buy):
        first_price = a.base_cost * a.cost_step ** i
        gap = "" if t == math.inf else fmt_time(t - prev)
        print("%5d %12s %12s %10s" % (i + 1, fmt_num(first_price), fmt_time(t), gap))
        if t != math.inf:
            prev = t
    if a.every:
        print("\nEvery %d-th purchase:" % a.every)
        print("%6s %10s %5s %6s %12s %10s" % ("#", "time", "tier", "owned", "price", "wait"))
        for k, (t, tier, cnt, price, wait) in enumerate(purchases, 1):
            if k % a.every == 0:
                print("%6d %10s %5d %6d %12s %10s" % (k, fmt_time(t), tier, cnt, fmt_num(price), fmt_time(wait)))
    print("\n%d purchases in %s, final income %s/s" % (len(purchases), fmt_time(end_t), fmt_num(rate)))
    print("\nIncome doublings:")
    print("%9s %10s %10s %6s" % ("income", "reached", "took", "ratio"))
    for k, d in enumerate(dbl):
        ratio = "" if k == 0 or dbl[k - 1]["took"] == 0 else "%.1fx" % (d["took"] / dbl[k - 1]["took"])
        print("%9s %10s %10s %6s" % (fmt_mult(d["multiple"]), fmt_time(d["at"]), fmt_time(d["took"]), ratio))
    if plateaus:
        print("\nPLATEAUS (doubling > %.1fx slower than the one before, and > %ds):" % (a.plateau_factor, a.plateau_min))
        for m, took, before, unfinished in plateaus:
            what = "still not reached at the horizon after" if unfinished else "took"
            print("  income %s: %s %s (previous doubling %s)" % (fmt_mult(m), what, fmt_time(took), fmt_time(before)))
        print("Fixes: add a tier or upgrade near that point, lower --growth, or place a prestige reset just before it.")
    if never:
        print("\nNever unlocked within the horizon: tier(s) %s" % ", ".join(map(str, never)))
    if not plateaus and not never:
        print("\nNo plateaus found.")
    return 1 if plateaus or never else 0


if __name__ == "__main__":
    sys.exit(main())
