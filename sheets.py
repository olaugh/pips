#!/usr/bin/env python3
"""
Print the easy puzzles: one puzzle per page at real domino size (1" halves),
plus a separate answer key.

    python easy_puzzles.py   # writes easy_puzzles.json
    python sheets.py         # writes output/mathnight_*.pdf
"""
import json
import os

from domino_sets import Domino, DominoSet
from grid import ConstraintType, Orientation, PlacedDomino, Puzzle, Region
from renderer import PuzzleRenderer

PAGE_W, PAGE_H = 215.9, 279.4
CELL = PuzzleRenderer.CELL_SIZE

KINDS = {"dots": ConstraintType.SUM, "sum": ConstraintType.SUM,
         "equals": ConstraintType.EQUAL, "less": ConstraintType.LESS,
         "greater": ConstraintType.GREATER}

# Colors far apart in both hue and brightness
FILLS = [(250, 205, 150), (196, 170, 225), (186, 225, 165), (160, 205, 240),
         (245, 180, 195)]
INKS = [(175, 95, 20), (100, 60, 150), (55, 115, 45), (30, 95, 155),
        (170, 45, 80)]
INSET = 1.3  # mm between a region's outline and the edge of its squares


def how_to(data):
    """Instruction lines, mentioning only the rules this puzzle uses."""
    if data["level"] == 1:
        return ["Put each domino on top of the matching dots.",
                "An empty square gets a blank side.",
                "You can turn the dominoes."]
    rules = {r["rule"] for r in data["regions"]}
    lines = ["Cover every square. A domino may sit on two colors.",
             "A number: the dots on that color add up to it."]
    if "equals" in rules:
        lines.append("=  means every square of that color has the same number.")
    for rule, sign, word in [("greater", ">", "more"), ("less", "<", "less")]:
        if rule in rules:  # use a number that is really on this page
            n = next(r["target"] for r in data["regions"] if r["rule"] == rule)
            lines.append(f"{sign} {n}  means the dots on that color add up to "
                         f"{word} than {n}.")
    return lines


# Answer key: panels per page, and their scale
KEY_COLS, KEY_ROWS, KEY_SCALE = 2, 3, 0.5


def load(path="easy_puzzles.json"):
    with open(path) as f:
        return json.load(f)


def to_puzzle(data):
    regions = [Region(i, [tuple(c) for c in r["cells"]], KINDS[r["rule"]],
                      r.get("target"))
               for i, r in enumerate(data["regions"])]
    solution = []
    for pair in data["solution"]:
        (a, pa), (b, pb) = sorted((tuple(c), p) for c, p in pair)
        orient = Orientation.HORIZONTAL if a[0] == b[0] else Orientation.VERTICAL
        solution.append(PlacedDomino(Domino(pa, pb), a[0], a[1], orient,
                                     flipped=pa > pb))
    return Puzzle(f"Puzzle {data['number']}", data["level_name"],
                  len(data["shape"]), len(data["shape"][0]), regions,
                  DominoSet([Domino(*d) for d in data["dominoes"]]), solution)


def size_of(data, cell):
    return len(data["shape"][0]) * cell, len(data["shape"]) * cell


def text(r, y, s, size, style="B", color=(40, 40, 40), x=0, w=PAGE_W):
    r.pdf.set_font("Helvetica", style, size)
    r.pdf.set_text_color(*color)
    r.pdf.set_xy(x, y)
    r.pdf.cell(w, size * 0.45, s, align="C")


def draw_dot_board(r, data, x0, y0, cell, solved):
    """Level 1: the answer is printed faintly in the squares, no rules."""
    pdf = r.pdf
    sideways = {c: p.orientation == Orientation.HORIZONTAL
                for p in r.puzzle.solution for c in p.cells()}
    for reg in data["regions"]:
        (row, col), = reg["cells"]
        x, y = x0 + col * cell, y0 + row * cell
        pdf.set_fill_color(250, 246, 240)
        pdf.set_draw_color(120, 110, 100)
        pdf.set_line_width(0.6)
        pdf.rect(x, y, cell, cell, style="DF")
        if not solved:
            r.draw_pips_in_cell(x, y, cell, reg["target"], color=(165, 165, 165),
                                horizontal=sideways[row, col])
    if solved:
        for p in r.puzzle.solution:
            draw_pips(r, p, x0, y0, cell)


