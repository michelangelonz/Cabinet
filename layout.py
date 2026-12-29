"""The on-screen controls editor: drag, resize, hide, fade and remap."""
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

import libretro
import remap
import theme
import touch as pads

STEP = 0.05  # grid spacing, in screen heights
PAPER, INK, BLUE = (236, 234, 240), (32, 32, 38), (38, 104, 214)
PALE, FAINT = (210, 224, 248), (150, 150, 160)


def snapped(widget, x, y):
    """The nearest grid crossing; the grid is centred so both sides match."""
    step = STEP * widget.height
    return (widget.center_x + round((x - widget.center_x) / step) * step,
            widget.y + round((y - widget.y) / step) * step)


class Grid(Widget):
    """The backdrop, with or without grid lines."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.lines = True
        self.bind(pos=self.redraw, size=self.redraw)

    def redraw(self, *_):
        self.canvas.clear()
        step = STEP * self.height
        with self.canvas:
            Color(*theme.rgba(theme.BACKGROUND))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[0])
            if not self.lines or step < 2:
                return
            Color(1, 1, 1, 0.08)
            x = self.center_x % step
            while x <= self.right:
                Line(points=[x, self.y, x, self.top], width=1)
                x += step
            y = self.y
            while y <= self.top:
                Line(points=[self.x, y, self.right, y], width=1)
                y += step


class Chip(Button):
    """A rounded button: plain text, a lit toggle, or the filled main action."""
    def __init__(self, action, kind="text", **kw):
        super().__init__(background_normal="", background_down="",
                         background_disabled_normal="", background_color=(0, 0, 0, 0),
                         bold=True, **kw)
        self.kind, self.on = kind, False
        self.bind(pos=self.paint, size=self.paint, state=self.paint, disabled=self.paint)
        self.bind(on_release=lambda _: action())
        self.paint()

    def paint(self, *_):
        main = self.kind == "main"
        self.color = theme.rgba((255, 255, 255) if main else INK if self.on else BLUE)
        self.disabled_color = theme.rgba(FAINT)
        fill = BLUE if main else PALE if self.on or self.state == "down" else None
        self.canvas.before.clear()
        with self.canvas.before:
            if fill:
                Color(*theme.rgba(fill))
                RoundedRectangle(pos=self.pos, size=self.size, radius=[self.height * 0.3])
            elif self.kind == "toggle":
                Color(*theme.rgba(FAINT))
                Line(rounded_rectangle=(*self.pos, *self.size, self.height * 0.3), width=1)

    def light(self, on):
        self.on = on
        self.paint()


class Bar(Widget):
    """A slider in whole steps."""
    def __init__(self, low, high, step, on_value, **kw):
        super().__init__(**kw)
        self.low, self.high, self.step, self.on_value = low, high, step, on_value
        self.value = low
        self.bind(pos=self.redraw, size=self.redraw, disabled=self.redraw)

    def show(self, value):
        self.value = min(max(value, self.low), self.high)
        self.redraw()

    def redraw(self, *_):
        thick, pad = self.height * 0.32, dp(8)
        left, width = self.x + pad, self.width - 2 * pad
        x = left + width * (self.value - self.low) / (self.high - self.low)
        y = self.center_y - thick / 2
        self.canvas.clear()
        with self.canvas:
            Color(*theme.rgba(PALE))
            RoundedRectangle(pos=(left, y), size=(width, thick), radius=[thick / 2])
            if not self.disabled:
                Color(*theme.rgba(BLUE))
                RoundedRectangle(pos=(left, y), size=(x - left, thick), radius=[thick / 2])
                RoundedRectangle(pos=(x - dp(3), self.y), size=(dp(6), self.height),
                                 radius=[dp(3)])

    def take(self, x):
        pad = dp(8)
        part = min(max((x - self.x - pad) / max(self.width - 2 * pad, 1), 0), 1)
        value = self.low + round(part * (self.high - self.low) / self.step) * self.step
        if value != self.value:
            self.show(value)
            self.on_value(value)

    def on_touch_down(self, touch):
        if self.disabled or not self.collide_point(*touch.pos):
            return False
        touch.grab(self)
        self.take(touch.x)
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        self.take(touch.x)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        return True


class Panel(BoxLayout):
    """The tools. Drag any bare part of it to move it out of the way."""
    def __init__(self, on_drag, **kw):
        super().__init__(orientation="vertical", **kw)
        self.on_drag = on_drag
        with self.canvas.before:
            Color(*theme.rgba(PAPER, 0.97))
            back = RoundedRectangle()
            back.radius = [dp(18)] * 4
            Color(*theme.rgba(FAINT))
            handle = RoundedRectangle()
            handle.radius = [dp(2)] * 4

        def paint(*_):
            back.pos, back.size = self.pos, self.size
            handle.size = (dp(40), dp(4))
            handle.pos = (self.center_x - dp(20), self.top - dp(9))

        self.bind(pos=paint, size=paint)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if not super().on_touch_down(touch):  # not on a button or slider
            touch.grab(self)
            touch.ud["from"] = (touch.x - self.x, touch.y - self.y)
        return True  # nothing underneath should react

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_move(touch)
        dx, dy = touch.ud["from"]
        self.on_drag(touch.x - dx, touch.y - dy)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        return True


class Editable(pads.TouchControls):
    """The same controls, but a touch picks one up instead of pressing it."""
    def __init__(self, on_pick, **kw):
        self.chosen, self.snap = None, True
        self.on_pick = on_pick
        super().__init__(lambda held: None, lambda: None, **kw)

    def places(self):
        """key -> (name, centre x, centre y, width, height)"""
        out = {key: (name, x, y, 2 * r, 2 * r) for key, name, (x, y, r) in
               zip(pads.STICK_KEYS, ("Left stick", "D-pad", "Right stick"), self.sticks())}
        for text, ident, x, y, w, h, _ in self.buttons():
            out[pads.key_of(ident)] = (text, x, y, w, h)
        return out

    def change(self, key, **values):
        self.items.setdefault(key, {}).update(values)
        self.redraw()

    def on_touch_down(self, touch):
        near = [(abs(touch.x - x) + abs(touch.y - y), key)
                for key, (_, x, y, w, h) in self.places().items()
                if abs(touch.x - x) <= w / 2 and abs(touch.y - y) <= h / 2]
        if not near:
            return False
        self.chosen = min(near)[1]
        x, y = self.places()[self.chosen][1:3]
        item = self.items.get(self.chosen, {})
        touch.grab(self)
        # where the finger and the control started, and the standard place
        touch.ud["start"] = (touch.x, touch.y, x, y,
                             x - item.get("dx", 0) * self.height,
                             y - item.get("dy", 0) * self.height)
        touch.ud["moved"] = False
        self.on_pick(self.chosen)
        self.redraw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        tx, ty, x, y, home_x, home_y = touch.ud["start"]
        dx, dy = touch.x - tx, touch.y - ty
        # a tap with a wobble must not nudge the control
        if not touch.ud["moved"] and abs(dx) + abs(dy) < dp(6):
            return True
        touch.ud["moved"] = True
        x, y = x + dx, y + dy
        if self.snap:
            x, y = snapped(self, x, y)
        x, y = min(max(x, self.x), self.right), min(max(y, self.y), self.top)
        self.change(self.chosen, dx=(x - home_x) / self.height, dy=(y - home_y) / self.height)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        return True

    def redraw(self, *_):
        super().redraw()
        with self.canvas:
            for key, (name, x, y, w, h) in self.places().items():
                if self.hidden(key):  # still here to be picked and shown again
                    Color(1, 1, 1, 0.3)
                    Line(rectangle=(x - w / 2, y - h / 2, w, h), dash_length=6, dash_offset=6)
                    self.text(name, self.height * 0.03, x, y, (0.6, 0.6, 0.6))
                if key == self.chosen:
                    Color(0.3, 0.76, 0.97, 1)
                    if w == h:
                        Line(circle=(x, y, w / 2 + dp(4)), width=dp(2))
                    else:
                        Line(rounded_rectangle=(x - w / 2 - dp(4), y - h / 2 - dp(4),
                                                w + dp(8), h + dp(8), h * 0.3), width=dp(2))


class LayoutScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app, self.is_psp = app, False
        self.draft = {}  # changes stay here until Save
        self.folded = False
        root = FloatLayout()
        self.grid = Grid()
        self.pads = Editable(self.picked)
        self.spot = [0.5, 0.02]  # the panel's centre and bottom, as fractions
        self.panel = Panel(self.drag_panel, size_hint=(None, None))
        root.bind(size=self.place_panel, pos=self.place_panel)
        def row(*widgets):
            box = BoxLayout(spacing=dp(6))
            for widget in widgets:
                box.add_widget(widget)
            return box

        def label(**kw):
            item = Label(color=theme.rgba(INK), bold=True, **kw)
            return item

        self.grid_chip = Chip(self.toggle_grid, "toggle", text="Grid")
        self.snap_chip = Chip(self.toggle_snap, "toggle", text="Snap")
        self.hide = Chip(self.toggle, text="Hide")
        self.top_row = row(self.grid_chip, self.snap_chip, Chip(self.reset, text="Reset"),
                           self.hide)
        self.title = label(halign="left", valign="middle", shorten=True)
        self.title.bind(size=lambda w, size: setattr(w, "text_size", size))
        self.does = Chip(self.pick_action, "toggle")
        self.name_row = row(self.title, self.does)

        def slider(name, low, high, on_value):
            bar = Bar(low, high, 5, on_value)
            amount = label(size_hint_x=None, width=dp(48))
            return row(label(text=name, size_hint_x=None, width=dp(62)), bar, amount), bar, amount

        self.size_row, self.size_bar, self.size_text = slider(
            "Size", round(pads.SIZES[0] * 100), round(pads.SIZES[1] * 100), self.resize)
        self.fade_row, self.fade_bar, self.fade_text = slider("Opacity", 20, 100, self.fade)
        self.fold_chip = Chip(self.fold, text="Collapse")
        self.foot = row(self.fold_chip, Widget(), Chip(self.done, text="Cancel"),
                        Chip(self.save_quit, "main", text="Save & Quit"))
        self.root_box = root
        for widget in (self.grid, self.pads, self.panel):
            root.add_widget(widget)
        self.add_widget(root)
        self.fill_panel()

    def fill_panel(self):
        self.panel.clear_widgets()
        rows = [] if self.folded else [self.top_row, self.name_row, self.size_row, self.fade_row]
        for widget in rows + [self.foot]:
            self.panel.add_widget(widget)
        self.place_panel()

    def place_panel(self, *_):
        """At the bottom to begin with, then wherever it was dragged."""
        root = self.root_box
        h = root.height
        rows = len(self.panel.children)
        self.panel.padding, self.panel.spacing = [h * 0.025] * 4, h * 0.015
        self.panel.size = (min(1.2 * h, root.width * 0.6),
                           rows * h * 0.085 + (rows - 1) * h * 0.015 + h * 0.05)
        x = root.x + self.spot[0] * root.width - self.panel.width / 2
        y = root.y + self.spot[1] * root.height
        self.panel.pos = (min(max(x, root.x), root.right - self.panel.width),
                          min(max(y, root.y), root.top - self.panel.height))

    def drag_panel(self, x, y):
        root = self.root_box
        self.spot = [(x + self.panel.width / 2 - root.x) / root.width,
                     (y - root.y) / root.height]
        self.place_panel()
        # remember where it really ended up, not where the finger went
        self.spot = [(self.panel.center_x - root.x) / root.width,
                     (self.panel.y - root.y) / root.height]

    def path(self):
        return self.app.base + "/options.json"

    def open(self, is_psp):
        self.is_psp = is_psp
        self.draft = libretro.load_chosen(self.path())
        self.pads.chosen = None
        self.pads.set_psp(is_psp)
        self.pads.snap = self.draft.get("cabinet_snap", True)
        self.grid.lines = self.draft.get("cabinet_grid", True)
        self.folded = False
        self.spot = self.draft.get("cabinet_panel", self.spot)
        self.fold_chip.text = "Collapse"
        self.show_layout()
        self.fill_panel()

    def show_layout(self):
        self.pads.set_layout(self.draft.get(pads.LAYOUT_KEYS[self.is_psp], {}))
        self.grid_chip.light(self.grid.lines)
        self.snap_chip.light(self.pads.snap)
        self.fade_bar.show(round(self.pads.alpha * 100))
        self.fade_text.text = f"{self.fade_bar.value}%"
        self.grid.redraw()
        self.picked(self.pads.chosen)

    def save_quit(self):
        chosen = libretro.load_chosen(self.path())
        layout = self.pads.layout()
        chosen[pads.LAYOUT_KEYS[self.is_psp]] = layout
        buttons = remap.KEYS[self.is_psp]
        if buttons in self.draft:
            chosen[buttons] = self.draft[buttons]
        else:
            chosen.pop(buttons, None)
        chosen["cabinet_snap"], chosen["cabinet_grid"] = self.pads.snap, self.grid.lines
        chosen["cabinet_panel"] = self.spot
        libretro.save_chosen(self.path(), chosen)
        self.done()

    def action_of(self, button):
        """(label, action) the engine gets from this button, or None."""
        for label, action in remap.ACTIONS[self.is_psp]:
            if remap.button_for(self.draft, self.is_psp, action) == button:
                return label, action
        return None

    def button_id(self):
        key = self.pads.chosen
        if key and key.startswith("b") and int(key[1:]) in remap.NAMES:
            return int(key[1:])
        return None

    def picked(self, key):
        self.title.text = self.pads.places()[key][0] if key else "Tap a control, then drag it"
        self.hide.text = "Show" if key and self.pads.hidden(key) else "Hide"
        self.hide.disabled = key in (None, "end")  # End is the way out of a game
        size = self.pads.items.get(key, {}).get("size", 1.0) if key else 1.0
        self.size_bar.disabled = key is None
        self.size_bar.show(round(size * 100))
        self.size_text.text = f"{self.size_bar.value}%" if key else "-"
        button = self.button_id()
        self.does.disabled = button is None
        found = self.action_of(button) if button is not None else None
        self.does.text = "Does: " + (found[0] if found else "nothing" if button is not None
                                     else "-")

    def resize(self, percent):
        if self.pads.chosen:
            self.pads.change(self.pads.chosen, size=percent / 100)
            self.size_text.text = f"{percent}%"

    def fade(self, percent):
        self.pads.alpha = self.pads.opacity = percent / 100
        self.fade_text.text = f"{percent}%"

    def toggle(self):
        key = self.pads.chosen
        self.pads.change(key, hide=not self.pads.hidden(key))
        self.picked(key)

    def toggle_grid(self):
        self.grid.lines = not self.grid.lines
        self.grid_chip.light(self.grid.lines)
        self.grid.redraw()

    def toggle_snap(self):
        self.pads.snap = not self.pads.snap
        self.snap_chip.light(self.pads.snap)

    def fold(self):
        self.folded = not self.folded
        self.fold_chip.text = "Expand" if self.folded else "Collapse"
        self.fill_panel()

    def pick_action(self):
        button = self.button_id()
        grid = GridLayout(cols=2, spacing=dp(6), padding=dp(6))
        popup = Popup(title=f"What should {remap.NAMES[button]} do?", content=grid,
                      size_hint=(0.7, 0.85))
        for label, action in remap.ACTIONS[self.is_psp]:
            choice = Button(text=label)

            def use(_, action=action):
                remap.assign(self.draft, self.is_psp, action, button)
                popup.dismiss()
                self.picked(self.pads.chosen)

            choice.bind(on_release=use)
            grid.add_widget(choice)
        popup.open()

    def reset(self):
        """Standard places, sizes and buttons for this engine."""
        self.draft.pop(pads.LAYOUT_KEYS[self.is_psp], None)
        remap.reset(self.draft, self.is_psp)
        self.show_layout()

    def done(self):
        """Leave without saving; Save & Quit has saved already."""
        self.app.show_options(self.is_psp)
