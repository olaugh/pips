#!/usr/bin/env python3
"""
Independent check of the puzzles and of the PRINTED answer key.

Shares no solving code with easy_puzzles.py. For each puzzle it brute-forces
every way of laying the listed dominoes on the board, then reads the black
dots back out of the answer PDF and compares.
"""
import itertools

import pymupdf

from sheets import CELL, KEY_SCALE, key_origin, load

MM = 72 / 25.4


def satisfied(region, board):
    values = [board[tuple(c)] for c in region["cells"]]
    rule, target = region["rule"], region.get("target")
    if rule == "equals":
        return len(set(values)) == 1
    if rule == "less":
        return sum(values) < target
    if rule == "greater":
        return sum(values) > target
    return sum(values) == target


def all_solutions(puzzle):
    cells = sorted((r, c) for r, line in enumerate(puzzle["shape"])
                   for c, ch in enumerate(line) if ch == "#")
    found = set()

    def place(board, left, tiles):
        empty = [c for c in cells if c not in board]
        if not empty:
            if all(satisfied(r, board) for r in puzzle["regions"]):
                found.add(tiles)
            return
        a = empty[0]
        for b in [(a[0] + 1, a[1]), (a[0], a[1] + 1)]:
            if b in empty:
                for i, (low, high) in enumerate(left):
                    for x, y in {(low, high), (high, low)}:
                        place({**board, a: x, b: y}, left[:i] + left[i + 1:],
                              tiles | {((a, x), (b, y))})

    place({}, puzzle["dominoes"], frozenset())
    return cells, found


def printed_values(page, puzzle, x0, y0, cells):
    """Count black dots inside each square of one answer panel."""
    size = CELL * KEY_SCALE
    counts = dict.fromkeys(cells, 0)
    for d in page.get_drawings():
        fill = d.get("fill")
        if not fill or max(abs(v - 40 / 255) for v in fill) > 0.01:
            continue
        x = (d["rect"].x0 + d["rect"].x1) / 2 / MM
        y = (d["rect"].y0 + d["rect"].y1) / 2 / MM
        cell = (int((y - y0) // size), int((x - x0) // size))
        if cell in counts:
            counts[cell] += 1
    return tuple(counts[c] for c in cells)


def main():
    puzzles = load()
    key = pymupdf.open("output/mathnight_answers.pdf")
    used = [tuple(d) for p in puzzles for d in p["dominoes"]]
    problems = []
    if len(used) != len(set(used)):
        problems.append("a domino is used in two puzzles")

    for i, puzzle in enumerate(puzzles):
        cells, solutions = all_solutions(puzzle)
        page, x0, y0 = key_origin(i, puzzle)
        printed = printed_values(key[page], puzzle, x0, y0, cells)
        key_tiles = frozenset(
            tuple(sorted((tuple(c), p) for c, p in pair))
            for pair in puzzle["solution"])
        board = dict(half for tile in key_tiles for half in tile)
        ok = solutions == {key_tiles} and printed == tuple(board[c] for c in cells)
        print(f"puzzle {puzzle['number']:2}: {len(solutions)} way(s) to place, "
              f"printed key {'matches' if ok else 'DOES NOT MATCH'}")
        if not ok:
            problems.append(f"puzzle {puzzle['number']}")

    print(f"{len(used)} dominoes used, {len(set(used))} different")
    if problems:
        raise SystemExit(f"FAILED: {problems}")
    print("All checks passed.")


if __name__ == "__main__":
    main()
