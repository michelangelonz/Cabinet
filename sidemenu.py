"""Slide-over side menu of plain text items, for Kivy."""
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import theme


class Item(ButtonBehavior, Label):
    """A line of text with a highlight bar when chosen."""
    def __init__(self, **kw):
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        kw.setdefault("color", theme.rgba(theme.TEXT))
        super().__init__(padding=(dp(16), 0), **kw)
        with self.canvas.before:
            self.fill = Color(*theme.rgba(theme.HIGHLIGHT, 0))
            self.bar = Rectangle()
        self.bind(pos=self.place, size=self.place)

    def place(self, *_):
        self.bar.pos, self.bar.size = self.pos, self.size
        self.text_size = self.size

    def select(self, on):
        self.fill.a = 1 if on else 0


class Burger(Widget):
    """The three-line menu mark, drawn so it needs no picture or symbol font."""
    def __init__(self, **kw):
        kw.setdefault("size_hint_x", None)
        kw.setdefault("width", dp(24))
        super().__init__(**kw)
        with self.canvas:
            Color(*theme.rgba(theme.TEXT))
            self.lines = [Rectangle() for _ in range(3)]
        self.bind(pos=self.place, size=self.place)

    def place(self, *_):
        for line, step in zip(self.lines, (-1, 0, 1)):
            line.pos = self.x, self.center_y + step * dp(7) - dp(1.5)
            line.size = self.width, dp(3)


class Head(ButtonBehavior, BoxLayout):
    """The menu mark, icon and title at the top of the open menu; tapping closes it."""


class SideMenu(Widget):
    """actions is a list of (label, function). The function for Search is None."""
    def __init__(self, actions, on_search, icon, **kw):
        super().__init__(**kw)
        self.actions, self.index, self.items = actions, 0, []
        with self.canvas:
            Color(0, 0, 0, 0.5)
            self.shade = Rectangle()
            Color(*theme.rgba(theme.PANEL, 1))
            self.back = Rectangle()
        self.column = BoxLayout(orientation="vertical")
        head = Head(size_hint_y=None, height=dp(52), spacing=dp(10),
                         padding=(dp(12), dp(6)))
        head.add_widget(Burger())
        head.add_widget(Image(source=icon, size_hint_x=None, width=dp(40)))
        title = Label(text="Cabinet", font_size=dp(24), bold=True, halign="left",
                      valign="middle")
        title.bind(size=lambda w, size: setattr(w, "text_size", size))
        head.add_widget(title)
        head.bind(on_release=lambda _: self.close())
        self.head = head
        self.column.add_widget(head)
        self.search = TextInput(hint_text="Type a game name", multiline=False,
                                size_hint_y=None, height=0, opacity=0, disabled=True)
        self.search.bind(text=lambda *_: on_search(),
                         on_text_validate=lambda *_: self.close())
        for n, (label, _) in enumerate(actions):
            item = Item(text=label, font_size=dp(19), size_hint_y=None, height=dp(44))
            item.bind(on_release=lambda _, n=n: self.choose(n))
            self.items.append(item)
            self.column.add_widget(item)
        self.column.add_widget(self.search)
        self.column.add_widget(Widget())
        self.add_widget(self.column)
        self.bind(pos=self.place, size=self.place)

    def place(self, *_):
        width = min(dp(260), self.width * 0.6)
        self.shade.pos, self.shade.size = self.pos, self.size
        self.back.pos, self.back.size = self.pos, (width, self.height)
        self.column.pos, self.column.size = self.pos, (width, self.height)
        # shrink the rows rather than lose Exit off a short screen
        row = min(dp(44), (self.height - dp(100)) / len(self.items))
        for item in self.items:
            item.height, item.font_size = row, min(dp(19), row * 0.55)

    def highlight(self, index):
        self.index = index % len(self.items)
        for n, item in enumerate(self.items):
            item.select(n == self.index)

    def choose(self, index=None):
        self.highlight(self.index if index is None else index)
        action = self.actions[self.index][1]
        if action is None:  # Search opens a box inside the menu
            self.search.height, self.search.opacity, self.search.disabled = dp(44), 1, False
            self.search.focus = True
            return
        self.close()
        action()

    def open(self, parent):
        if not self.parent:
            self.highlight(0)
            parent.add_widget(self)

    def close(self):
        self.search.focus = False
        if not self.search.text:
            self.search.height, self.search.opacity, self.search.disabled = 0, 0, True
        if self.parent:
            self.parent.remove_widget(self)

    def on_touch_down(self, touch):
        if touch.x > self.x + self.back.size[0]:
            self.close()
        else:
            super().on_touch_down(touch)
        return True  # nothing behind the menu reacts while it is open
