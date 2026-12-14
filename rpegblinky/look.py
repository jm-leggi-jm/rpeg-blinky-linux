"""The CastleCade etched-acrylic look (mockup C), drawn with plain Pygame.

The panel is drawn the way the real one looks at night: clear acrylic over black paint, its
etched grid, mountains and pines lit by the LED buttons near them, the castle sun between the
players, and the buttons glowing their current colours. No numpy: the light on each etched line
is worked out per short segment, which is plenty at this size.
"""
import math
import random

NIGHT = (5, 3, 12)
TEXT, SOFT, DIM = (248, 242, 255), (214, 200, 240), (130, 112, 170)
CYAN = (60, 236, 255)
ACRYLIC = (10, 8, 18)
SUN_TOP, SUN_MID, SUN_LOW = (255, 236, 40), (255, 150, 60), (255, 50, 150)

# Panel geometry in inches, measured from the cabinet (centre of the panel is 0, 0; y is up).
_ACT = [(0.0, 0.0), (1.45, 0.5), (2.9, 0.0), (0.0, -1.45), (1.45, -0.95), (2.9, -1.45)]
BUTTON_R, SMALL_R = 0.55, 0.42
PANEL_W, PANEL_H = 29.0, 8.8


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def scale(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _round_poly(pts, r, steps=6):
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1, v2 = (p0[0] - p1[0], p0[1] - p1[1]), (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        d = min(r, l1 / 2.2, l2 / 2.2)
        a = (p1[0] + v1[0] / l1 * d, p1[1] + v1[1] / l1 * d)
        b = (p1[0] + v2[0] / l2 * d, p1[1] + v2[1] / l2 * d)
        for s in range(steps + 1):
            t = s / steps
            out.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * p1[0] + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * p1[1] + t * t * b[1]))
    return out


P1_BODY = _round_poly([(-13.75, 4.0), (-10.3, 4.0), (-8.55, 1.6), (-2.95, 1.6), (-1.6, -4.0),
                       (-13.75, -4.0)], 0.5)
P1_BOX = _round_poly([(-9.35, 3.9), (-3.95, 3.9), (-3.75, 2.15), (-8.15, 2.15)], 0.3)


def body(p):
    return P1_BODY if p == 1 else [(-x, y) for x, y in P1_BODY]


def plate(p):
    return P1_BOX if p == 1 else [(-x, y) for x, y in P1_BOX]


def layout(p):
    """{part: (x, y, radius)} for BUTTON1-6, START and COIN, and the stick centre, in inches."""
    if p == 1:
        stick, first, start, coin = (-11.0, -1.0), (-6.9, -0.65), (-7.0, 3.03), (-5.3, 3.03)
    else:
        stick, first, start, coin = (4.6, -1.05), (8.75, -0.7), (7.0, 3.03), (5.3, 3.03)
    parts = {"BUTTON%d" % (i + 1): (first[0] + dx, first[1] + dy, BUTTON_R) for i, (dx, dy) in enumerate(_ACT)}
    parts["START"] = start + (SMALL_R,)
    parts["COIN"] = coin + (SMALL_R,)
    return parts, stick


def _subdivide(a, b, step=0.35):
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
    return [((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n),
             (a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n)) for i in range(n)]


def _inside(poly, x, y):
    hit = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _etching(p):
    """The etched art for one player as short segments in inches, clipped to the acrylic."""
    m = 1 if p == 1 else -1                       # P2's etching mirrors P1's
    xl, xr = -13.75, -1.6
    rnd = random.Random(11)
    segs = []
    ridge, x = [], xl
    while x < xr:
        ridge.append((x, rnd.uniform(0.75, 1.35) if len(ridge) % 2 else rnd.uniform(0.35, 0.6)))
        x += rnd.uniform(0.35, 0.8)
    for a, b in zip(ridge, ridge[1:]):
        segs += _subdivide(a, b)
    for _ in range(5):                            # little pines along the horizon
        tx, hgt = rnd.uniform(xl + 0.5, xr - 0.5), rnd.uniform(0.5, 0.75)
        for k in range(3):
            w, top, bot = hgt * (0.34 - 0.08 * k), hgt * (0.55 + 0.22 * k), hgt * 0.3 * k
            tip, l, r = (tx, 0.05 + top), (tx - w, 0.05 + bot), (tx + w, 0.05 + bot)
            segs += [(tip, l), (l, r), (r, tip)]
    for y in (0.0, -1.0, -2.05, -3.3):            # the floor grid
        segs += _subdivide((xl - 0.5, y), (xr + 0.5, y))
    vpx = (xl + xr) / 2 + 0.8
    for i in range(-9, 10):
        segs += _subdivide((vpx + i * 0.9, 0.0), (vpx + i * 2.3, -4.2))
    outline = body(1)
    kept = [(a, b) for a, b in segs if _inside(outline, *a) and _inside(outline, *b)]
    return [((m * a[0], a[1]), (m * b[0], b[1])) for a, b in kept]


