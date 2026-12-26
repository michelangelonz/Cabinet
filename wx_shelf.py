"""Big-screen game picker for wxPython, matching shelf.py on Android."""
import wx

import covers

BACK = wx.Colour(10, 8, 18)


class Shelf(wx.Panel):
    def __init__(self, parent, on_play):
        super().__init__(parent, style=wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.on_play = on_play
        self.games, self.index, self.cards = [], 0, []
        self.folders, self.images = [], {}
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_SIZE, lambda e: self.Refresh())
        self.Bind(wx.EVT_LEFT_DOWN, self.on_click)
        self.Bind(wx.EVT_LEFT_DCLICK, self.on_click)
        self.Bind(wx.EVT_MOUSEWHEEL, lambda e: self.move(-1 if e.GetWheelRotation() > 0 else 1))

    def set_games(self, games, folders):
        current = self.games[self.index][1] if self.games else None
        names = [name for _, name in games]
        self.games, self.folders, self.images = games, folders, {}
        self.index = names.index(current) if current in names else 0
        self.Refresh()

    def move(self, step):
        if self.games:
            self.index = (self.index + step) % len(self.games)
            self.Refresh()

    def image(self, name):
        if name not in self.images:
            path = covers.find(name, self.folders)
            image = None
            if path:
                quiet = wx.LogNull()  # no error popup for a damaged picture
                image = wx.Image(path)
                del quiet
            self.images[name] = image if image and image.IsOk() else None
        return self.images[name]

    def picture(self, gc, image, x, y, w, h, fill=False):
        iw, ih = image.GetSize()
        scale = (max if fill else min)(w / iw, h / ih)
        dw, dh = iw * scale, ih * scale
        gc.DrawBitmap(gc.CreateBitmapFromImage(image), x + (w - dw) / 2, y + (h - dh) / 2, dw, dh)

    def text(self, gc, value, size, cx, cy, width):
        size = max(int(size), 8)
        gc.SetFont(wx.Font(wx.FontInfo(wx.Size(0, size)).Bold()), wx.WHITE)
        lines, line = [], ""
        for word in value.split():
            attempt = (line + " " + word).strip()
            if line and gc.GetTextExtent(attempt)[0] > width:
                lines.append(line)
                line = word
            else:
                line = attempt
        lines = (lines + [line])[:3]
        height = gc.GetTextExtent("Ag")[1]
        top = cy - height * len(lines) / 2
        for n, row in enumerate(lines):
            gc.DrawText(row, cx - gc.GetTextExtent(row)[0] / 2, top + n * height)

    def on_paint(self, _):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(BACK))
        dc.Clear()
        self.cards = []
        width, height = self.GetClientSize()
        if not self.games or width < 10 or height < 10:
            return
        gc = wx.GraphicsContext.Create(dc)
        title, name = self.games[self.index]
        back = self.image(name)
        if back:
            self.picture(gc, back, 0, 0, width, height, fill=True)
            gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, 200)))
            gc.DrawRectangle(0, 0, width, height)
        title_h = max(64, height * 0.2)
        big = min((height - title_h) * 0.94, width * 0.42 / 0.75)
        middle = (height - title_h) / 2
        reach = min(2, (len(self.games) - 1) // 2)
        sides = [o for d in range(reach, 0, -1) for o in (-d, d)]
        if len(self.games) == 2:
            sides = [1]
        for offset in sides + [0]:
            game_title, game = self.games[(self.index + offset) % len(self.games)]
            h = big * (1.0, 0.68, 0.48)[abs(offset)]
            w = h * 0.75
            step = (0, 0.29, 0.43)[abs(offset)] * width
            x = width / 2 + (step if offset > 0 else -step) - w / 2
            y = middle - h / 2
            self.cards.append((wx.Rect(int(x), int(y), int(w), int(h)), offset))
            shade = (1.0, 0.6, 0.4)[abs(offset)]
            if offset == 0:
                gc.SetBrush(wx.Brush(wx.Colour(255, 204, 51)))
                gc.DrawRectangle(x - 4, y - 4, w + 8, h + 8)
            gc.SetBrush(wx.Brush(wx.Colour(int(56 * shade), int(31 * shade), int(102 * shade))))
            gc.DrawRectangle(x, y, w, h)
            art = self.image(game)
            if art:
                self.picture(gc, art, x, y, w, h)
                if offset:
                    gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, int(255 * (1 - shade)))))
                    gc.DrawRectangle(x, y, w, h)
            else:
                self.text(gc, game_title, h * 0.09, x + w / 2, y + h / 2, w - 8)
        self.text(gc, title, title_h * 0.34, width / 2, height - title_h * 0.6, width - 20)
        self.text(gc, f"{self.index + 1} / {len(self.games)}", title_h * 0.17,
                  width / 2, height - title_h * 0.15, width)

    def on_click(self, event):
        self.SetFocus()
        for rect, offset in reversed(self.cards):
            if rect.Contains(event.GetPosition()):
                if offset:
                    self.move(offset)
                elif event.LeftDClick():
                    self.on_play()
                break
