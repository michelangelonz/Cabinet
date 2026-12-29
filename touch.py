"""On-screen controls laid out like a console pad over the game."""
import math

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

import libretro as lr

END = "end"  # not a core button: leaves the game
# Everything is measured in screen heights, the side controls in from their own
# edge and the middle ones from the centre, so the layout holds on any phone.
# (side, across, up, size): side is -1 left edge, 0 centre, 1 right edge
STICK_AT, RIGHT_STICK_AT = (-1, 0.20, 0.55, 0.245), (1, 0.305, 0.20, 0.245)
DPAD_AT = (-1, 0.30, 0.20, 0.27)
FACE_AT, FACE_GAP, FACE_SIZE = (1, 0.255, 0.55), 0.105, 0.112
# Arcade buttons 1 to 6 are A, B, X, Y, LB, RB, as on a real pad
FACE = [("A", lr.B, (0, -1), (0.45, 0.75, 0.15)), ("B", lr.A, (1, 0), (0.85, 0.25, 0.22)),
        ("X", lr.Y, (-1, 0), (0.15, 0.50, 0.90)), ("Y", lr.X, (0, 1), (0.95, 0.66, 0.05))]
START_OUT = 0.305  # Start and End sit this far either side of the middle
# label, id, side, across, up, width, height (Coin is placed by buttons)
PADS = [("LT", lr.L2, -1, 0.155, 0.935, 0.29, 0.11), ("LB", lr.L, -1, 0.155, 0.79, 0.23, 0.09),
        ("RT", lr.R2, 1, 0.155, 0.935, 0.29, 0.11), ("RB", lr.R, 1, 0.155, 0.79, 0.23, 0.09),
        ("L3", lr.L3, -1, 0.405, 0.45, 0.10, 0.10), ("R3", lr.R3, 1, 0.505, 0.10, 0.10, 0.10),
        ("Coin", lr.SELECT, 0, 0.0, 0.10, 0.12, 0.12), ("Start", lr.START, 0, -START_OUT, 0.10, 0.12, 0.12),
        ("End", END, 0, START_OUT, 0.10, 0.12, 0.12)]
LEFT_STICK, DPAD, RIGHT_STICK = range(3)
STICK_KEYS = ("lstick", "dpad", "rstick")
# the player's own layout is kept separately for each engine
LAYOUT_KEYS = {False: "cabinet_layout_mame", True: "cabinet_layout_psp"}
SIZES = (0.6, 1.8)  # smallest and largest a control can be made


def key_of(ident):
    return "end" if ident == END else f"b{ident}"


