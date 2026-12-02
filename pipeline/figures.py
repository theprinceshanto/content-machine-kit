"""Diagrams for carousel slides, drawn as inline SVG in the brand colours.

A slide's `visual:` line names a kind and its items:

    visual: list | groceries ; mobile top-up ; *03:12, new country ; electricity bill

A leading * marks the one item shown in the accent colour. Every figure is 888 units wide, so it
keeps its proportions in the slide, and its type is large enough to read in the feed.

    list      rows, one highlighted
    flow      a > b > c           boxes joined by arrows (horizontal if short, else vertical)
    branch    root > a ; b ; c    one box fanning out
    loop      a > b > c           a cycle
    layers    outer > ... > inner nested boxes
    bars      a=3 ; b=9           horizontal bars
    curve     y label ; x label ; down | up | valley
    compare   A: x ; y || B: x    two cards
    grid      a ; b ; c ; d       a 2 x 2 grid
    scale     small ; mid ; large circles of growing size
    clusters  A ; B ; C           three groups of dots
    formula   P(Y | X) ; *a class one big line each
    question  (any text)          a large question mark
"""
import html
import math
import random

W = 888
RED = "#2F66D0"          # the accent colour; these defaults are replaced by brand.json through configure()
PAPER = "#FAFAF7"
GREY = "#8E8E88"
SANS = "Jost"
MONO = "JetBrains Mono"

KINDS = ("list", "flow", "branch", "loop", "layers", "bars", "curve", "compare", "grid", "scale",
         "clusters", "formula", "question")


class FigureError(ValueError):
    pass


def configure(accent, paper, muted, sans, mono):
    global RED, PAPER, GREY, SANS, MONO
    RED, PAPER, GREY, SANS, MONO = accent, paper, muted, sans, mono


def font(name):
    return f"'{name}',{'monospace' if name == MONO else 'sans-serif'}"


def esc(text):
    return html.escape(text, quote=False)


def items(spec, sep=";"):
    """[(label, highlighted)] from 'a ; *b ; c'."""
    out = []
    for raw in spec.split(sep):
        raw = raw.strip()
        if raw:
            out.append((raw.lstrip("*").strip(), raw.startswith("*")))
    return out


def wrap(text, limit):
    lines, line = [], ""
    words = []
    for word in text.split():
        if len(word) > limit and "-" in word:
            head, _, tail = word.partition("-")
            words += [head + "-", tail]
        else:
            words.append(word)
    for word in words:
        if line and len(line) + 1 + len(word) > limit:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines


def svg(height, body, label):
    # A margin around the drawing keeps the outer strokes from being clipped.
    return (f'<svg class="dg" viewBox="-8 -8 {W + 16} {height + 16}" role="img" aria-label="{esc(label)}" '
            f'style="font-family:{font(SANS)};overflow:hidden">{body}</svg>')


def text(x, y, s, size=52, anchor="start", fill=None, weight=400, mono=False):
    family = font(MONO if mono else SANS)
    colour = f' fill="{fill}"' if fill else ' style="fill:var(--base)"'
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"'
            f' font-family="{family}"{colour}>{esc(s)}</text>')


def box(x, y, w, h, label, hot, ground, size=50, mono=False):
    fill = RED if hot else ground
    stroke = RED if hot else "var(--base)"
    ink = PAPER if hot else None
    body = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="4"/>'
    lines = wrap(label, max(6, int(w / (size * 0.52))))[:3]
    top = y + h / 2 - (len(lines) - 1) * size * 0.58 + size * 0.34
    for i, line in enumerate(lines):
        body += text(x + w / 2, top + i * size * 1.16, line, size, "middle", ink, 500 if hot else 400, mono)
    return body


def arrow(x1, y1, x2, y2):
    angle = math.atan2(y2 - y1, x2 - x1)
    a = (x2 - 22 * math.cos(angle - .5), y2 - 22 * math.sin(angle - .5))
    b = (x2 - 22 * math.cos(angle + .5), y2 - 22 * math.sin(angle + .5))
    return (f'<path d="M{x1} {y1} L{x2} {y2} M{a[0]:.1f} {a[1]:.1f} L{x2} {y2} L{b[0]:.1f} {b[1]:.1f}" '
            f'fill="none" style="stroke:var(--base)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')


