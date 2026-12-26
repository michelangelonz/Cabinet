"""On-screen controls: multitouch, slide between buttons, 8-way stick."""
import math

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

import libretro as lr

# label, button id, position as a fraction of the screen, size in dp
BUTTONS = [
    ("1", lr.B, (0.82, 0.18), 72), ("2", lr.A, (0.92, 0.26), 72),
    ("3", lr.Y, (0.78, 0.36), 72), ("4", lr.X, (0.89, 0.46), 72),
    ("5", lr.L, (0.74, 0.54), 60), ("6", lr.R, (0.85, 0.64), 60),
    ("COIN", lr.SELECT, (0.07, 0.90), 56), ("1P START", lr.START, (0.92, 0.88), 84),
]
STICK_POS, STICK_SIZE = (0.15, 0.30), 170


class TouchControls(Widget):
    def __init__(self, on_change, **kw):
        super().__init__(**kw)
        self.on_change = on_change
        self.touches = {}  # touch uid -> set of button ids
        self.bind(pos=self.redraw, size=self.redraw)

    def _centre(self, frac):
        return self.x + self.width * frac[0], self.y + self.height * frac[1]

    def _hit(self, x, y, sticky):
        cx, cy = self._centre(STICK_POS)
        dx, dy = x - cx, y - cy
        dist = math.hypot(dx, dy)
        radius = dp(STICK_SIZE) / 2
        # a thumb that started on the stick keeps steering outside it
        if sticky or dist <= radius * 1.25:
            out = set()
            if dist > radius * 0.2:
                sector = int((math.degrees(math.atan2(dy, dx)) + 22.5) % 360 // 45)
                if sector in (7, 0, 1):
                    out.add(lr.RIGHT)
                if sector in (1, 2, 3):
                    out.add(lr.UP)
                if sector in (3, 4, 5):
                    out.add(lr.LEFT)
                if sector in (5, 6, 7):
                    out.add(lr.DOWN)
            return out, True
        out = set()
        for _, ident, frac, size in BUTTONS:
            bx, by = self._centre(frac)
            if math.hypot(x - bx, y - by) <= dp(size) * 0.6:
                out.add(ident)
        return out, False

    def _update(self):
        held = set().union(*self.touches.values()) if self.touches else set()
        self.on_change(held)
        self.redraw()

    def on_touch_down(self, touch):
        hit, stick = self._hit(*touch.pos, sticky=False)
        if not hit and not stick:
            return False
        touch.grab(self)
        touch.ud["stick"] = stick
        self.touches[touch.uid] = hit
        self._update()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        self.touches[touch.uid] = self._hit(*touch.pos, sticky=touch.ud["stick"])[0]
        self._update()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        self.touches.pop(touch.uid, None)
        self._update()
        return True

    def release_all(self):
        self.touches.clear()
        self._update()

    def redraw(self, *_):
        held = set().union(*self.touches.values()) if self.touches else set()
        self.canvas.clear()
        with self.canvas:
            cx, cy = self._centre(STICK_POS)
            d = dp(STICK_SIZE)
            Color(1, 1, 1, 0.14)
            Ellipse(pos=(cx - d / 2, cy - d / 2), size=(d, d))
            kx = (lr.RIGHT in held) - (lr.LEFT in held)
            ky = (lr.UP in held) - (lr.DOWN in held)
            k = d * 0.42
            Color(1, 1, 1, 0.45)
            Ellipse(pos=(cx + kx * d * 0.25 - k / 2, cy + ky * d * 0.25 - k / 2), size=(k, k))
            for text, ident, frac, size in BUTTONS:
                bx, by = self._centre(frac)
                s = dp(size)
                Color(1, 0.3, 0.3, 0.75 if ident in held else 0.3)
                Ellipse(pos=(bx - s / 2, by - s / 2), size=(s, s))
                label = CoreLabel(text=text, font_size=dp(16), bold=True)
                label.refresh()
                tw, th = label.texture.size
                Color(1, 1, 1, 0.9)
                Rectangle(texture=label.texture, pos=(bx - tw / 2, by - th / 2), size=(tw, th))
