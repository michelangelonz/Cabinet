"""On-screen controls laid out like a console pad over the game."""
import math

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

import libretro as lr

END = "end"  # not a core button: leaves the game
# Positions are fractions of the screen (x from the left, y from the bottom);
# sizes are fractions of its height, so the layout holds on any phone.
STICK_AT, STICK_SIZE = (0.195, 0.50), 0.22
DPAD_AT, DPAD_SIZE = (0.295, 0.25), 0.24
FACE_AT, FACE_GAP, FACE_SIZE = (0.845, 0.48), 0.115, 0.105
# Arcade buttons 1 to 6 are A, B, X, Y, LB, RB, as on a real pad
FACE = [("A", lr.B, (0, -1), (0.50, 0.75, 0.0)), ("B", lr.A, (1, 0), (0.93, 0.31, 0.16)),
        ("X", lr.Y, (-1, 0), (0.0, 0.63, 0.92)), ("Y", lr.X, (0, 1), (1.0, 0.73, 0.0))]
SHOULDERS = [("LB", lr.L, 0.15), ("RB", lr.R, 0.875)]
BAR = [("Coin", lr.SELECT), ("Start", lr.START), ("End", END)]


def directions(dx, dy):
    """The one or two directions for an offset from a stick's centre."""
    sector = int((math.degrees(math.atan2(dy, dx)) + 22.5) % 360 // 45)
    pairs = ((lr.RIGHT, (7, 0, 1)), (lr.UP, (1, 2, 3)),
             (lr.LEFT, (3, 4, 5)), (lr.DOWN, (5, 6, 7)))
    return {ident for ident, sectors in pairs if sector in sectors}


class TouchControls(Widget):
    def __init__(self, on_change, on_end, on_stick=None, **kw):
        super().__init__(**kw)
        self.on_change, self.on_end = on_change, on_end
        self.on_stick = on_stick
        self.psp = False   # PSP: the round stick is analog, separate from the d-pad
        self.stick = (0.0, 0.0)
        self.touches = {}  # touch uid -> set of button ids
        self.knob = None   # where the thumb is on the stick
        self.labels = {}   # (text, size) -> texture; making one is slow
        self.bind(pos=self.redraw, size=self.redraw)

    def set_psp(self, psp):
        self.psp = psp
        self.redraw()

    def at(self, fx, fy):
        return self.x + fx * self.width, self.y + fy * self.height

    def buttons(self):
        """(label, id, centre x, centre y, width, height, colour)"""
        h = self.height
        white = (1, 1, 1)
        fx, fy = self.at(*FACE_AT)
        out = [(text, ident, fx + dx * FACE_GAP * h, fy + dy * FACE_GAP * h,
                FACE_SIZE * h, FACE_SIZE * h, colour) for text, ident, (dx, dy), colour in FACE]
        for text, ident, at in SHOULDERS:
            out.append((text, ident, *self.at(at, 0.735), 0.17 * h, 0.10 * h, white))
        for n, (text, ident) in enumerate(BAR):
            if self.psp and ident == lr.SELECT:
                text = "Select"
            out.append((text, ident, self.x + (0.11 + n * 0.19) * h + dp(8),
                        self.top - 0.09 * h, 0.17 * h, 0.10 * h, white))
        return out

    def sticks(self):
        """The round stick and the d-pad: (centre x, centre y, radius)."""
        h = self.height
        return [(*self.at(*STICK_AT), STICK_SIZE * h / 2), (*self.at(*DPAD_AT), DPAD_SIZE * h / 2)]

    def _hit(self, x, y, held_by):
        """held_by is the stick a thumb started on (0 or 1), else None."""
        for n, (cx, cy, radius) in enumerate(self.sticks()):
            dx, dy = x - cx, y - cy
            dist = math.hypot(dx, dy)
            # a thumb that started on a stick keeps steering outside it
            if held_by == n or (held_by is None and dist <= radius * 1.25):
                if n == 0:
                    reach = min(dist, radius * 0.6) / dist if dist else 0
                    self.knob = (cx + dx * reach, cy + dy * reach)
                    if self.psp:
                        full = radius * 0.6
                        self.stick = ((self.knob[0] - cx) / full, (cy - self.knob[1]) / full)
                        return set(), n
                return (directions(dx, dy) if dist > radius * 0.2 else set()), n
        slack = 0.012 * self.height
        return {ident for _, ident, bx, by, w, h, _c in self.buttons()
                if abs(x - bx) <= w / 2 + slack and abs(y - by) <= h / 2 + slack}, None

    def held(self):
        return set().union(*self.touches.values()) if self.touches else set()

    def _update(self):
        if self.on_stick:
            self.on_stick(self.stick)
        self.on_change(self.held() - {END})
        self.redraw()

    def on_touch_down(self, touch):
        hit, stick = self._hit(*touch.pos, None)
        if not hit and stick is None:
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
            if touch.ud["stick"] is None:
                slack = 0.012 * self.height
                hit = {ident for _, ident, bx, by, w, h, _c in self.buttons()
                       if abs(touch.x - bx) <= w / 2 + slack and abs(touch.y - by) <= h / 2 + slack}
            else:
                hit = self._hit(*touch.pos, touch.ud["stick"])[0]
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
        if touch.ud.get("stick") == 0:
            self.knob, self.stick = None, (0.0, 0.0)
        self._update()
        if ended:
            self.on_end()
        return True

    def release_all(self):
        self.touches.clear()
        self.knob, self.stick = None, (0.0, 0.0)
        self._update()

    def text(self, value, size, x, y, colour):
        if (value, size) not in self.labels:
            label = CoreLabel(text=value, font_size=size, bold=True)
            label.refresh()
            self.labels[value, size] = label.texture
        texture = self.labels[value, size]
        w, h = texture.size
        Color(*colour, 1)
        Rectangle(texture=texture, pos=(x - w / 2, y - h / 2), size=(w, h))

    def ring(self, x, y, r, colour, down):
        Color(*((colour[0], colour[1], colour[2], 0.45) if down else (0, 0, 0, 0.35)))
        Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
        Color(*colour, 0.95)
        Line(circle=(x, y, r), width=dp(1.4))

    def dpad(self, cx, cy, r, held):
        t = r * 0.3  # half the width of an arm
        outline = [-t, r, t, r, t, t, r, t, r, -t, t, -t, t, -r, -t, -r, -t, -t,
                   -r, -t, -r, t, -t, t]
        Color(0, 0, 0, 0.35)
        Rectangle(pos=(cx - t, cy - r), size=(2 * t, 2 * r))
        Rectangle(pos=(cx - r, cy - t), size=(r - t, 2 * t))
        Rectangle(pos=(cx + t, cy - t), size=(r - t, 2 * t))
        Color(1, 1, 1, 0.45)
        for ident, x, y, w, h in ((lr.UP, -t, t, 2 * t, r - t), (lr.DOWN, -t, -r, 2 * t, r - t),
                                  (lr.LEFT, -r, -t, r - t, 2 * t), (lr.RIGHT, t, -t, r - t, 2 * t)):
            if ident in held:
                Rectangle(pos=(cx + x, cy + y), size=(w, h))
        Color(1, 1, 1, 0.95)
        Line(points=[v + (cx if i % 2 == 0 else cy) for i, v in enumerate(outline)],
             close=True, width=dp(1.4))

    def redraw(self, *_):
        held = self.held()
        self.canvas.clear()
        white = (1, 1, 1)
        height = self.height
        with self.canvas:
            (sx, sy, sr), (dx, dy, dr) = self.sticks()
            self.ring(sx, sy, sr, white, False)
            if self.knob:
                Color(1, 1, 1, 0.45)
                k = sr * 0.5
                Ellipse(pos=(self.knob[0] - k, self.knob[1] - k), size=(2 * k, 2 * k))
            self.dpad(dx, dy, dr, held)
            # the bar behind Coin, Start and End
            Color(0, 0, 0, 0.45)
            RoundedRectangle(pos=(self.x + dp(8), self.top - 0.16 * height),
                             size=(0.60 * height, 0.14 * height), radius=[dp(10)])
            for text, ident, bx, by, w, h, colour in self.buttons():
                down = ident in held
                if w == h:
                    self.ring(bx, by, w / 2, colour, down)
                else:
                    Color(*((1, 1, 1, 0.45) if down else (0, 0, 0, 0.35)))
                    box = (bx - w / 2, by - h / 2, w, h)
                    RoundedRectangle(pos=box[:2], size=box[2:], radius=[h * 0.4])
                    Color(1, 1, 1, 0.95)
                    Line(rounded_rectangle=(*box, h * 0.4), width=dp(1.4))
                self.text(text, h * 0.5, bx, by, colour)
