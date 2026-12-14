"""Build the 1920x360 RPEG Blinky marquee from the original app's logo and icon.
usage: make_marquee.py <project folder> <icon png> <out png>"""
import sys, os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1, 1))
project, icon_path, out = sys.argv[1:4]
logo = pygame.image.load(project + "/analysis/decomp/RPEGBlinky_Palette_Editor.exe/RpegElectronics.png").convert_alpha()
icon = pygame.image.load(icon_path).convert_alpha()
W, H = 1920, 360

# The lettering half of the logo: RPEG and the plate under it, without the gadgets on top.
TOP, BOTTOM = 350, 814
low = logo.subsurface((0, TOP, logo.get_width(), BOTTOM - TOP)).copy()
# Wipe ELECTRONICS off the plate: the only white/grey pixels in the picture are its letters.
for y in range(678 - TOP, 768 - TOP):
    start = 224
    for x in range(140, 250):                 # the plate's own magenta edge on this row
        r, g, b, a = low.get_at((x, y))
        if a and r > 170 and r - g > 90 and b > 140:
            start = x + 4
    low.fill((0, 0, 0, 255), (start, y, 1640 - start, 1))
# Feet of the gadgets that stood on the lettering: grey or dark bits in the top rows.
for y in range(0, 30):
    for x in range(low.get_width()):
        r, g, b, a = low.get_at((x, y))
        if a and (max(r, g, b) - min(r, g, b) < 110 or y < 12):
            low.set_at((x, y), (0, 0, 0, 0))

# BLINKY in the plate, white, slanted like the original lettering.
font = pygame.font.SysFont("arialblack", 150)
letters = [font.render(c, True, (255, 255, 255)) for c in "BLINKY"]
gap = 62
tw = sum(l.get_width() for l in letters) + gap * (len(letters) - 1)
th = max(l.get_height() for l in letters)
flat = pygame.Surface((tw, th), pygame.SRCALPHA)
x = 0
for l in letters:
    flat.blit(l, (x, 0)); x += l.get_width() + gap
box = flat.get_bounding_rect()
flat = flat.subsurface(box).copy()
flat = pygame.transform.smoothscale(flat, (1150, 78))
lean = 0.32
word = pygame.Surface((flat.get_width() + int(flat.get_height() * lean) + 2, flat.get_height()), pygame.SRCALPHA)
for y in range(flat.get_height()):
    word.blit(flat, (int((flat.get_height() - y) * lean), 0), (0, y, flat.get_width(), 1), special_flags=0) if False else \
        word.blit(flat.subsurface((0, y, flat.get_width(), 1)), (int((flat.get_height() - y) * lean), y))
plate_cx, plate_cy = 930, 722 - TOP
low.blit(word, (plate_cx - word.get_width() // 2, plate_cy - word.get_height() // 2))

canvas = pygame.Surface((W, H))
canvas.fill((0, 0, 0))
# A quiet synthwave floor so the black is not empty: magenta grid lines fading up from the bottom.
horizon = 205
for i in range(1, 9):
    y = horizon + int((H - horizon) * (i / 8.0) ** 1.8)
    pygame.draw.line(canvas, (120, 0, 135), (0, y), (W, y), 2)
for i in range(-14, 15):
    pygame.draw.line(canvas, (120, 0, 135), (W // 2 + i * 60, horizon), (W // 2 + i * 260, H), 2)
shade = pygame.Surface((W, H), pygame.SRCALPHA)
for y in range(horizon, H):
    shade.fill((0, 0, 0, int(200 * (1 - (y - horizon) / float(H - horizon)))), (0, y, W, 1))
canvas.blit(shade, (0, 0))

lh = 336
lw = int(low.get_width() * lh / float(low.get_height()))
low = pygame.transform.smoothscale(low, (lw, lh))
canvas.blit(low, ((W - lw) // 2, (H - lh) // 2))

# The original app's icon, either side.
size = 280
cab = pygame.transform.smoothscale(icon, (size, size))
side = ((W - lw) // 2 - size) // 2
canvas.blit(cab, (max(8, side), (H - size) // 2))
canvas.blit(cab, (W - size - max(8, side), (H - size) // 2))
pygame.image.save(canvas, out)
print(out, canvas.get_size(), "logo", lw, lh)
