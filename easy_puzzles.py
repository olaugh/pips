#!/usr/bin/env python3
"""
Pips puzzles for math night, mostly very easy, all cut from ONE double-six set.

No domino appears in two puzzles, so all of them can be out on the tables at
once from a single box. Writes easy_puzzles.json.

Ease is measured, not guessed: `ease` is the chance that a child who places
any domino that doesn't yet break a rule, without ever taking one back, ends
up solved.
"""
import itertools
import json
import random
from functools import lru_cache
from multiprocessing import Pool

# Shapes: '#' is a cell.
SHAPES = {
    2: [["##", "##"], ["####"], ["###", "..#"], ["##.", ".##"]],
    3: [["###", "###"], ["####", "#..#"], ["##..", ".##.", "..##"],
        ["####", ".##."], ["###.", "..##", "...#"]],
    4: [["####", "####"], ["###", "#.#", "###"], ["##..", "####", "..##"],
        [".##.", "####", ".##."]],
}

# (level name, number of puzzles by domino count, allowed rules, a rule each
# puzzle must use, max pips per domino)
LEVELS = [
    ("Match the Dots", [2, 2, 3], {"dots"}, None, 7),
    ("Count and Add", [2, 2, 3], {"sum"}, None, 8),
    ("Same or Total", [3, 3], {"sum", "equals"}, "equals", 12),
    ("Challenge", [4, 4], {"sum", "equals", "less", "greater"}, "compare", 12),
]

# Least share of squares that sit in regions of two or more, so that the upper
# levels need adding or comparing and are not just more dot matching.
MIN_JOINED = {"Count and Add": 0.5, "Same or Total": 0.6, "Challenge": 0.65}

DOUBLE_SIX = [(a, b) for a in range(7) for b in range(a, 7)]


def cells_of(shape):
    return [(r, c) for r, row in enumerate(shape)
            for c, ch in enumerate(row) if ch == "#"]


def neighbours(cell):
    r, c = cell
    return [(r + 1, c), (r, c + 1), (r - 1, c), (r, c - 1)]


def tilings(cells):
    if not cells:
        yield []
        return
    first = min(cells)
    for other in neighbours(first):
        if other in cells:
            for rest in tilings(cells - {first, other}):
                yield [(first, other)] + rest


def region_ok(rule, target, values, size):
    """Can a region with `values` filled in (out of `size`) still be satisfied?"""
    full = len(values) == size
    total = sum(values)
    if rule == "equals":
        return len(set(values)) <= 1
    if rule in ("sum", "dots"):
        return total == target if full else total <= target
    if rule == "less":
        return total < target
    if rule == "greater":
        return total > target if full else total + 6 * (size - len(values)) > target
    return True


def analyse(cells, regions, dominoes):
    """Return (set of solutions as value tuples, ease)."""
    order = sorted(cells)
    where = {cell: i for i, r in enumerate(regions) for cell in r["cells"]}

    def legal(values):
        for i in {where[c] for c in values}:
            r = regions[i]
            vals = [values[c] for c in r["cells"] if c in values]
            if not region_ok(r["rule"], r.get("target"), vals, len(r["cells"])):
                return False
        return True

    solutions = set()

    @lru_cache(maxsize=None)
    def play(filled, used):
        values = dict(filled)
        if len(values) == len(order):
            solutions.add(tuple(values[c] for c in order))
            return 1.0
        moves = set()
        for i, (a, b) in enumerate(dominoes):
            if i in used:
                continue
            for x in order:
                for y in neighbours(x):
                    if x in values or y in values or y not in where:
                        continue
                    new = {**values, x: a, y: b}
                    if legal(new):
                        moves.add((tuple(sorted(new.items())), used | {i}))
        if not moves:
            return 0.0
        return sum(play(*m) for m in moves) / len(moves)

    ease = play((), frozenset())
    return solutions, ease


def random_regions(cells, rng, max_size):
    left = set(cells)
    out = []
    while left:
        region = [rng.choice(sorted(left))]
        left.remove(region[0])
        want = rng.choices(range(1, max_size + 1), [5, 4, 2][:max_size])[0]
        while len(region) < want:
            frontier = sorted({n for c in region for n in neighbours(c)} & left)
            if not frontier:
                break
            pick = rng.choice(frontier)
            region.append(pick)
            left.remove(pick)
        out.append(sorted(region))
    return out


