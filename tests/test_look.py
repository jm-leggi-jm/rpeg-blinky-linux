import unittest

from rpegblinky import look, screen


def x(player, part):
    return look.layout(player)[0][part][0]


class StartAndCoin(unittest.TestCase):
    """Where Start and Coin (Select) sit, as the owner checked on the cabinet."""

    def test_player_1_has_start_outside_and_coin_inside(self):
        # The owner's check, with the light plugs crossed: the board's coin light was the left
        # one, under the Start button. The plugs were put right on 2026-12-13, so Start is left.
        self.assertLess(x(1, "START"), x(1, "COIN"))

    def test_player_2_has_start_outside_and_coin_inside(self):
        self.assertGreater(x(2, "START"), x(2, "COIN"))    # player 2 is on the right

    def test_the_cursor_moves_left_to_right_across_them(self):
        controls = [{"name": "P%d_%s" % (p, c)} for p in (1, 2) for c in ("START", "COIN")]
        for p in (1, 2):
            order = [c["name"].split("_")[1] for c in screen._panel_order(p, controls[2 * (p - 1):2 * p])]
            self.assertEqual(order, sorted(order, key=lambda part: x(p, part)), p)


try:
    import pygame
except ImportError:                                        # the cabinet has it; some desks do not
    pygame = None


@unittest.skipIf(pygame is None, "needs Pygame")
class GlowStaysInside(unittest.TestCase):
    """The glow must fade out before the edge of the drawing, or it shows as a cut-off band."""

    def test_a_fully_lit_panel_leaves_its_borders_dark(self):
        names = ["P%d_%s" % (p, part) for p in (1, 2) for part in look.layout(p)[0]]
        surface = pygame.Surface((936, 370))
        look.Panel(pygame).draw(surface, (0, 0, 936, 370), {n: "#FFFFFF" for n in names})
        w, h = surface.get_size()
        border = [(x, y) for x in (0, w - 1) for y in range(h)] + [(x, y) for y in (0, h - 1) for x in range(w)]
        self.assertEqual({tuple(surface.get_at(q))[:3] for q in border}, {look.NIGHT})

    def test_the_glow_sits_on_its_light_not_beside_it(self):
        image, glow = pygame.Surface((320, 160)), pygame.Surface((320, 160))
        pygame.draw.circle(glow, (200, 200, 200), (160, 80), 6)
        look.Panel(pygame)._bloom(image, glow)
        total = sx = sy = 0
        for x in range(320):
            for y in range(160):
                v = image.get_at((x, y))[0]
                total, sx, sy = total + v, sx + v * x, sy + v * y
        self.assertAlmostEqual(sx / total, 160, delta=0.75)
        self.assertAlmostEqual(sy / total, 80, delta=0.75)

    def test_the_panel_outline_glows_below_the_sun_as_well_as_above(self):
        names = ["P%d_%s" % (p, part) for p in (1, 2) for part in look.layout(p)[0]]
        surface = pygame.Surface((1872, 560))
        look.Panel(pygame).draw(surface, (0, 0, 1872, 560), {n: "#00FFFF" for n in names})
        for y in (int(560 * 0.3), int(560 * 0.8)):
            edge = next(x for x in range(1872) if surface.get_at((x, y))[1] > 100)
            self.assertGreater(surface.get_at((edge - 4, y))[1], look.NIGHT[1] + 4, y)


if __name__ == "__main__":
    unittest.main()
