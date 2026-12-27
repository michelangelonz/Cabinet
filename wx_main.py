"""wxPython front end for the same libretro core: keyboard or Xbox controller."""
import json
import os
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# keep reading the pad although the window belongs to wx, not SDL
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

import numpy as np
import pygame
import wx

import art
import artfetch
import updater
import games
import libretro as lr
import remap
import psp
import theme
from wx_shelf import Shelf

try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None

# a packaged .exe keeps its files beside itself, not inside the bundle
BASE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
SETTINGS = os.path.join(BASE, "settings.json")
EXT = {"win32": "dll", "darwin": "dylib"}.get(sys.platform, "so")
OPTIONS = os.path.join(BASE, "options.json")
CORE = os.environ.get("MAME_CORE", os.path.join(BASE, "mame2003_plus_libretro." + EXT))
NEW_CORE = os.environ.get("MAME_LATEST_CORE", os.path.join(BASE, "mame_libretro." + EXT))
PSP_CORE = os.environ.get("PSP_CORE", os.path.join(BASE, "ppsspp_libretro." + EXT))
# the PSP's analog stick from the keyboard: (axis, direction)
STICK_KEYS = {ord("J"): (0, -1), ord("L"): (0, 1), ord("I"): (1, -1), ord("K"): (1, 1)}

KEYS = {
    wx.WXK_UP: lr.UP, wx.WXK_DOWN: lr.DOWN, wx.WXK_LEFT: lr.LEFT, wx.WXK_RIGHT: lr.RIGHT,
    ord("Z"): lr.B, ord("X"): lr.A, ord("C"): lr.Y,
    ord("A"): lr.X, ord("S"): lr.L, ord("D"): lr.R,
    ord("5"): lr.SELECT, ord("1"): lr.START,
}
# Xbox pad as numbered by SDL's GameController API
PAD = {
    pygame.CONTROLLER_BUTTON_A: lr.B, pygame.CONTROLLER_BUTTON_B: lr.A,
    pygame.CONTROLLER_BUTTON_X: lr.Y, pygame.CONTROLLER_BUTTON_Y: lr.X,
    pygame.CONTROLLER_BUTTON_LEFTSHOULDER: lr.L, pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: lr.R,
    pygame.CONTROLLER_BUTTON_BACK: lr.SELECT, pygame.CONTROLLER_BUTTON_START: lr.START,
    pygame.CONTROLLER_BUTTON_LEFTSTICK: lr.L3, pygame.CONTROLLER_BUTTON_RIGHTSTICK: lr.R3,
    pygame.CONTROLLER_BUTTON_DPAD_UP: lr.UP, pygame.CONTROLLER_BUTTON_DPAD_DOWN: lr.DOWN,
    pygame.CONTROLLER_BUTTON_DPAD_LEFT: lr.LEFT, pygame.CONTROLLER_BUTTON_DPAD_RIGHT: lr.RIGHT,
}


class Pad:
    """First connected controller, with hot-plugging."""
    def __init__(self):
        pygame.init()
        from pygame._sdl2 import controller
        self.api = controller
        controller.init()
        self.pad = None
        self.analog = False      # True: the left stick is not also a d-pad
        self.stick = (0.0, 0.0)

    def read(self):
        pygame.event.pump()
        if self.pad and not self.pad.attached():
            self.pad = None
        if not self.pad:
            for i in range(self.api.get_count()):
                if self.api.is_controller(i):
                    self.pad = self.api.Controller(i)
                    break
        if not self.pad:
            self.stick = (0.0, 0.0)
            return set()
        held = {ident for button, ident in PAD.items() if self.pad.get_button(button)}
        for axis, ident in ((pygame.CONTROLLER_AXIS_TRIGGERLEFT, lr.L2),
                            (pygame.CONTROLLER_AXIS_TRIGGERRIGHT, lr.R2)):
            if self.pad.get_axis(axis) > 12000:
                held.add(ident)
        x = self.pad.get_axis(pygame.CONTROLLER_AXIS_LEFTX)
        y = self.pad.get_axis(pygame.CONTROLLER_AXIS_LEFTY)
        self.stick = (max(-1.0, x / 32767), max(-1.0, y / 32767))
        if self.analog:
            return held
        if x < -12000:
            held.add(lr.LEFT)
        if x > 12000:
            held.add(lr.RIGHT)
        if y < -12000:
            held.add(lr.UP)
        if y > 12000:
            held.add(lr.DOWN)
        return held