def give_rules(parts, values, allowed, rng):
    regions = []
    for part in parts:
        vals = [values[c] for c in part]
        total = sum(vals)
        region = {"cells": part, "rule": "sum", "target": total}
        if "equals" in allowed and len(part) > 1 and len(set(vals)) == 1:
            region = {"cells": part, "rule": "equals"}
        elif "less" in allowed and rng.random() < 0.3:
            if rng.random() < 0.5 and total <= 4:
                region = {"cells": part, "rule": "less",
                          "target": total + rng.choice([1, 2])}
            elif total >= 2:
                region = {"cells": part, "rule": "greater",
                          "target": total - rng.choice([1, 2])}
        regions.append(region)
    return regions


def placements(cells, regions, dominoes):
    """Every distinct way to lay the dominoes so that all rules hold."""
    found = set()
    for tiling in tilings(set(cells)):
        for order in itertools.permutations(dominoes):
            for turns in itertools.product((False, True), repeat=len(order)):
                values, tiles = {}, []
                for (x, y), (a, b), turn in zip(tiling, order, turns):
                    values[x], values[y] = (b, a) if turn else (a, b)
                    tiles.append(((x, values[x]), (y, values[y])))
                if all(region_ok(r["rule"], r.get("target"),
                                 [values[c] for c in r["cells"]], len(r["cells"]))
                       for r in regions):
                    found.add(frozenset(tiles))
    return found


def build(dominoes, allowed, must, joined, rng, tries):
    """Easiest uniquely-solvable puzzle found for these dominoes, or None."""
    best = None
    for _ in range(tries):
        shape = rng.choice(SHAPES[len(dominoes)])
        cells = set(cells_of(shape))
        tiling = rng.choice(list(tilings(cells)))
        order = rng.sample(dominoes, len(dominoes))
        key = []
        values = {}
        for (x, y), (a, b) in zip(tiling, order):
            if rng.random() < 0.5:
                a, b = b, a
            values[x], values[y] = a, b
            key.append([[list(x), a], [list(y), b]])

        if allowed == {"dots"}:
            regions = [{"cells": [c], "rule": "dots", "target": values[c]}
                       for c in sorted(cells)]
        else:
            parts = random_regions(cells, rng, 2 if "less" not in allowed else 3)
            regions = give_rules(parts, values, allowed, rng)

        if sum(len(r["cells"]) for r in regions
               if len(r["cells"]) > 1) < joined * len(cells):
            continue
        rules = {r["rule"] for r in regions}
        if must == "equals" and "equals" not in rules:
            continue
        if must == "compare" and not rules & {"less", "greater"}:
            continue

        solutions, ease = analyse(cells, regions, dominoes)
        if (len(solutions) == 1 and (best is None or ease > best["ease"])
                and len(placements(cells, regions, dominoes)) == 1):
            best = {"shape": shape, "dominoes": sorted(dominoes),
                    "regions": regions, "solution": key, "ease": round(ease, 3)}
    return best


def make_box(seed):
    """Partition all 28 tiles into the level plan, or None if a level fails."""
    rng = random.Random(seed)
    left = list(DOUBLE_SIX)
    puzzles = []
    for level, (name, sizes, allowed, must, cap) in enumerate(LEVELS, 1):
        first = len(puzzles)
        for size in sizes:
            best = None
            for _ in range(6):
                pool = [d for d in left if sum(d) <= cap]
                if len(pool) < size:
                    return None
                tiles = rng.sample(pool, size)
                found = build(tiles, allowed, must,
                                  MIN_JOINED.get(name, 0), rng, 250)
                if found and (best is None or found["ease"] > best["ease"]):
                    best = found
            if not best:
                return None
            for d in best["dominoes"]:
                left.remove(d)
            puzzles.append({"level": level, "level_name": name, **best})
        puzzles[first:] = sorted(puzzles[first:], key=lambda p: -p["ease"])
    assert not left
    for number, p in enumerate(puzzles, 1):
        p["number"] = number
    return puzzles


# What gets printed, as numbers in the ten-puzzle box: two of each easy level
# and one challenge. The dominoes of the others go to the harder last puzzle.
KEEP = [1, 2, 4, 6, 7, 8, 10]
# Solid rectangles can be laid out 11 to 13 ways, so placing is a puzzle too
BUSTER_SHAPES = [["####", "####", "####"], ["######", "######"]]