# ---------- kinds ----------
def f_list(spec, ground):
    rows = items(spec)[:5]
    h = min(130, 580 // len(rows))
    body = ""
    for i, (label, hot) in enumerate(rows):
        y = i * h
        if hot:
            body += f'<rect x="0" y="{y}" width="{W}" height="{h}" fill="{RED}"/>'
        else:
            body += f'<line x1="0" y1="{y + h}" x2="{W}" y2="{y + h}" stroke="{GREY}" stroke-width="2"/>'
        body += text(28, y + h / 2 + 22, label, 64, fill=PAPER if hot else None, weight=500 if hot else 400)
    if not rows[0][1]:
        body += f'<line x1="0" y1="0" x2="{W}" y2="0" style="stroke:var(--base)" stroke-width="4"/>'
    return svg(len(rows) * h + 4, body, "A list")


def f_flow(spec, ground):
    nodes = items(spec, ">")
    if len(nodes) < 2:
        raise FigureError("flow needs at least two items joined by >")
    horizontal = len(nodes) <= 3 and max(len(n) for n, _ in nodes) <= 8
    body = ""
    if horizontal:
        gap = 76
        w = (W - gap * (len(nodes) - 1)) / len(nodes)
        for i, (label, hot) in enumerate(nodes):
            x = i * (w + gap)
            body += box(x, 20, w, 270, label, hot, ground, 58)
            if i:
                body += arrow(x - gap + 8, 155, x - 8, 155)
        return svg(310, body, "Steps in order")
    nodes = nodes[:5]
    h, gap = (112, 48) if len(nodes) <= 4 else (92, 38)
    for i, (label, hot) in enumerate(nodes):
        y = i * (h + gap)
        body += box(0, y, W, h, label, hot, ground, 56)
        if i:
            body += arrow(W / 2, y - gap + 6, W / 2, y - 6)
    return svg(len(nodes) * h + (len(nodes) - 1) * gap, body, "Steps in order")


def f_branch(spec, ground):
    if ">" not in spec:
        raise FigureError("branch needs 'root > a ; b ; c'")
    root_spec, leaves_spec = spec.split(">", 1)
    (root, root_hot), = items(root_spec)[:1]
    leaves = items(leaves_spec)[:6]
    cols, lw, lh, gap = 2, 424, 128, 30
    rows = math.ceil(len(leaves) / cols)
    top = 190
    trunk_end = top + (rows - 1) * (lh + gap) + lh / 2
    body = f'<line x1="{W / 2}" y1="128" x2="{W / 2}" y2="{trunk_end}" style="stroke:var(--base)" stroke-width="4"/>'
    body += box(W / 2 - 300, 0, 600, 128, root, root_hot, ground, 56)
    for i, (label, hot) in enumerate(leaves):
        r, c = divmod(i, cols)
        x, y = c * (lw + 40), top + r * (lh + gap)
        mid = y + lh / 2
        stub_from, stub_to = (x + lw, W / 2) if c == 0 else (x, W / 2)
        body += f'<line x1="{stub_from}" y1="{mid}" x2="{stub_to}" y2="{mid}" style="stroke:var(--base)" stroke-width="4"/>'
        body += box(x, y, lw, lh, label, hot, ground, 52)
    return svg(int(top + rows * lh + (rows - 1) * gap), body, "One idea branching")


def f_loop(spec, ground):
    nodes = items(spec, ">")
    if not 3 <= len(nodes) <= 4:
        raise FigureError("loop needs three or four items joined by >")
    cx, cy, r = W / 2, 290, 215
    angles = [-90, 30, 150] if len(nodes) == 3 else [-90, 0, 90, 180]
    body = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" style="stroke:var(--base)" stroke-width="4"/>'
    for i, a in enumerate(angles):
        nxt = angles[(i + 1) % len(angles)]
        nxt = nxt + 360 if nxt <= a else nxt
        mid = math.radians((a + nxt) / 2)
        px, py = cx + r * math.cos(mid), cy + r * math.sin(mid)
        tx, ty = -math.sin(mid), math.cos(mid)
        tip = (px + tx * 26, py + ty * 26)
        left = (px - tx * 14 + math.cos(mid) * 22, py - ty * 14 + math.sin(mid) * 22)
        right = (px - tx * 14 - math.cos(mid) * 22, py - ty * 14 - math.sin(mid) * 22)
        body += (f'<path d="M{left[0]:.1f} {left[1]:.1f} L{tip[0]:.1f} {tip[1]:.1f} L{right[0]:.1f} {right[1]:.1f}" '
                 f'fill="none" style="stroke:var(--base)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
    for (label, hot), a in zip(nodes, angles):
        x, y = cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))
        body += box(x - 150, y - 62, 300, 124, label, hot, ground, 56)
    return svg(int(cy + r * (0.5 if len(nodes) == 3 else 1) + 70), body, "A repeating cycle")