_ETCH = {1: _etching(1), 2: _etching(2)}
_OUTLINE = {p: [s for a, b in zip(body(p), body(p)[1:] + body(p)[:1]) for s in _subdivide(a, b, 0.5)]
            for p in (1, 2)}


def _light_at(x, y, sources, ambient=0.10, reach=2.4):
    """Colour of the acrylic at (x, y) inches, lit by the buttons around it."""
    if not sources:
        return scale((255, 255, 255), ambient)
    acc, total = [0.0, 0.0, 0.0], 0.0
    for (bx, by), col in sources:
        w = 1.0 / (1.0 + ((x - bx) ** 2 + (y - by) ** 2) / reach ** 2) ** 1.5
        total += w
        for i in range(3):
            acc[i] += w * col[i]
    level = min(1.0, ambient + 1.7 * total / len(sources) ** 0.5)
    return tuple(int(min(255, acc[i] / total * level)) for i in range(3))


class Panel:
    """Draws both players' panels into a rectangle and remembers the last drawing.

    Everything is drawn at twice the size and scaled down, which is what keeps thin lines
    and button edges smooth. Light goes on a separate layer that is blurred and added on top.
    """
    OVER = 2

    def __init__(self, pygame):
        self.pg = pygame
        import pygame.gfxdraw as gfx
        self.gfx = gfx
        self._key = self._image = None

    def draw(self, surface, rect, colors, selected=None, font=None):
        """colors: {"P1_BUTTON1": "#RRGGBB", ...}. selected: a control name to ring, or None."""
        key = (tuple(rect), tuple(sorted(colors.items())), selected)
        if key != self._key:
            self._image = self._render(rect, colors, selected, font)
            self._key = key
        surface.blit(self._image, rect[:2])

    def _render(self, rect, colors, selected, font):
        pg, gfx = self.pg, self.gfx
        w, h = int(rect[2]), int(rect[3])
        k = self.OVER
        ppi = min(w / PANEL_W, h / PANEL_H) * k
        cx, cy = w * k / 2, h * k / 2

        def pt(p):
            return (cx + p[0] * ppi, cy - p[1] * ppi)

        image = pg.Surface((w * k, h * k))
        image.fill(NIGHT)
        glow = pg.Surface((w * k, h * k))
        glow.fill((0, 0, 0))
        thin, edge = max(1, k // 2 + 1), max(2, int(ppi * 0.032))
        for p in (1, 2):
            parts, stick = layout(p)
            lit = {part: rgb(colors.get("P%d_%s" % (p, part), "#000000")) for part in parts}
            sources = [((x, y), lit[part]) for part, (x, y, r) in parts.items()
                       if part.startswith("BUTTON") and max(lit[part]) > 0]
            outline = [pt(q) for q in body(p)]
            gfx.filled_polygon(image, outline, ACRYLIC)
            for a, b in _ETCH[p]:
                col = scale(_light_at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, sources, ambient=0.2), 0.8)
                pg.draw.line(image, col, pt(a), pt(b), thin)
            for a, b in _OUTLINE[p]:
                col = _light_at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, sources, ambient=0.42)
                pg.draw.line(image, col, pt(a), pt(b), edge)
                pg.draw.line(glow, scale(col, 0.45), pt(a), pt(b), edge * 2)
            # Start/Coin plate: no etching, its outline glows with Start and Coin
            pair = [lit[n] for n in ("START", "COIN") if max(lit[n]) > 0]
            pc = tuple(sum(c[i] for c in pair) // len(pair) for i in range(3)) if pair else (38, 36, 50)
            box = [pt(q) for q in plate(p)]
            gfx.filled_polygon(image, box, ACRYLIC)
            pg.draw.lines(image, mix(pc, (255, 255, 255), 0.15) if pair else pc, True, box, edge)
            if pair:
                pg.draw.lines(glow, scale(pc, 0.45), True, box, edge * 2)
            self._stick(image, pt(stick), ppi)
            for part, (x, y, r) in parts.items():
                color = lit[part] if max(lit[part]) > 0 else None
                draw = self._eclipse if part.startswith("BUTTON") else self._dome
                draw(image, glow, pt((x, y)), r * ppi, color)
                if "P%d_%s" % (p, part) == selected:
                    self._cursor(image, glow, pt((x, y)), r * ppi)
        self._sun(image, glow, pt((0, -0.1)), int(1.55 * ppi))
        image = pg.transform.smoothscale(image, (w, h))
        self._bloom(image, pg.transform.smoothscale(glow, (w, h)))
        if font is not None:
            for p in (1, 2):
                label = font.render("PLAYER %d" % p, True, (112, 104, 140))
                x, y = (cx + (-13.15 if p == 1 else 13.15) * ppi) / k, (cy - 3.55 * ppi) / k
                image.blit(label, (x - (label.get_width() if p == 2 else 0), y))
        return image

    def _bloom(self, image, glow):
        """Adds the light layer twice: a tight halo and a wide soft one. Halving the picture
        step by step before scaling it back up is what makes the blur smooth, not blocky."""
        pg = self.pg
        size = glow.get_size()
        # Fades the light to nothing at the borders, so it never ends in a cut-off band
        small = pg.Surface((max(3, size[0] // 24), max(3, size[1] // 24)))
        small.fill((0, 0, 0))
        small.fill((255, 255, 255), (1, 1, small.get_width() - 2, small.get_height() - 2))
        fade = pg.transform.smoothscale(small, size)
        pg.draw.rect(fade, (0, 0, 0), fade.get_rect(), 2)
        # Pygame's smooth scaling drifts a little to one side each time it enlarges, so every
        # blur is done twice, once on a mirrored copy, and the two halves meet in the middle.
        for halvings, strength in ((3, 0.9), (5, 0.6)):
            for mirrored in (False, True):
                soft = pg.transform.flip(glow, True, True) if mirrored else glow
                sizes = []
                for _ in range(halvings):
                    sizes.append(soft.get_size())
                    soft = pg.transform.smoothscale(soft, (max(1, soft.get_width() // 2), max(1, soft.get_height() // 2)))
                for back in reversed(sizes):
                    soft = pg.transform.smoothscale(soft, back)
                if mirrored:
                    soft = pg.transform.flip(soft, True, True)
                soft.fill(tuple(int(255 * strength / 2) for _ in range(3)), special_flags=pg.BLEND_MULT)
                soft.blit(fade, (0, 0), special_flags=pg.BLEND_MULT)
                image.blit(soft, (0, 0), special_flags=pg.BLEND_ADD)
        assert image.get_size() == size

    def _stick(self, image, c, ppi):
        gfx = self.gfx
        x, y = int(c[0]), int(c[1])
        gfx.filled_circle(image, x, y, int(ppi * 0.66), (12, 11, 16))
        gfx.aacircle(image, x, y, int(ppi * 0.66), (40, 38, 50))
        ball = int(ppi * 0.5)
        for i in range(ball, 0, -1):                        # a black ball top with a soft shine
            t = 1 - i / ball
            gfx.filled_circle(image, x - int(ball * 0.22 * t), y - int(ball * 0.26 * t), i,
                              mix((7, 7, 9), (46, 46, 54), t ** 2.2))
        gfx.aacircle(image, x, y, ball, (30, 30, 36))

    def _eclipse(self, image, glow, c, r, color):
        """An eclipse button: a black cap in the middle, and only the ring around it lights."""
        gfx = self.gfx
        x, y, r = int(c[0]), int(c[1]), max(6, int(r))
        cap = int(r * 0.66)
        if color is None:
            low, high = (20, 19, 27), (48, 46, 60)
        else:
            white = min(color) > 200
            low, high = scale(color, 0.62), mix(color, (255, 255, 255), 0.5)
            gfx.filled_circle(glow, x, y, int(r * 1.1), scale(color, 0.34 if white else 0.6))
            gfx.filled_circle(glow, x, y, int(cap * 0.8), (0, 0, 0))
        for i in range(r, cap, -1):                         # frosted ring, brightest along its middle
            t = (i - cap) / float(r - cap)
            gfx.filled_circle(image, x, y, i, mix(low, high, math.sin(t * math.pi) ** 0.8))
        gfx.aacircle(image, x, y, r, low)
        gfx.filled_circle(image, x, y, cap, (5, 4, 9))
        gfx.aacircle(image, x, y, cap, (5, 4, 9))
        for i in range(int(cap * 0.8), 0, -2):              # a faint shine on the cap
            t = 1 - i / (cap * 0.8)
            gfx.filled_circle(image, x - int(cap * 0.16 * t), y - int(cap * 0.2 * t), i,
                              mix((5, 4, 9), (24, 23, 32), t ** 1.6))

    def _dome(self, image, glow, c, r, color):
        """Start and Coin: a frosted dome that lights all the way across."""
        gfx = self.gfx
        x, y, r = int(c[0]), int(c[1]), max(5, int(r))
        if color is None:
            low, high = (26, 25, 34), (60, 58, 74)
        else:
            white = min(color) > 200
            low, high = scale(color, 0.7), mix(color, (255, 255, 255), 0.6)
            gfx.filled_circle(glow, x, y, int(r * 1.1), scale(color, 0.3 if white else 0.55))
        for i in range(r, 0, -1):
            t = 1 - i / float(r)
            gfx.filled_circle(image, x - int(r * 0.1 * t), y - int(r * 0.12 * t), i, mix(low, high, t ** 1.3))
        gfx.aacircle(image, x, y, r, low)

    def _cursor(self, image, glow, c, r):
        x, y = int(c[0]), int(c[1])
        width = max(3, int(r * 0.09))
        self.pg.draw.circle(image, CYAN, (x, y), int(r * 1.34), width)
        self.pg.draw.circle(glow, scale(CYAN, 0.7), (x, y), int(r * 1.34), width * 2)

    def _sun(self, image, glow, c, r):
        """The castle sun between the players, as etched on the cabinet."""
        pg, gfx = self.pg, self.gfx
        cx, cy = int(c[0]), int(c[1])
        for y in range(-r, 1):
            half = int(math.sqrt(r * r - y * y))
            t = (y + r) / r
            band = int(t * 6)
            if band >= 2 and (y + r) % max(4, r // 6) < 2 + band:
                continue
            pg.draw.line(image, mix(SUN_TOP, SUN_LOW, t), (cx - half, cy + y), (cx + half, cy + y))
        gfx.filled_circle(glow, cx, cy, r + 4, scale(SUN_MID, 0.35))
        gfx.filled_circle(glow, cx, cy, max(1, r - 8), (0, 0, 0))
        pg.draw.rect(glow, (0, 0, 0), (cx - r - 6, cy, 2 * r + 12, r + 6))    # only the sun stops at its horizon
        u = r * 1.2 / 20.0

        def top(xa, xb, yy, n):
            step = (xb - xa) / (2 * n - 1)
            out = []
            for i in range(2 * n - 1):
                ty = yy if i % 2 == 0 else yy + 1.1
                out += [(xa + i * step, ty), (xa + (i + 1) * step, ty)]
            return out
        pts = [(-10, 0)] + top(-10, -5, -9, 3) + [(-5, -5.5), (-3.5, -5.5)] + top(-3.5, 3.5, -12.5, 4) + \
            [(3.5, -5.5), (5, -5.5)] + top(5, 10, -9, 3) + [(10, 0)]
        castle = [(cx + x * u, cy + y * u) for x, y in pts]
        gate = [(cx + x * u, cy + y * u) for x, y in
                [(-1.4, 0), (-1.4, -2.6), (-1.0, -3.4), (0, -3.8), (1.0, -3.4), (1.4, -2.6), (1.4, 0)]]
        gfx.filled_polygon(image, castle, (8, 4, 16))
        gfx.aapolygon(image, castle, (8, 4, 16))
        gfx.filled_polygon(image, gate, scale(SUN_LOW, 0.85))
        pg.draw.line(image, SUN_LOW, (cx - r - 10, cy), (cx + r + 10, cy), 2)