def to_rgb(frame):
    data, w, h = frame
    return np.frombuffer(data, np.uint8).reshape(h, w, 4)[:, :, :3].copy()


class Screen(wx.Panel):
    def __init__(self, parent):
        super().__init__(parent, style=wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.image, self.aspect = None, 4 / 3
        self.mode = "Original shape"
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_SIZE, lambda e: self.Refresh())

    def show(self, frame, rotation, aspect):
        rgb = np.rot90(to_rgb(frame), rotation)
        h, w = rgb.shape[:2]
        self.image = wx.Image(w, h, rgb.tobytes())
        self.aspect = aspect
        self.Refresh(False)

    def on_paint(self, _):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.BLACK_BRUSH)
        dc.Clear()
        if not self.image:
            return
        width, height = self.GetClientSize()
        w, h = lr.fit(width, height, self.aspect, self.mode)
        if w > 0 and h > 0:
            dc.DrawBitmap(wx.Bitmap(self.image.Scale(w, h)), (width - w) // 2, (height - h) // 2)


class Frame(wx.Frame):
    def __init__(self):
        super().__init__(None, title="Cabinet", size=(900, 700))
        for d in ("roms", "system", "saves"):
            os.makedirs(os.path.join(BASE, d), exist_ok=True)
        self.core = self.stream = None
        self.keys, self.last_pad, self.games = set(), set(), []
        self.stick_keys = set()
        self.rom_dir = lr.load_chosen(SETTINGS).get("rom_dir", os.path.join(BASE, "roms"))
        self.art_dir = lr.load_chosen(SETTINGS).get("art_dir", "")
        icon = os.path.join(BASE, "icon.ico")
        if os.path.exists(icon):
            self.SetIcon(wx.Icon(icon, wx.BITMAP_TYPE_ICO))

        self.query = ""
        self.fetcher = artfetch.Fetcher(BASE, self.art_found, self.art_report)
        self.engines = updater.Updater(
            os.path.join(BASE, "cores"), os.path.join(BASE, "system"),
            "win" if sys.platform == "win32" else "linux",
            lambda message: wx.CallAfter(self.SetStatusText, message))
        self.menu = wx.Panel(self)
        self.list = Shelf(self.menu, self.play)
        logo = os.path.join(BASE, "icon.png")
        if os.path.exists(logo):
            self.list.icon = wx.Image(logo).Scale(80, 80, wx.IMAGE_QUALITY_HIGH)
        self.list.actions = [
            ("Back", lambda: None),
            ("Search", self.search),
            ("About", self.about),
            ("MAME settings", self.show_options),
            ("PPSSPP settings", self.show_psp_options),
            ("ROM folder", self.choose_folder),
            ("Artwork folder", self.choose_art_folder),
            ("Get artwork", self.fetch_art),
            ("Update engines", self.update_engines),
            ("Scan", self.refresh),
            ("Exit", self.Close),
        ]
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(self.list, 1, wx.EXPAND)
        self.menu.SetSizer(box)

        self.screen = Screen(self)
        self.screen.Hide()
        self.opts = wx.Panel(self)
        back = wx.Button(self.opts, label="Back")
        back.Bind(wx.EVT_BUTTON, lambda e: self.close_options())
        self.opt_list = wx.ListBox(self.opts)
        self.opt_list.SetFont(wx.Font(wx.FontInfo(16)))
        self.opt_list.Bind(wx.EVT_CHAR_HOOK, self.on_option_key)
        self.opt_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.change(1))
        column = wx.BoxSizer(wx.VERTICAL)
        column.Add(back, 0, wx.ALL, 10)
        self.heading = wx.StaticText(self.opts)
        self.heading.SetFont(wx.Font(wx.FontInfo(18).Bold()))
        column.Add(self.heading, 0, wx.LEFT | wx.BOTTOM, 10)
        column.Add(wx.StaticText(self.opts, label="Left/Right changes a setting. Esc or B goes back."),
                   0, wx.LEFT | wx.BOTTOM, 10)
        column.Add(self.opt_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.opts.SetSizer(column)
        self.opts.Hide()

        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.menu, 1, wx.EXPAND)
        outer.Add(self.screen, 1, wx.EXPAND)
        outer.Add(self.opts, 1, wx.EXPAND)
        self.SetSizer(outer)

        self.list.Bind(wx.EVT_CHAR_HOOK, self.on_list_key)
        self.screen.Bind(wx.EVT_KEY_DOWN, self.on_key_down)
        self.screen.Bind(wx.EVT_KEY_UP, self.on_key_up)
        self.screen.Bind(wx.EVT_KILL_FOCUS, lambda e: (self.keys.clear(), e.Skip()))
        self.Bind(wx.EVT_CLOSE, self.on_close)

        self.pad = Pad()
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.tick, self.timer)
        self.refresh()
        self.Maximize()
        self.list.SetFocus()
        self.timer.Start(8)

    # ---- menu ------------------------------------------------------
    def refresh(self):
        try:
            with open(os.path.join(BASE, "titles.json"), encoding="utf-8") as f:
                titles = json.load(f)
        except (OSError, ValueError):
            titles = {}
        query = self.query.lower()
        try:
            self.games = games.scan(self.rom_dir, titles)
        except OSError:
            self.games = []
        self.games = [g for g in self.games if query in g[0].lower()]
        folders = art.cover_folders(self.art_dir, self.rom_dir, BASE)
        self.list.set_games(self.games, folders)
        if not query:  # look for missing pictures in the background
            self.fetcher.want(self.games, folders)
        if self.games:
            self.SetStatusText(f"{len(self.games)} games")
        elif query:
            self.SetStatusText(f'No game matches "{self.query}"')
        else:
            self.SetStatusText(f"No games yet. Copy games to {self.rom_dir}")

    def art_found(self, game):
        wx.CallAfter(self.list.forget, game)

    def art_report(self, message):
        wx.CallAfter(self.SetStatusText, message or f"{len(self.games)} games")

    def fetch_art(self):
        """Look again for every game still without a picture."""
        self.fetcher.stop()
        self.refresh()
        self.list.SetFocus()

    def core_file(self, name, built_in):
        return updater.current(self.engines.folder, name) or built_in

    def update_engines(self):
        with wx.SingleChoiceDialog(self, "Newer engines come from libretro.",
                                   "Update engines", self.engines.choices()) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                self.engines.choose(dialog.GetSelection())
        self.list.SetFocus()

    def choose_folder(self):
        with wx.DirDialog(self, "ROM folder", self.rom_dir) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                self.rom_dir = dialog.GetPath()
                self.remember("rom_dir", self.rom_dir)
                self.refresh()
        self.list.SetFocus()

    def choose_art_folder(self):
        with wx.DirDialog(self, "Artwork folder", self.art_dir or self.rom_dir) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                self.art_dir = dialog.GetPath()
                self.remember("art_dir", self.art_dir)
                self.refresh()
        self.list.SetFocus()

    def remember(self, key, value):
        settings = lr.load_chosen(SETTINGS)
        settings[key] = value
        lr.save_chosen(SETTINGS, settings)

    def SetStatusText(self, text):
        self.list.note = text
        self.list.Refresh()

    def search(self):
        with wx.TextEntryDialog(self, "Game name (leave empty to show all)", "Search",
                                self.query) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                self.query = dialog.GetValue().strip()
                self.refresh()
        self.list.SetFocus()

    def about(self):
        wx.MessageBox(theme.ABOUT, "About", wx.OK, self)
        self.list.SetFocus()

    def on_list_key(self, event):
        key = event.GetKeyCode()
        enter = key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
        if key == wx.WXK_F11:
            self.ShowFullScreen(not self.IsFullScreen())
        elif self.list.open:
            if key in (wx.WXK_UP, wx.WXK_DOWN):
                self.list.highlight(self.list.choice + (1 if key == wx.WXK_DOWN else -1))
            elif enter:
                self.list.choose()
            elif key == wx.WXK_ESCAPE:
                self.list.show_menu(False)
        elif key in (wx.WXK_ESCAPE, ord("M")):
            self.list.show_menu()
        elif enter:
            self.play()
        elif key in (wx.WXK_LEFT, wx.WXK_UP):
            self.list.move(-1)
        elif key in (wx.WXK_RIGHT, wx.WXK_DOWN):
            self.list.move(1)
        elif key in (wx.WXK_PAGEUP, wx.WXK_PAGEDOWN):
            self.list.move(-10 if key == wx.WXK_PAGEUP else 10)
        else:
            event.Skip()

    # ---- options screen --------------------------------------------
    def show_options(self, is_psp=False):
        # a packaged .exe has the shipped lists beside it, like its icon
        here = BASE if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
        self.settings_for, self.mapping_for = is_psp, None
        self.options = lr.read_options(here, os.path.join(BASE, "saves"), is_psp,
                                       lr.latest_mame(lr.load_chosen(OPTIONS)))
        self.heading.SetLabel("PPSSPP settings" if is_psp else "MAME settings")
        self.chosen = lr.load_chosen(OPTIONS)
        self.menu.Hide()
        self.opts.Show()
        self.Layout()
        self.fill_options(0)
        self.opt_list.SetFocus()

    def fill_options(self, select):
        if self.mapping_for is None:
            rows = ["Button mapping..."] + [
                f"{desc}:   < {self.chosen.get(key, choices[0])} >"
                for key, (desc, choices) in self.options.items()]
        else:
            psp_side = self.mapping_for
            rows = [f"{label}:   < {remap.NAMES[remap.button_for(self.chosen, psp_side, a)]} >"
                    for label, a in remap.ACTIONS[psp_side]]
            rows += ["Reset to standard", "Back to settings"]
        self.opt_list.Set(rows)
        if rows:
            self.opt_list.SetSelection(select % len(rows))

    def change(self, step):
        i = self.opt_list.GetSelection()
        if i < 0:
            return
        if self.mapping_for is not None:
            self.change_button(i, step)
            return
        if i == 0:  # the Button mapping line
            self.mapping_for = self.settings_for
            self.heading.SetLabel("PPSSPP buttons" if self.mapping_for else "MAME buttons")
            self.fill_options(0)
            return
        key, (_, choices) = list(self.options.items())[i - 1]
        current = self.chosen.get(key, choices[0])
        at = choices.index(current) if current in choices else 0
        self.chosen[key] = choices[(at + step) % len(choices)]
        lr.save_chosen(OPTIONS, self.chosen)
        if key == lr.ENGINE_KEY:  # each engine has its own list
            self.show_options()
            return
        self.fill_options(i)

    def change_button(self, i, step):
        psp_side = self.mapping_for
        actions = remap.ACTIONS[psp_side]
        if i == len(actions) + 1:
            self.show_options(psp_side)
            return
        if i == len(actions):
            remap.reset(self.chosen, psp_side)
        else:
            action = actions[i][1]
            at = remap.BUTTONS.index(remap.button_for(self.chosen, psp_side, action))
            remap.assign(self.chosen, psp_side, action,
                         remap.BUTTONS[(at + step) % len(remap.BUTTONS)])
        lr.save_chosen(OPTIONS, self.chosen)
        self.fill_options(i)

    def close_options(self):
        self.opts.Hide()
        self.menu.Show()
        self.Layout()
        self.list.SetFocus()
        self.refresh()

    def on_option_key(self, event):
        key = event.GetKeyCode()
        if key == wx.WXK_ESCAPE:
            self.close_options()
        elif key in (wx.WXK_RIGHT, wx.WXK_RETURN):
            self.change(1)
        elif key == wx.WXK_LEFT:
            self.change(-1)
        else:
            event.Skip()

    def show_psp_options(self):
        self.show_options(True)

    # ---- game ------------------------------------------------------
    def play(self):
        i = self.list.index if self.games else -1
        if self.core or i < 0 or not self.menu.IsShown():
            return
        name = self.games[i][1]
        is_psp = games.is_psp(name)
        chosen = lr.load_chosen(OPTIONS)
        latest = not is_psp and lr.latest_mame(chosen)
        try:
            if is_psp:
                psp.prepare(os.path.join(BASE, "system"), BASE)
                core, option_list, values = self.core_file("ppsspp", PSP_CORE), lr.PSP_OPTION_LIST, chosen
            else:
                option_list, values = lr.mame_settings(chosen, latest)
                core = self.core_file("mame", NEW_CORE) if latest else CORE
                art.give_mame(self.art_dir, name, os.path.join(self.rom_dir, name),
                              os.path.join(BASE, "system"), latest)
            self.core = lr.Core(core, os.path.join(BASE, "system"), os.path.join(BASE, "saves"),
                                values, option_list)
            self.core.mapping = remap.table(chosen, is_psp)
            ok = self.core.load(os.path.join(self.rom_dir, name))
        except Exception as e:  # say why, rather than sit on the menu or vanish
            self.stop()
            self.fail(f"{name} did not start.\n\n{type(e).__name__}: {e}")
            return
        if not ok:
            self.stop()
            why = ("PPSSPP could not open this file." if is_psp else
                   "The ROM zip must match the latest MAME set." if latest else
                   "The ROM zip must be from the MAME 2003-Plus (0.78) set.")
            self.fail(f"{name} would not load.\n\n{why}")
            return
        self.pad.analog = is_psp
        self.screen.mode = lr.load_chosen(OPTIONS).get(
            lr.PSP_SCREEN_KEY if is_psp else lr.SCREEN_KEY, lr.SCREEN_SIZES[0])
        if sd:
            try:
                self.stream = sd.RawOutputStream(samplerate=self.core.sample_rate,
                                                 channels=2, dtype="int16")
                self.stream.start()
            except sd.PortAudioError:
                self.stream = None
        self.menu.Hide()
        self.screen.Show()
        self.Layout()
        self.screen.SetFocus()
        self.keys.clear()
        self.stick_keys.clear()
        self.next_frame = time.perf_counter()

    def fail(self, message):
        self.SetStatusText(" ".join(message.split()))
        wx.MessageBox(message, "Cabinet", wx.OK | wx.ICON_WARNING, self)
        self.list.SetFocus()

    def stop(self):
        self.pad.analog = False
        if self.stream:
            self.stream.close()
            self.stream = None
        if self.core:
            self.core.close()
            self.core = None
        self.screen.image = None
        self.screen.Hide()
        self.menu.Show()
        self.Layout()
        self.list.SetFocus()

    def on_key_down(self, event):
        key = event.GetKeyCode()
        if key == wx.WXK_ESCAPE:
            self.stop()
        elif key == wx.WXK_F11:
            self.ShowFullScreen(not self.IsFullScreen())
        elif key in KEYS:
            self.keys.add(KEYS[key])
        elif key in STICK_KEYS:
            self.stick_keys.add(key)

    def on_key_up(self, event):
        self.keys.discard(KEYS.get(event.GetKeyCode()))
        self.stick_keys.discard(event.GetKeyCode())

    def tick(self, _):
        pad = self.pad.read()
        new, self.last_pad = pad - self.last_pad, pad
        if not self.core:
            if not self.IsActive():
                return
            if self.opts.IsShown():
                count = self.opt_list.GetCount()
                for button, step in ((lr.UP, -1), (lr.DOWN, 1)):
                    if button in new and count:
                        self.opt_list.SetSelection((self.opt_list.GetSelection() + step) % count)
                if lr.LEFT in new:
                    self.change(-1)
                if lr.RIGHT in new or lr.B in new:
                    self.change(1)
                if lr.A in new:  # Xbox B
                    self.close_options()
                return
            if self.list.open:
                if lr.UP in new:
                    self.list.highlight(self.list.choice - 1)
                if lr.DOWN in new:
                    self.list.highlight(self.list.choice + 1)
                if lr.B in new:  # Xbox A
                    self.list.choose()
                elif lr.A in new or lr.START in new:
                    self.list.show_menu(False)
                return
            if lr.START in new or lr.X in new:  # Menu button or Y
                self.list.show_menu()
                return
            if lr.UP in new or lr.LEFT in new:
                self.list.move(-1)
            if lr.DOWN in new or lr.RIGHT in new:
                self.list.move(1)
            if lr.L in new or lr.R in new:  # bumpers jump
                self.list.move(-10 if lr.L in new else 10)
            if lr.B in new:  # Xbox A
                self.play()
            return
        if {lr.SELECT, lr.START} <= pad:  # View + Menu returns to the list
            self.stop()
            return
        self.core.pressed = self.keys | pad
        stick = [0.0, 0.0]
        for axis, way in (STICK_KEYS[k] for k in self.stick_keys):
            stick[axis] += way
        self.core.analog = tuple(stick) if any(stick) else self.pad.stick
        step, now = 1 / self.core.fps, time.perf_counter()
        self.next_frame = max(self.next_frame, now - step * 3)
        ran = False
        while self.next_frame <= now:
            self.core.run()
            self.next_frame += step
            ran = True
            if self.core.stopped:
                self.stop()
                self.fail("The game closed. If it never appeared, the file may be damaged.")
                return
        if ran:
            audio = self.core.take_audio()
            if self.stream and audio:
                # drop what does not fit, so the window never blocks on sound
                self.stream.write(audio[:self.stream.write_available * 4])
            if self.core.frame:
                self.screen.show(self.core.frame, self.core.rotation, self.core.aspect)

    def on_close(self, event):
        self.timer.Stop()
        self.stop()
        event.Skip()


if __name__ == "__main__":
    app = wx.App()
    Frame().Show()
    app.MainLoop()