def f_layers(spec, ground):
    levels = items(spec, ">")[:4]
    if len(levels) < 2:
        raise FigureError("layers needs two to four items joined by >")
    H, step, side, bottom = 600, 100, 36, 30
    body = ""
    for i, (label, hot) in enumerate(levels):
        x, y = i * side, i * step
        w, h = W - 2 * x, H - y - i * bottom
        fill = RED if hot else ground
        body += f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{RED if hot else "var(--base)"}" stroke-width="4"/>'
        body += text(x + 30, y + 68, label, 58, fill=PAPER if hot else None, weight=500)
    return svg(H, body, "Nested layers, each inside the one before")


def f_bars(spec, ground):
    rows = []
    for label, hot in items(spec)[:5]:
        name, _, value = label.rpartition("=")
        try:
            rows.append((name.strip(), float(value), hot))
        except ValueError:
            raise FigureError("bars items look like 'label=3'")
    top = max(v for _, v, _ in rows) or 1
    h, body = 116, ""
    for i, (name, value, hot) in enumerate(rows):
        y = i * h
        body += text(0, y + 72, name, 54)
        width = max(16, (W - 420) * value / top)
        body += f'<rect x="420" y="{y + 20}" width="{width:.0f}" height="76" fill="{RED if hot else GREY}"/>'
    return svg(len(rows) * h, body, "Bars of different length")


def f_curve(spec, ground):
    parts = [p.strip() for p in spec.split(";")]
    ylab, xlab, shape = (parts + ["", "", "down"])[:3]
    shapes = {"down": "M90 60 C150 330 300 400 840 410", "up": "M90 410 C300 400 520 330 840 60",
              "valley": "M90 80 C250 480 640 480 840 90"}
    if shape not in shapes:
        raise FigureError("curve shape must be down, up or valley")
    end = {"down": (840, 410), "up": (840, 60), "valley": (465, 372)}[shape]
    body = f'<path d="M50 20 V460 H870" fill="none" style="stroke:var(--base)" stroke-width="4"/>'
    body += f'<path d="{shapes[shape]}" fill="none" style="stroke:var(--base)" stroke-width="7"/>'
    body += f'<circle cx="{end[0]}" cy="{end[1]}" r="24" fill="{RED}"/>'
    body += text(76, 52, ylab, 46, mono=True) + text(870, 520, xlab, 46, "end", mono=True)
    return svg(540, body, "A curve with its key point marked")


