"""Big-screen game picker for wxPython, matching shelf.py on Android."""
import wx

import covers
import slide
import theme

HEADER = 64  # kept clear for the icon and title
BRAND = wx.Rect(8, 8, 198, 48)  # clicking the menu mark, icon or title opens the menu

BACK = wx.Colour(*theme.BACKGROUND)


class Shelf(wx.Panel):
    def __init__(self, parent, on_play):
        super().__init__(parent, style=wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.on_play = on_play
        self.games, self.index, self.cards = [], 0, []
        self.folders, self.images = [], {}
        self.actions, self.open, self.choice, self.rows = [], False, 0, []
        self.note = ""
        self.shift = 0.0
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.animate, self.timer)
        self.icon = None
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_SIZE, lambda e: self.Refresh())
        self.Bind(wx.EVT_LEFT_DOWN, self.on_click)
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
            self.shift = slide.start(self.shift, step)
            if not self.timer.IsRunning():
                self.timer.Start(16)
            self.Refresh()

    def animate(self, _event):
        self.shift = slide.ease(self.shift, 0.016)
        if not self.shift:
            self.timer.Stop()
        self.Refresh()

    def forget(self, name):
        """A new picture has arrived for this game."""
        self.images.pop(name, None)
        self.Refresh()

    # ---- side menu -------------------------------------------------
    def show_menu(self, on=True):
        self.open, self.choice = on, 0
        self.Refresh()

    def highlight(self, index):
        self.choice = index % len(self.actions)
        self.Refresh()

    def choose(self):
        action = self.actions[self.choice][1]
        self.show_menu(False)
        action()

    def row_at(self, point):
        return next((n for n, rect in enumerate(self.rows) if rect.Contains(point)), None)

    def on_motion(self, event):
        row = self.row_at(event.GetPosition()) if self.open else None
        if row is not None and row != self.choice:
            self.highlight(row)

    def line(self, gc, value, size, x, cy, colour=theme.TEXT, bold=False):
        info = wx.FontInfo(wx.Size(0, max(int(size), 8)))
        gc.SetFont(wx.Font(info.Bold() if bold else info), wx.Colour(*colour))
        gc.DrawText(value, x, cy - gc.GetTextExtent(value)[1] / 2)

    def brand(self, gc):
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(wx.Colour(235, 235, 235)))
        for y in (23, 31, 39):  # the three-line menu mark
            gc.DrawRectangle(16, y, 24, 3)
        if self.icon:
            gc.DrawBitmap(gc.CreateBitmapFromImage(self.icon), 50, 12, 40, 40)
        self.line(gc, "Cabinet", 26, 100, 32, bold=True)

    def draw_chrome(self, gc, width, height):
        """The title and messages, then the menu itself when it is open."""
        self.brand(gc)
        if self.note:
            gc.SetFont(wx.Font(wx.FontInfo(wx.Size(0, 15))), wx.Colour(*theme.MUTED))
            tw = gc.GetTextExtent(self.note)[0]
            gc.DrawText(self.note, max(BRAND.right + 16, width - tw - 16), 24)
        self.rows = []
        if not self.open:
            return
        side = 260
        gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, 128)))
        gc.DrawRectangle(0, 0, width, height)
        gc.SetBrush(wx.Brush(wx.Colour(*theme.PANEL, 248)))
        gc.DrawRectangle(0, 0, side, height)
        self.brand(gc)
        row = min(46, (height - 80) / len(self.actions))
        for n, (label, _) in enumerate(self.actions):
            y = 72 + n * row
            self.rows.append(wx.Rect(0, int(y), side, int(row)))
            if n == self.choice:
                gc.SetBrush(wx.Brush(wx.Colour(*theme.HIGHLIGHT)))
                gc.DrawRectangle(0, y, side, row)
            self.line(gc, label, min(21, row * 0.55), 16, y + row / 2)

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
        if width < 10 or height < 10:
            return
        gc = wx.GraphicsContext.Create(dc)
        if self.games:
            self.draw_covers(gc, width, height)
        self.draw_chrome(gc, width, height)

    def draw_covers(self, gc, width, height):
        title, name = self.games[self.index]
        back = self.image(name)
        if back:
            self.picture(gc, back, 0, 0, width, height, fill=True)
            gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, 200)))
            gc.DrawRectangle(0, 0, width, height)
        title_h = max(64, height * 0.2)
        big = min((height - title_h - HEADER) * 0.94, width * 0.42 / 0.75)
        middle = HEADER + (height - title_h - HEADER) / 2
        for offset, place in slide.places(len(self.games), self.shift):
            game_title, game = self.games[(self.index + offset) % len(self.games)]
            scale, step, shade = slide.look(place)
            h = big * scale
            w = h * 0.75
            step *= width
            x = width / 2 + (step if place > 0 else -step) - w / 2
            y = middle - h / 2
            self.cards.append((wx.Rect(int(x), int(y), int(w), int(h)), offset))
            if offset == 0:
                gc.SetBrush(wx.Brush(wx.Colour(*theme.ACCENT)))
                gc.DrawRectangle(x - 4, y - 4, w + 8, h + 8)
            gc.SetBrush(wx.Brush(wx.Colour(int(56 * shade), int(31 * shade), int(102 * shade))))
            gc.DrawRectangle(x, y, w, h)
            art = self.image(game)
            if art:
                self.picture(gc, art, x, y, w, h)
                if shade < 1:
                    gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, int(255 * (1 - shade)))))
                    gc.DrawRectangle(x, y, w, h)
            else:
                self.text(gc, game_title, h * 0.09, x + w / 2, y + h / 2, w - 8)
        self.text(gc, title, title_h * 0.34, width / 2, height - title_h * 0.6, width - 20)
        self.text(gc, f"{self.index + 1} / {len(self.games)}", title_h * 0.17,
                  width / 2, height - title_h * 0.15, width)

    def on_click(self, event):
        self.SetFocus()
        point = event.GetPosition()
        if self.open:
            row = self.row_at(point)
            if row is None:
                self.show_menu(False)
            else:
                self.choice = row
                self.choose()
            return
        if BRAND.Contains(point):
            self.show_menu()
            return
        for rect, offset in reversed(self.cards):
            if rect.Contains(point):
                if offset:
                    self.move(offset)
                else:  # one click on the middle cover, as on Android
                    self.on_play()
                break