def draw_pips(r, placed, x0, y0, cell):
    for (row, col), pips in zip(placed.cells(), placed.pip_values()):
        r.draw_pips_in_cell(x0 + col * cell, y0 + row * cell, cell, pips,
                            horizontal=placed.orientation == Orientation.HORIZONTAL)


def side_lines(cells, cell, x0, y0, inset):
    """Line segments round a region, `inset` mm inside its squares."""
    for row, col in cells:
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            if (row + dr, col + dc) in cells:
                continue
            ends = []
            for sign in (-1, 1):
                ar, ac = sign * abs(dc), sign * abs(dr)  # step along the side
                if (row + ar, col + ac) not in cells:
                    along = cell / 2 - inset
                elif (row + ar + dr, col + ac + dc) in cells:  # inner corner
                    along = cell / 2 + inset
                else:
                    along = cell / 2
                out = cell / 2 - inset
                ends.append((x0 + (col + 0.5) * cell + dc * out + ac / sign * sign * along,
                             y0 + (row + 0.5) * cell + dr * out + ar / sign * sign * along))
            yield ends


def badge_spot(cells, every, cell, x0, y0):
    """Where a region's badge hangs: an open side, centred on the region."""
    for edge, (dr, dc) in [("bottom", (1, 0)), ("right", (0, 1)),
                           ("top", (-1, 0)), ("left", (0, -1))]:
        open_side = [(r, c) for r, c in cells if (r + dr, c + dc) not in every]
        if not open_side:
            continue
        line = max(r * dr + c * dc for r, c in open_side)
        run = [(r, c) for r, c in open_side if r * dr + c * dc == line]
        row = sum(r for r, _ in run) / len(run)
        col = sum(c for _, c in run) / len(run)
        x = x0 + (col + 0.5 + dc * 0.5) * cell - dc * INSET
        y = y0 + (row + 0.5 + dr * 0.5) * cell - dr * INSET
        return x, y, edge
    r, c = min(cells)
    return x0 + (c + 0.5) * cell, y0 + r * cell, "top"


def draw_regions(r, data, x0, y0, scale, solved):
    pdf, cell = r.pdf, CELL * scale
    regions = [{tuple(c) for c in reg["cells"]} for reg in data["regions"]]
    every = set().union(*regions)

    colors = []  # neighbouring regions never share a color
    for i, cells in enumerate(regions):
        near = {(a + da, b + db) for a, b in cells
                for da in (-1, 0, 1) for db in (-1, 0, 1)}
        taken = [colors[j] for j in range(i) if regions[j] & near]
        colors.append(min(range(len(FILLS)),
                          key=lambda k: (taken.count(k), colors.count(k))))

    for cells, k in zip(regions, colors):
        pdf.set_fill_color(*FILLS[k])
        for row, col in cells:
            pdf.rect(x0 + col * cell, y0 + row * cell, cell, cell, style="F")
    pdf.set_draw_color(150, 150, 150)
    pdf.set_line_width(0.3)
    for row, col in every:
        pdf.rect(x0 + col * cell, y0 + row * cell, cell, cell, style="D")
    for cells in regions:  # white gap between neighbouring regions
        pdf.set_draw_color(255, 255, 255)
        pdf.set_line_width(2 * INSET * scale)
        for (ax, ay), (bx, by) in side_lines(cells, cell, x0, y0, 0):
            pdf.line(ax, ay, bx, by)
    for cells, k in zip(regions, colors):
        pdf.set_draw_color(*INKS[k])
        pdf.set_line_width(1.4 * scale)
        for (ax, ay), (bx, by) in side_lines(cells, cell, x0, y0, INSET * scale):
            pdf.line(ax, ay, bx, by)

    if solved:
        for p in r.puzzle.solution:
            draw_pips(r, p, x0, y0, cell)
        draw_outlines(r, x0, y0, cell)

    for reg, cells, k in zip(data["regions"], regions, colors):
        rule, target = reg["rule"], reg.get("target")
        label = {"equals": "=", "greater": f"> {target}",
                 "less": f"< {target}"}.get(rule, str(target))
        x, y, edge = badge_spot(cells, every, cell, x0, y0)
        # push out by the depth of the badge's tab so a domino won't hide it
        dx, dy = {"bottom": (0, 1), "top": (0, -1),
                  "right": (1, 0), "left": (-1, 0)}[edge]
        r._draw_semicircle_badge(x + 2 * scale * dx, y + 2 * scale * dy,
                                 14 * scale, INKS[k], label, edge)