def f_compare(spec, ground):
    sides = spec.split("||")
    if len(sides) != 2:
        raise FigureError("compare needs 'A: x ; y || B: x ; y'")
    cards, tallest = [], 0
    for side in sides:
        title, _, rest = side.partition(":")
        (name, hot), = items(title)[:1]
        lines = []
        for item, _ in items(rest)[:3]:
            lines += wrap(item, 12) + [""]
        cards.append((name, hot, lines[:-1] if lines else []))
        tallest = max(tallest, len(lines) + 2 * len(wrap(name, 11)))
    h = 90 + tallest * 62
    body = ""
    for i, (name, hot, lines) in enumerate(cards):
        x = i * 464
        body += f'<rect x="{x}" y="0" width="424" height="{h}" fill="{RED if hot else ground}" stroke="{RED if hot else "var(--base)"}" stroke-width="4"/>'
        head = wrap(name, 11)
        for k, part in enumerate(head):
            body += text(x + 30, 88 + k * 62, part, 54, fill=PAPER if hot else None, weight=500)
        for j, line in enumerate(lines):
            body += text(x + 30, 88 + len(head) * 62 + 44 + j * 60, line, 48, fill=PAPER if hot else None)
    return svg(h, body, "Two things side by side")


def f_grid(spec, ground):
    cells = items(spec)[:4]
    body, h = "", 270
    for i, (label, hot) in enumerate(cells):
        r, c = divmod(i, 2)
        body += box(c * 464, r * (h + 40), 424, h, label.replace("-", "-​"), hot, ground, 62)
    return svg((len(cells) + 1) // 2 * h + ((len(cells) + 1) // 2 - 1) * 40, body, "Four cells")


def f_scale(spec, ground):
    sizes = items(spec)[:3]
    radii = [70, 130, 200][:len(sizes)] if len(sizes) == 3 else [110, 200][:len(sizes)]
    total, gap = sum(2 * r for r in radii), 44
    x = (W - total - gap * (len(radii) - 1)) / 2
    body = ""
    for (label, hot), r in zip(sizes, radii):
        cx = x + r
        body += f'<circle cx="{cx:.0f}" cy="{420 - r}" r="{r}" fill="{RED if hot else "none"}" stroke="{RED if hot else "var(--base)"}" stroke-width="4"/>'
        body += text(cx, 490, label, 56, "middle", weight=500 if hot else 400)
        x += 2 * r + gap
    return svg(500, body, "Circles of growing size")


def f_clusters(spec, ground):
    groups = items(spec)[:3]
    centres = [(190, 150), (680, 120), (430, 330)]
    rng, body = random.Random(7), ""
    for (label, hot), (cx, cy) in zip(groups, centres):
        for _ in range(9):
            a, d = rng.uniform(0, 6.28), rng.uniform(0, 105)
            body += f'<circle cx="{cx + d * math.cos(a):.0f}" cy="{cy + d * math.sin(a):.0f}" r="21" fill="{RED if hot else GREY}"/>'
        body += text(cx, cy + 170, label, 54, "middle", weight=500 if hot else 400)
    return svg(560, body, "Three groups of dots")


def f_formula(spec, ground):
    lines = items(spec)[:3]
    body = ""
    for i, (label, hot) in enumerate(lines):
        size = max(40, min(92, int(W / (max(len(label), 1) * 0.62))))
        y = i * 190 + 120
        body += text(0, y, label, size, fill=RED if hot else None, mono=True)
        body += f'<line x1="0" y1="{y + 36}" x2="{W}" y2="{y + 36}" stroke="{GREY}" stroke-width="2"/>'
    return svg(len(lines) * 190 + 20, body, "Large formulas")


def f_question(spec, ground):
    return svg(520, f'<text x="{W / 2}" y="470" font-size="620" font-weight="500" text-anchor="middle" fill="{RED}">?</text>', "A question mark")


DRAW = {"list": f_list, "flow": f_flow, "branch": f_branch, "loop": f_loop, "layers": f_layers, "bars": f_bars,
        "curve": f_curve, "compare": f_compare, "grid": f_grid, "scale": f_scale, "clusters": f_clusters,
        "formula": f_formula, "question": f_question}


def parse(line):
    kind, _, spec = line.partition("|")
    kind = kind.strip().lower()
    if kind not in DRAW:
        raise FigureError(f"unknown visual '{kind}'; use one of: {', '.join(KINDS)}")
    return kind, spec.strip()


def figure(line, ground):
    kind, spec = parse(line)
    try:
        return DRAW[kind](spec, ground)
    except (ValueError, IndexError) as error:
        raise FigureError(f"visual '{kind}': {error}") from error