def directions(dx, dy):
    """The one or two directions for an offset from a stick's centre."""
    sector = int((math.degrees(math.atan2(dy, dx)) + 22.5) % 360 // 45)
    pairs = ((lr.RIGHT, (7, 0, 1)), (lr.UP, (1, 2, 3)),
             (lr.LEFT, (3, 4, 5)), (lr.DOWN, (5, 6, 7)))
    return {ident for ident, sectors in pairs if sector in sectors}


class TouchControls(Widget):
    def __init__(self, on_change, on_end, on_stick=None, on_right=None, **kw):
        super().__init__(**kw)
        self.on_change, self.on_end = on_change, on_end
        self.on_stick, self.on_right = on_stick, on_right
        self.psp = False   # PSP: the left stick is analog, separate from the d-pad
        self.stick = self.nub = (0.0, 0.0)
        self.touches = {}  # touch uid -> set of button ids
        self.knobs = {}    # stick number -> where the thumb is on it
        self.labels = {}   # (text, size) -> texture; making one is slow
        self.items = {}    # control key -> {"dx", "dy", "size", "hide"}
        self.alpha = 1.0   # how solid the controls are
        self.bind(pos=self.redraw, size=self.redraw)

    def set_psp(self, psp):
        self.psp = psp
        self.redraw()

    def set_layout(self, layout):
        """A saved layout: moves are in screen heights, so they suit any phone."""
        self.items = {k: dict(v) for k, v in layout.get("items", {}).items()}
        self.alpha = self.opacity = layout.get("opacity", 1.0)
        self.redraw()

    def layout(self):
        return {"opacity": self.alpha, "items": self.items}

    def hidden(self, key):
        return key != "end" and self.items.get(key, {}).get("hide", False)

    def placed(self, key, x, y):
        """Where the player put this control, kept on screen, and its scale."""
        item = self.items.get(key, {})
        x += item.get("dx", 0) * self.height
        y += item.get("dy", 0) * self.height
        return (min(max(x, self.x), self.right), min(max(y, self.y), self.top),
                item.get("size", 1.0))

    def at(self, side, across, up):
        across *= self.height
        x = {-1: self.x + across, 0: self.center_x + across, 1: self.right - across}[side]
        return x, self.y + up * self.height

    def buttons(self):
        """(label, id, centre x, centre y, width, height, colour)"""
        h = self.height
        fx, fy = self.at(*FACE_AT)
        out = [(text, ident, fx + dx * FACE_GAP * h, fy + dy * FACE_GAP * h,
                FACE_SIZE * h, FACE_SIZE * h, colour) for text, ident, (dx, dy), colour in FACE]
        for text, ident, side, across, up, w, tall in PADS:
            if self.psp and ident == lr.SELECT:
                text = "Select"
            x, y = self.at(side, across, up)
            if ident == lr.SELECT:  # halfway from the d-pad to Start
                dx, _ = self.at(*DPAD_AT[:3])
                radius = DPAD_AT[3] * h / 2
                sx = max(self.x + 0.65 * h, self.center_x - START_OUT * h)
                x = (dx + radius + sx - w * h / 2) / 2
            elif side == 0:  # on a squarer screen, stop short of the d-pad and R3
                x = max(self.x + 0.65 * h, x) if across < 0 else min(self.right - 0.635 * h, x)
            out.append((text, ident, x, y, w * h, tall * h, (1, 1, 1)))
        moved = []
        for text, ident, x, y, w, tall, colour in out:
            x, y, scale = self.placed(key_of(ident), x, y)
            moved.append((text, ident, x, y, w * scale, tall * scale, colour))
        return moved

    def sticks(self):
        """Left stick, d-pad, right stick: (centre x, centre y, radius)."""
        out = []
        for key, where in zip(STICK_KEYS, (STICK_AT, DPAD_AT, RIGHT_STICK_AT)):
            x, y, scale = self.placed(key, *self.at(*where[:3]))
            out.append((x, y, where[3] * self.height / 2 * scale))
        return out

    def _under(self, x, y):
        slack = 0.012 * self.height
        return {ident for _, ident, bx, by, w, h, _c in self.buttons()
                if abs(x - bx) <= w / 2 + slack and abs(y - by) <= h / 2 + slack
                and not self.hidden(key_of(ident))}

    def _hit(self, x, y, held_by):
        """held_by is the stick a thumb started on, else None."""
        for n, (cx, cy, radius) in enumerate(self.sticks()):
            if self.hidden(STICK_KEYS[n]):
                continue
            dx, dy = x - cx, y - cy
            dist = math.hypot(dx, dy)
            # a thumb that started on a stick keeps steering outside it
            if held_by == n or (held_by is None and dist <= radius * 1.2):
                if n != DPAD:
                    full = radius * 0.6
                    reach = min(dist, full) / dist if dist else 0
                    knob = self.knobs[n] = (cx + dx * reach, cy + dy * reach)
                    push = ((knob[0] - cx) / full, (cy - knob[1]) / full)
                    if n == RIGHT_STICK:
                        self.nub = push
                        return set(), n
                    if self.psp:
                        self.stick = push
                        return set(), n
                return (directions(dx, dy) if dist > radius * 0.2 else set()), n
        return self._under(x, y), None

    def held(self):
        return set().union(*self.touches.values()) if self.touches else set()

    def _update(self):
        if self.on_stick:
            self.on_stick(self.stick)
        if self.on_right:
            self.on_right(self.nub)
        self.on_change(self.held() - {END})
        self.redraw()

    def on_touch_down(self, touch):
        hit, stick = self._hit(*touch.pos, None)
        if not hit and stick is None:
            self.opacity = self.alpha  # tap the picture to bring hidden controls back
            return False
        self.opacity = self.alpha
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
                hit = self._under(*touch.pos)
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
        self.knobs.pop(touch.ud.get("stick"), None)
        if touch.ud.get("stick") == LEFT_STICK:
            self.stick = (0.0, 0.0)
        elif touch.ud.get("stick") == RIGHT_STICK:
            self.nub = (0.0, 0.0)
        self._update()
        if ended:
            self.on_end()
        return True

    def release_all(self):
        self.touches.clear()
        self.knobs.clear()
        self.stick = self.nub = (0.0, 0.0)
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
        grey = (0.75, 0.75, 0.75)
        with self.canvas:
            sticks = self.sticks()
            for n in (LEFT_STICK, RIGHT_STICK):
                if self.hidden(STICK_KEYS[n]):
                    continue
                x, y, r = sticks[n]
                self.ring(x, y, r, grey, False)
                k = r * 0.58
                kx, ky = self.knobs.get(n, (x, y))
                Color(1, 1, 1, 0.28)
                Ellipse(pos=(kx - k, ky - k), size=(2 * k, 2 * k))
                Color(*grey, 0.9)
                Line(circle=(kx, ky, k), width=dp(1.2))
            if not self.hidden("dpad"):
                x, y, r = sticks[DPAD]
                self.ring(x, y, r, grey, False)
                self.dpad(x, y, r * 0.9, held)
            for text, ident, bx, by, w, h, colour in self.buttons():
                if self.hidden(key_of(ident)):
                    continue
                down = ident in held
                if w != h:
                    box = (bx - w / 2, by - h / 2, w, h)
                    Color(*((1, 1, 1, 0.45) if down else (0, 0, 0, 0.35)))
                    RoundedRectangle(pos=box[:2], size=box[2:], radius=[h * 0.25])
                    Color(*grey, 0.9)
                    Line(rounded_rectangle=(*box, h * 0.25), width=dp(1.2))
                    self.text(text, h * 0.45, bx, by, grey)
                elif colour == (1, 1, 1):
                    self.ring(bx, by, w / 2, grey, down)
                    self.text(text, h * 0.3, bx, by, colour)
                else:  # the four coloured face buttons
                    Color(*colour, 0.95 if down else 0.55)
                    Ellipse(pos=(bx - w / 2, by - h / 2), size=(w, h))
                    Color(*grey, 0.9)
                    Line(circle=(bx, by, w / 2), width=dp(1.2))
                    self.text(text, h * 0.55, bx, by, (1, 1, 1))
