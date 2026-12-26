"""Draws the app icon (a tube TV). Needs Pillow."""
from PIL import Image, ImageDraw

img = Image.new("RGBA", (2048, 2048), (0, 0, 0, 0))
d = ImageDraw.Draw(img)


def box(xy, r, fill):
    d.rounded_rectangle([v * 4 for v in xy], r * 4, fill)


def dot(x, y, r, fill):
    d.ellipse([(x - r) * 4, (y - r) * 4, (x + r) * 4, (y + r) * 4], fill)


box((0, 0, 512, 512), 110, "#2a1b4a")
d.line([(170 * 4, 40 * 4), (250 * 4, 125 * 4), (350 * 4, 30 * 4)], "#cfc8dd", 40, "curve")
dot(170, 40, 12, "#ff5a5f")
dot(350, 30, 12, "#ff5a5f")
box((130, 420, 165, 462), 8, "#5b3a22")
box((347, 420, 382, 462), 8, "#5b3a22")
box((48, 112, 464, 432), 46, "#c4683a")
box((74, 138, 368, 406), 66, "#3a2a24")
box((90, 154, 352, 390), 56, "#123b3a")
# a little invader on the glass
for row, bits in enumerate(("00100000100", "00010001000", "00111111100", "01101110110",
                            "11111111111", "10111111101", "10100000101", "00011011000")):
    for col, on in enumerate(bits):
        if on == "1":
            x, y = 133 + col * 16, 208 + row * 16
            box((x, y, x + 16, y + 16), 0, "#6dffb0")
dot(416, 205, 26, "#f3e3c3")
dot(416, 278, 26, "#f3e3c3")
for y in (340, 360, 380):
    box((390, y, 442, y + 8), 4, "#3a2a24")

small = img.resize((512, 512), Image.LANCZOS)
small.save("icon.png")
small.save("icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
