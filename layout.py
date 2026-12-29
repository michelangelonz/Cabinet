"""The on-screen controls editor: drag, resize, hide, fade and remap."""
from kivy.graphics import Color, Line
from kivy.metrics import dp
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen

import libretro
import remap
import touch as pads

FADES = (1.0, 0.75, 0.5, 0.3)


class Editable(pads.TouchControls):
    """The same controls, but a touch picks one up instead of pressing it."""
    def __init__(self, on_pick, on_moved, **kw):
        self.chosen = None
        self.on_pick, self.on_moved = on_pick, on_moved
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
        touch.ud["start"] = (touch.x, touch.y, item.get("dx", 0), item.get("dy", 0))
        self.on_pick(self.chosen)
        self.redraw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        sx, sy, dx, dy = touch.ud["start"]
        self.change(self.chosen, dx=dx + (touch.x - sx) / self.height,
                    dy=dy + (touch.y - sy) / self.height)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        self.on_moved()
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
                    Color(1, 0.8, 0.1, 1)
                    Line(rectangle=(x - w / 2, y - h / 2, w, h), width=dp(2))


class LayoutScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app, self.is_psp = app, False
        root = FloatLayout()
        self.pads = Editable(self.picked, self.save)
        panel = GridLayout(cols=2, spacing=dp(4), size_hint=(0.34, 0.62),
                           pos_hint={"center_x": 0.5, "top": 0.98})
        self.title = Label(bold=True, halign="center", valign="middle")
        self.title.bind(size=lambda w, size: setattr(w, "text_size", size))

        def button(text, action):
            b = Button(text=text, halign="center", valign="middle")
            b.bind(size=lambda w, size: setattr(w, "text_size", size))
            b.bind(on_release=lambda _: action())
            panel.add_widget(b)
            return b

        panel.add_widget(self.title)
        self.fade = button("", self.next_fade)
        button("Smaller", lambda: self.resize(1 / 1.1))
        button("Bigger", lambda: self.resize(1.1))
        self.hide = button("Hide", self.toggle)
        self.does = button("", self.pick_action)
        button("Reset all", self.reset)
        button("Done", self.done)
        # controls go on top, so one dragged over the panel can still be picked up
        root.add_widget(panel)
        root.add_widget(self.pads)
        self.add_widget(root)

    def path(self):
        return self.app.base + "/options.json"

    def open(self, is_psp):
        self.is_psp = is_psp
        self.pads.chosen = None
        self.pads.set_psp(is_psp)
        chosen = libretro.load_chosen(self.path())
        self.pads.set_layout(chosen.get(pads.LAYOUT_KEYS[is_psp], {}))
        self.pads.opacity = 1  # solid while editing
        self.picked(None)

    def save(self):
        chosen = libretro.load_chosen(self.path())
        chosen[pads.LAYOUT_KEYS[self.is_psp]] = self.pads.layout()
        libretro.save_chosen(self.path(), chosen)

    def action_of(self, button):
        """(label, action) the engine gets from this button, or None."""
        chosen = libretro.load_chosen(self.path())
        for label, action in remap.ACTIONS[self.is_psp]:
            if remap.button_for(chosen, self.is_psp, action) == button:
                return label, action
        return None

    def button_id(self):
        key = self.pads.chosen
        if key and key.startswith("b") and int(key[1:]) in remap.NAMES:
            return int(key[1:])
        return None

    def picked(self, key):
        name = self.pads.places()[key][0] if key else "Tap a control, then drag it"
        self.title.text = name
        self.hide.text = "Show" if key and self.pads.hidden(key) else "Hide"
        self.hide.disabled = key in (None, "end")  # End is the way out of a game
        self.fade.text = f"Solid: {int(self.pads.alpha * 100)}%"
        button = self.button_id()
        self.does.disabled = button is None
        found = self.action_of(button) if button is not None else None
        self.does.text = "Does: " + (found[0] if found else "nothing" if button is not None
                                     else "-")

    def resize(self, by):
        key = self.pads.chosen
        if key:
            size = self.pads.items.get(key, {}).get("size", 1.0) * by
            self.pads.change(key, size=min(max(size, pads.SIZES[0]), pads.SIZES[1]))
            self.save()

    def toggle(self):
        key = self.pads.chosen
        self.pads.change(key, hide=not self.pads.hidden(key))
        self.save()
        self.picked(key)

    def next_fade(self):
        now = self.pads.alpha
        self.pads.alpha = FADES[(FADES.index(now) + 1) % len(FADES)] if now in FADES else 1.0
        self.pads.opacity = self.pads.alpha  # show what it will look like
        self.save()
        self.picked(self.pads.chosen)

    def pick_action(self):
        button = self.button_id()
        grid = GridLayout(cols=2, spacing=dp(6), padding=dp(6))
        popup = Popup(title=f"What should {remap.NAMES[button]} do?", content=grid,
                      size_hint=(0.7, 0.85))
        for label, action in remap.ACTIONS[self.is_psp]:
            choice = Button(text=label)

            def use(_, action=action):
                chosen = libretro.load_chosen(self.path())
                remap.assign(chosen, self.is_psp, action, button)
                libretro.save_chosen(self.path(), chosen)
                popup.dismiss()
                self.picked(self.pads.chosen)

            choice.bind(on_release=use)
            grid.add_widget(choice)
        popup.open()

    def reset(self):
        """Standard places, sizes and buttons for this engine."""
        chosen = libretro.load_chosen(self.path())
        chosen.pop(pads.LAYOUT_KEYS[self.is_psp], None)
        remap.reset(chosen, self.is_psp)
        libretro.save_chosen(self.path(), chosen)
        self.open(self.is_psp)

    def done(self):
        self.app.show_options(self.is_psp)
