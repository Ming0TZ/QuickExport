"""Draw the command icons in res/icons the way Cinema 4D draws its own icons.

Grey (RGB 179,179,179) on a transparent 64x64 square, shown by Cinema 4D at 32x32. The format buttons are letters
like Cinema 4D's FBX and OBJ export icons; the project button is a folder outline with an arrow, the panel command
(快速导出, the only entry in the Extensions menu) a tray with an arrow going up like Cinema 4D's Export icon, and the
settings button a gear outline, all with 4 px lines like Cinema 4D's own outline icons. The 快速导出 panel itself
draws its buttons and needs no icons. Needs Pillow and the Roboto Condensed variable font (Google Fonts, SIL Open
Font License), which matches the letters of Cinema 4D's own icons best; only the drawn PNGs ship with the plugin, not
the font.

    python QuickExport\\tools\\make_icons.py "path\\to\\RobotoCondensed[wght].ttf"

To add a format later, add its letters to LABELS.
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

LABELS = {"fbx": "FBX", "obj": "OBJ", "stl": "STL", "c4d": "C4D"}
INK = (179, 179, 179)
SIZE = 64
# Measured against Cinema 4D's FBX, OBJ and ABC icons: weight 450, 33.5 px, squeezed to 90% width.
WEIGHT, FONT_PX, WIDTH_SCALE = 450, 33.5, 0.90
LINE = 4
SUPERSAMPLE = 8
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res", "icons")


def _icon(alpha_big):
    icon = Image.new("RGBA", (SIZE, SIZE), INK + (0,))
    icon.putalpha(alpha_big.resize((SIZE, SIZE), Image.BOX))
    return icon


def draw_label(font_path, text):
    """The letters centred like Cinema 4D's: the band from cap height to baseline sits in the middle."""
    s = SUPERSAMPLE
    font = ImageFont.truetype(font_path, round(FONT_PX * s))
    font.set_variation_by_axes([WEIGHT])
    work = 4 * SIZE * s
    left_x, baseline = SIZE * s, 3 * SIZE * s
    layer = Image.new("L", (work, work), 0)
    ImageDraw.Draw(layer).text((left_x, baseline), text, font=font, fill=255, anchor="ls")
    cap_height = -font.getbbox("H", anchor="ls")[1]
    layer = layer.resize((round(work * WIDTH_SCALE), work), Image.LANCZOS)
    ink_left, _, ink_right, _ = layer.getbbox()
    canvas = Image.new("L", (SIZE * s, SIZE * s), 0)
    canvas.paste(layer, (round(SIZE * s / 2 - (ink_left + ink_right) / 2),
                         round(SIZE * s / 2 + cap_height / 2 - baseline)))
    return _icon(canvas)


def draw_gear(teeth=8, outer=24.5, root=19.0, top_half=8.0, base_half=12.5, hole=7.5):
    """A gear outline with a ring in the middle; radii in pixels of the 64x64 icon, tooth widths in degrees."""
    s = SUPERSAMPLE
    canvas = Image.new("L", (SIZE * s, SIZE * s), 0)
    draw = ImageDraw.Draw(canvas)

    def at(radius, degrees):
        a = math.radians(degrees)
        return (s * (SIZE / 2 + radius * math.cos(a)), s * (SIZE / 2 + radius * math.sin(a)))

    step = 360.0 / teeth
    points = []
    for k in range(teeth):
        a = k * step - 90
        points += [at(root, a - base_half), at(outer, a - top_half), at(outer, a + top_half), at(root, a + base_half)]
        points += [at(root, a + base_half + (step - 2 * base_half) * t / 4) for t in (1, 2, 3)]
    draw.line(points + points[:2], fill=255, width=LINE * s, joint="curve")
    c = SIZE / 2
    draw.ellipse((s * (c - hole), s * (c - hole), s * (c + hole), s * (c + hole)), outline=255, width=LINE * s)
    return _icon(canvas)


def draw_project():
    """A folder outline with an arrow going in: the scene saved into a folder together with its textures."""
    s = SUPERSAMPLE
    canvas = Image.new("L", (SIZE * s, SIZE * s), 0)
    draw = ImageDraw.Draw(canvas)

    def at(x, y):
        return (round(x * s), round(y * s))

    draw.rounded_rectangle(at(8, 18) + at(56, 52), radius=3 * s, outline=255, width=LINE * s)
    draw.polygon([at(8, 15), at(10, 13), at(22, 13), at(27, 18), at(27, 20), at(8, 20)], fill=255)
    draw.line(at(32, 26) + at(32, 43), fill=255, width=LINE * s)
    draw.line([at(24.5, 36), at(32, 43.5), at(39.5, 36)], fill=255, width=LINE * s, joint="curve")
    return _icon(canvas)


def draw_panel():
    """A tray with an arrow going up out of it, the sign Cinema 4D's Export icon uses too."""
    s = SUPERSAMPLE
    canvas = Image.new("L", (SIZE * s, SIZE * s), 0)
    draw = ImageDraw.Draw(canvas)

    def at(x, y):
        return (round(x * s), round(y * s))

    draw.line([at(12, 36), at(12, 52), at(52, 52), at(52, 36)], fill=255, width=LINE * s, joint="curve")
    draw.line(at(32, 12) + at(32, 42), fill=255, width=LINE * s)
    draw.line([at(21, 23), at(32, 12), at(43, 23)], fill=255, width=LINE * s, joint="curve")
    return _icon(canvas)


def main(font_path):
    os.makedirs(OUT_DIR, exist_ok=True)
    icons = {name: draw_label(font_path, text) for name, text in LABELS.items()}
    icons["project"] = draw_project()
    icons["panel"] = draw_panel()
    icons["settings"] = draw_gear()
    for name, icon in icons.items():
        path = os.path.join(OUT_DIR, name + ".png")
        icon.save(path)
        print("wrote", path)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