def solve(cells, regions, dominoes):
    """Backtracking count: (up to 2 placements, positions looked at)."""
    order = sorted(cells)
    where = {cell: r for r in regions for cell in r["cells"]}
    values, found, nodes = {}, [], [0]

    def place(left, tiles):
        nodes[0] += 1
        a = next((c for c in order if c not in values), None)
        if a is None:
            found.append(tiles)
            return
        for b in [(a[0] + 1, a[1]), (a[0], a[1] + 1)]:
            if b not in where or b in values:
                continue
            for i, (low, high) in enumerate(left):
                for x, y in {(low, high), (high, low)}:
                    values[a], values[b] = x, y
                    if all(region_ok(r["rule"], r.get("target"),
                                     [values[c] for c in r["cells"] if c in values],
                                     len(r["cells"])) for r in (where[a], where[b])):
                        place(left[:i] + left[i + 1:], tiles + [((a, x), (b, y))])
                    del values[a], values[b]
                    if len(found) > 1:
                        return

    place(list(dominoes), [])
    return found, nodes[0]


def searched_puzzle(spare, size, shapes, rank, seed=5, wanted=250):
    """One answer and real backtracking. `rank` (0 to 1) picks how hard,
    by positions looked at, among the candidates found."""
    rng = random.Random(seed)
    allowed = {"sum", "equals", "less", "greater"}
    unique = []
    for _ in range(200000):
        if len(unique) == wanted:
            break
        dominoes = sorted(rng.sample(spare, size))
        shape = rng.choice(shapes)
        cells = set(cells_of(shape))
        values = {}
        for (x, y), (a, b) in zip(rng.choice(list(tilings(cells))),
                                  rng.sample(dominoes, size)):
            values[x], values[y] = (a, b) if rng.random() < 0.5 else (b, a)
        regions = give_rules(random_regions(cells, rng, 3), values, allowed, rng)
        rules = [r["rule"] for r in regions]
        joined = sum(len(r["cells"]) for r in regions if len(r["cells"]) > 1)
        if ("equals" not in rules or not {"less", "greater"} & set(rules)
                or joined < 0.75 * len(cells)):
            continue
        # A badge hangs outside the board, so every region needs an open side
        if any(all(n in cells for c in r["cells"] for n in neighbours(c))
               for r in regions):
            continue
        found, nodes = solve(cells, regions, dominoes)
        if len(found) == 1:
            unique.append((nodes, len(unique), {
                "shape": shape, "dominoes": dominoes, "regions": regions,
                "solution": [[[list(c), v] for c, v in tile] for tile in found[0]]}))
    unique.sort()
    nodes, _, puzzle = unique[int(len(unique) * rank)]
    print(f"searched, {size} dominoes: {nodes} positions, median of candidates "
          f"{unique[len(unique) // 2][0]}")
    return puzzle


def main():
    best = None
    with Pool() as pool:
        boxes = pool.map(make_box, range(16))
    for seed, box in enumerate(boxes):
        if box:
            worst = min(p["ease"] for p in box)
            mean = sum(p["ease"] for p in box) / len(box)
            print(f"seed {seed}: worst ease {worst:.2f}, mean {mean:.2f}", flush=True)
            if best is None or (worst, mean) > best[0]:
                best = ((worst, mean), box)
    kept = [p for p in best[1] if p["number"] in KEEP]
    used = {tuple(d) for p in kept for d in p["dominoes"]}
    # Upper part of the range, short of the nastiest ones
    buster = searched_puzzle([d for d in DOUBLE_SIX if d not in used],
                             6, BUSTER_SHAPES, 0.85)
    # The last kept puzzle (challenge 10) only shaped the pool above; a medium
    # puzzle takes its place, from whatever the others leave over
    kept.pop()
    used = {tuple(d) for p in kept + [buster] for d in p["dominoes"]}
    medium = searched_puzzle([d for d in DOUBLE_SIX if d not in used],
                             5, [["#####", "#####"]], 0.6)
    kept.append({"level": 4, "level_name": "Medium", **medium})
    kept.append({"level": 5, "level_name": "Brain Buster", **buster})
    for number, p in enumerate(kept, 1):
        p["number"] = number
    best = (best[0], kept)
    with open("easy_puzzles.json", "w") as f:
        json.dump(best[1], f, indent=1)
    for p in best[1]:
        print(p["number"], p["level_name"], p["dominoes"], "ease", p.get("ease"))


if __name__ == "__main__":
    main()
