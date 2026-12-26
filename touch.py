"""On-screen controls laid out like a console pad over the game."""
import math

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

import libretro as lr

END = "end"  # not a core button: leaves the game
STICK_AT, STICK_SIZE = (120, 116), 146  # dp from the bottom left
FACE_AT, FACE_GAP, FACE_SIZE = (116, 116), 58, 62  # dp from the bottom right
# Arcade buttons 1 to 6 are A, B, X, Y, LB, RB, as on a real pad
FACE = [("A", lr.B, (0, -1), (0.45, 0.85, 0.35)), ("B", lr.A, (1, 0), (0.95, 0.35, 0.35)),
        ("X", lr.Y, (-1, 0), (0.35, 0.65, 1.0)), ("Y", lr.X, (0, 1), (1.0, 0.82, 0.25))]


class TouchControls(Widget):
    def __init__(self, on_change, on_end, **kw):
        super().__init__(**kw)
        self.on_change, self.on_end = on_change, on_end
        self.touches = {}  # touch uid -> set of button ids
        self.knob = None   # where the thumb is on the stick
        self.bind(pos=self.redraw, size=self.redraw)

    def scale(self):
        return min(1.0, self.height / dp(340), self.width / dp(640))

    def buttons(self):
        """(label, id, centre x, centre y, width, height, colour)"""
        s = dp(1) * self.scale()
        white = (1, 1, 1)
        fx, fy = self.right - FACE_AT[0] * s, self.y + FACE_AT[1] * s
        out = [(text, ident, fx + dx * FACE_GAP * s, fy + dy * FACE_GAP * s,
                FACE_SIZE * s, FACE_SIZE * s, colour) for text, ident, (dx, dy), colour in FACE]
        out.append(("LB", lr.L, self.x + 76 * s, self.top - 40 * s, 92 * s, 44 * s, white))
        out.append(("RB", lr.R, self.right - 76 * s, self.top - 40 * s, 92 * s, 44 * s, white))
        for n, (text, ident) in enumerate((("Coin", lr.SELECT), ("Start", lr.START), ("End", END))):
            out.append((text, ident, self.center_x + (n - 1) * 84 * s,
                        self.top - 30 * s, 72 * s, 36 * s, white))
        return out

    def stick(self):
        s = dp(1) * self.scale()
        return self.x + STICK_AT[0] * s, self.y + STICK_AT[1] * s, STICK_SIZE * s / 2

    def _hit(self, x, y, sticky):
        cx, cy, radius = self.stick()
        dx, dy = x - cx, y - cy
        dist = math.hypot(dx, dy)
        # a thumb that started on the stick keeps steering outside it
        if sticky or dist <= radius * 1.3:
            out = set()
            reach = min(dist, radius * 0.6) / dist if dist else 0
            self.knob = (cx + dx * reach, cy + dy * reach)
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
        slack = dp(5)
        return {ident for _, ident, bx, by, w, h, _c in self.buttons()
                if abs(x - bx) <= w / 2 + slack and abs(y - by) <= h / 2 + slack}, False

    def held(self):
        return set().union(*self.touches.values()) if self.touches else set()

    def _update(self):
        self.on_change(self.held() - {END})
        self.redraw()

    def on_touch_down(self, touch):
        hit, stick = self._hit(*touch.pos, sticky=False)
        if not hit and not stick:
            self.opacity = 1  # tap the picture to bring hidden controls back
            return False
        self.opacity = 1
        touch.grab(self)
        touch.ud["stick"] = stick
        self.touches[touch.uid] = hit
        self._update()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        if touch.uid in self.touches:
            hit = self._hit(*touch.pos, sticky=touch.ud["stick"])[0]
            if END in self.touches[touch.uid]:
                hit &= {END}  # sliding off End cancels it
            else:
                hit -= {END}  # and sliding onto it does nothing
            self.touches[touch.uid] = hit
            self._update()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        ended = END in self.touches.pop(touch.uid, set())
        if touch.ud.get("stick"):
            self.knob = None
        self._update()
        if ended:
            self.on_end()
        return True

    def release_all(self):
        self.touches.clear()
        self.knob = None
        self._update()

    def text(self, value, size, x, y, colour):
        label = CoreLabel(text=value, font_size=size, bold=True)
        label.refresh()
        w, h = label.texture.size
        Color(*colour, 0.95)
        Rectangle(texture=label.texture, pos=(x - w / 2, y - h / 2), size=(w, h))

    def redraw(self, *_):
        held = self.held()
        self.canvas.clear()
        with self.canvas:
            cx, cy, r = self.stick()
            Color(0, 0, 0, 0.28)
            Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
            Color(1, 1, 1, 0.45)
            Line(circle=(cx, cy, r), width=dp(1.2))
            kx, ky = self.knob or (cx, cy)
            k = r * 0.48
            Color(1, 1, 1, 0.55 if self.knob else 0.35)
            Ellipse(pos=(kx - k, ky - k), size=(2 * k, 2 * k))
            for text, ident, bx, by, w, h, colour in self.buttons():
                down = ident in held
                Color(*((1, 1, 1, 0.4) if down else (0, 0, 0, 0.28)))
                if w == h:
                    Ellipse(pos=(bx - w / 2, by - h / 2), size=(w, h))
                    Color(1, 1, 1, 0.45)
                    Line(circle=(bx, by, w / 2), width=dp(1.2))
                else:
                    box = (bx - w / 2, by - h / 2, w, h)
                    RoundedRectangle(pos=box[:2], size=box[2:], radius=[h / 2])
                    Color(1, 1, 1, 0.45)
                    Line(rounded_rectangle=(*box, h / 2), width=dp(1.2))
                self.text(text, h * (0.42 if w == h else 0.4), bx, by, colour)