def draw_outlines(r, x0, y0, cell):
    """Heavy outline round each domino, on top of the region borders."""
    r.pdf.set_draw_color(20, 20, 20)
    r.pdf.set_line_width(0.9)
    for p in r.puzzle.solution:
        (r1, c1), (r2, c2) = p.cells()
        r._draw_rounded_rect(x0 + c1 * cell + 1.2, y0 + r1 * cell + 1.2,
                             (c2 - c1 + 1) * cell - 2.4,
                             (r2 - r1 + 1) * cell - 2.4, 2, fill=False)


def draw_board(r, data, x0, y0, scale, solved):
    r.puzzle = to_puzzle(data)
    if data["level"] == 1:
        draw_dot_board(r, data, x0, y0, CELL * scale, solved)
        if solved:
            draw_outlines(r, x0, y0, CELL * scale)
    else:
        draw_regions(r, data, x0, y0, scale, solved)


def puzzle_page(r, data):
    r.pdf.add_page()
    level = data["level"]
    text(r, 12, f"Puzzle {data['number']}", 30)
    text(r, 27, f"Level {level}: {data['level_name']}", 16, color=(100, 100, 100))
    for i, line in enumerate(how_to(data)):
        text(r, 37 + i * 6.5, line, 13, style="")

    w, h = size_of(data, CELL)
    draw_board(r, data, (PAGE_W - w) / 2, 64 + (108 - h) / 2, 1.0, False)

    text(r, 186, "Get these dominoes:", 16)
    tiles = data["dominoes"]
    for i, (low, high) in enumerate(tiles):
        per = 3 if len(tiles) > 4 else 2
        row, col = divmod(i, per)
        in_row = min(per, len(tiles) - row * per)
        x = (PAGE_W - in_row * CELL * 2 - (in_row - 1) * 12) / 2 + col * (CELL * 2 + 12)
        r.draw_domino_tile(x, 198 + row * (CELL + 8), Domino(low, high),
                           cell_size=CELL)


def key_origin(index, data):
    """Page and top-left corner of puzzle number index+1 in the answer key."""
    page, slot = divmod(index, KEY_COLS * KEY_ROWS)
    row, col = divmod(slot, KEY_COLS)
    pw, ph = PAGE_W / KEY_COLS, (PAGE_H - 20) / KEY_ROWS
    w, h = size_of(data, CELL * KEY_SCALE)
    return page, col * pw + (pw - w) / 2, 20 + row * ph + 10 + (ph - 16 - h) / 2


def answer_key(r, puzzles):
    for i, data in enumerate(puzzles):
        page, x, y = key_origin(i, data)
        if i % (KEY_COLS * KEY_ROWS) == 0:
            r.pdf.add_page()
            text(r, 8, "ANSWER KEY (for grown-ups)", 18)
        row, col = divmod(i % (KEY_COLS * KEY_ROWS), KEY_COLS)
        text(r, 20 + row * (PAGE_H - 20) / KEY_ROWS, f"Puzzle {data['number']}", 13,
             x=col * PAGE_W / KEY_COLS, w=PAGE_W / KEY_COLS)
        draw_board(r, data, x, y, KEY_SCALE, True)


def new_renderer(puzzle):
    r = PuzzleRenderer(puzzle)
    r.pdf.set_auto_page_break(auto=False)
    return r


def main():
    puzzles = load()
    os.makedirs("output", exist_ok=True)

    r = new_renderer(to_puzzle(puzzles[0]))
    for data in puzzles:
        puzzle_page(r, data)
    r.pdf.output("output/mathnight_puzzles.pdf")

    r = new_renderer(to_puzzle(puzzles[0]))
    answer_key(r, puzzles)
    r.pdf.output("output/mathnight_answers.pdf")
    print("Wrote output/mathnight_puzzles.pdf and output/mathnight_answers.pdf")


if __name__ == "__main__":
    main()
