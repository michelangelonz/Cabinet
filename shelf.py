"""Big-screen game picker for Kivy: a row of covers with the chosen one in the middle."""
import os

from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

import covers
import theme


class Shelf(Widget):
    def __init__(self, on_play, **kw):
        super().__init__(**kw)
        self.on_play = on_play
        self.header = dp(64)  # kept clear for the icon and title
        self.games, self.index, self.cards = [], 0, []
        self.textures, self.start = {}, None
        self.folders = []
        self.bind(pos=self.draw, size=self.draw)

    def set_games(self, games, folders):
        """games is a list of (title, name); keeps the current one selected."""
        current = self.games[self.index][1] if self.games else None
        names = [name for _, name in games]
        self.games, self.folders, self.textures = games, folders, {}
        self.index = names.index(current) if current in names else 0
        self.draw()

    def move(self, step):
        if self.games:
            self.index = (self.index + step) % len(self.games)
            self.draw()

    def play(self):
        if self.games:
            self.on_play(self.games[self.index][1])

    def texture(self, name):
        if name not in self.textures:
            path = covers.find(name, self.folders)
            try:
                self.textures[name] = CoreImage(path).texture if path else None
            except Exception:  # a damaged picture should not take the menu down
                self.textures[name] = None
        return self.textures[name]

    def text(self, value, size, x, y, width, bold=False):
        label = CoreLabel(text=value, font_size=size, bold=bold, halign="center",
                          text_size=(max(int(width), 1), None), max_lines=3, shorten=False)
        label.refresh()
        w, h = label.texture.size
        Color(1, 1, 1, 1)
        Rectangle(texture=label.texture, pos=(x - w / 2, y - h / 2), size=(w, h))

    def draw(self, *_):
        self.canvas.clear()
        self.cards = []
        if not self.games or self.width < 10 or self.height < 10:
            return
        title, name = self.games[self.index]
        with self.canvas:
            back = self.texture(name)
            if back:  # the chosen cover, cropped to fill and dimmed
                scale = max(self.width / back.width, self.height / back.height)
                w, h = self.width / scale, self.height / scale
                crop = back.get_region((back.width - w) / 2, (back.height - h) / 2, w, h)
                Color(0.22, 0.22, 0.25, 1)
                Rectangle(texture=crop, pos=self.pos, size=self.size)
            title_h = max(dp(56), self.height * 0.2)
            room = self.height - title_h - self.header
            tall = room * 0.94
            big = min(tall, self.width * 0.42 / 0.75)
            middle = self.y + title_h + room / 2
            reach = min(2, (len(self.games) - 1) // 2)
            sides = [o for d in range(reach, 0, -1) for o in (-d, d)]
            if len(self.games) == 2:
                sides = [1]
            for offset in sides + [0]:  # the middle card is drawn last, on top
                i = (self.index + offset) % len(self.games)
                scale = (1.0, 0.68, 0.48)[abs(offset)]
                h = big * scale
                w = h * 0.75
                step = (0, 0.29, 0.43)[abs(offset)] * self.width
                x = self.center_x + (step if offset > 0 else -step) - w / 2
                y = middle - h / 2
                self.cards.append((x, y, w, h, offset))
                shade = (1.0, 0.6, 0.4)[abs(offset)]
                if offset == 0:
                    Color(*theme.rgba(theme.ACCENT))
                    Rectangle(pos=(x - dp(3), y - dp(3)), size=(w + dp(6), h + dp(6)))
                Color(0.22 * shade, 0.12 * shade, 0.4 * shade, 1)
                Rectangle(pos=(x, y), size=(w, h))
                art = self.texture(self.games[i][1])
                if art:
                    fit = min(w / art.width, h / art.height)
                    aw, ah = art.width * fit, art.height * fit
                    Color(shade, shade, shade, 1)
                    Rectangle(texture=art, pos=(x + (w - aw) / 2, y + (h - ah) / 2), size=(aw, ah))
                else:
                    self.text(self.games[i][0], h * 0.09, x + w / 2, y + h / 2, w - dp(8), True)
            self.text(title, title_h * 0.38, self.center_x, self.y + title_h * 0.62,
                      self.width, True)
            self.text(f"{self.index + 1} / {len(self.games)}", title_h * 0.2,
                      self.center_x, self.y + title_h * 0.15, self.width)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        touch.grab(self)
        self.start = touch.pos
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        dx = touch.x - self.start[0]
        if abs(dx) > dp(40):  # swipe
            steps = max(1, int(abs(dx) // (self.width * 0.2)))
            self.move(-steps if dx > 0 else steps)
            return True
        for x, y, w, h, offset in reversed(self.cards):
            if x <= touch.x <= x + w and y <= touch.y <= y + h:
                if offset:
                    self.move(offset)
                else:
                    self.play()
                break
        return True
