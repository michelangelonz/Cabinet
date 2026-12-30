"""Cabinet: a game selection screen and touch controls around a libretro MAME core."""
import json
import os

from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.window import Window
from kivy.graphics import Color, PopMatrix, PushMatrix, Rectangle, Rotate
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.uix.behaviors import ButtonBehavior
from kivy.utils import platform

import art
import artfetch
import updater
import games
import layout
import libretro
import remap
import psp
import theme
from gamepad import Gamepad
from shelf import Shelf
from sidemenu import Burger, SideMenu
from touch import LAYOUT_KEYS, TouchControls


def base_dir():
    if platform == "android":
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        return activity.getExternalFilesDir(None).getAbsolutePath()
    return os.path.dirname(os.path.abspath(__file__))


def cores_dir():
    """Where downloaded engines live: Android only runs code from private storage."""
    if platform == "android":
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        return os.path.join(activity.getFilesDir().getAbsolutePath(), "cores")
    return os.path.join(base_dir(), "cores")


def core_path(is_psp=False, latest=False):
    name = "ppsspp" if is_psp else "mame" if latest else "mame2003_plus"
    newer = updater.current(cores_dir(), name)  # only ever set for mame and ppsspp
    if newer:
        return newer
    if platform == "android":
        return f"lib{name}.so"  # packaged inside the APK
    ext = {"win": "dll", "macosx": "dylib"}.get(platform, "so")
    variable = "PSP_CORE" if is_psp else "MAME_LATEST_CORE" if latest else "MAME_CORE"
    return os.environ.get(variable,
                          os.path.join(base_dir(), f"{name}_libretro.{ext}"))


class Audio:
    """Streams core audio through Android's AudioTrack (silent elsewhere)."""
    def __init__(self, rate):
        self.track = None
        if platform != "android":
            return
        from jnius import autoclass
        Track = autoclass("android.media.AudioTrack")
        Format = autoclass("android.media.AudioFormat")
        out, pcm = Format.CHANNEL_OUT_STEREO, Format.ENCODING_PCM_16BIT
        size = max(Track.getMinBufferSize(rate, out, pcm), rate // 10 * 4)
        # 3 = STREAM_MUSIC, 1 = MODE_STREAM
        self.track = Track(3, rate, out, pcm, size, 1)
        self.track.play()

    def write(self, data):
        if self.track and data:
            self.track.write(data, 0, len(data), 1)  # 1 = non-blocking

    def close(self):
        if self.track:
            self.track.stop()
            self.track.release()
            self.track = None


class GameView(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.texture, self.key = None, None
        self.rotation, self.aspect = 0, 4 / 3
        self.mode = "Original shape"
        with self.canvas:
            Color(1, 1, 1)
            PushMatrix()
            self.rot = Rotate()
            self.rect = Rectangle(size=(0, 0))
            PopMatrix()
        self.bind(pos=self.layout, size=self.layout)

    def show(self, frame, rotation, aspect):
        data, w, h = frame
        key = (w, h, rotation, aspect)
        if key != self.key:
            self.key, self.rotation, self.aspect = key, rotation, aspect
            self.texture = Texture.create(size=(w, h), colorfmt="rgba")
            self.texture.mag_filter = "nearest"
            self.texture.flip_vertical()
            self.rect.texture = self.texture
            self.layout()
        self.texture.blit_buffer(data, colorfmt="rgba", bufferfmt="ubyte")
        self.canvas.ask_update()

    def layout(self, *_):
        # aspect describes the picture as seen on screen, after rotation
        w, h = libretro.fit(self.width, self.height, self.aspect, self.mode)
        if self.rotation % 2:
            w, h = h, w
        self.rect.size = (w, h)
        self.rect.pos = (self.center_x - w / 2, self.center_y - h / 2)
        self.rot.origin = self.center
        self.rot.angle = self.rotation * 90


class Header(ButtonBehavior, BoxLayout):
    """The icon and title; tapping either opens the menu."""


class MenuScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.root_layout = FloatLayout()
        self.shelf = Shelf(app.play)
        self.side = SideMenu([
            ("Back", lambda: None),
            ("Search", None),
            ("About", app.about),
            ("MAME settings", app.show_options),
            ("PPSSPP settings", app.show_psp_options),
            ("ROM folder", app.choose_folder),
            ("Artwork folder", app.choose_art_folder),
            ("Get artwork", app.fetch_art),
            ("Update engines", app.update_engines),
            ("Scan", self.refresh),
            ("Exit", app.stop),
        ], self.refresh, app.icon)
        self.search = self.side.search
        header = Header(size_hint=(None, None), size=(dp(212), dp(48)),
                           spacing=dp(10), padding=(dp(12), dp(4)),
                           pos_hint={"x": 0, "top": 0.99})
        header.add_widget(Burger())
        header.add_widget(Image(source=app.icon, size_hint_x=None, width=dp(40)))
        header.add_widget(Label(text="Cabinet", font_size=dp(24), bold=True,
                                size_hint_x=None, width=dp(104)))
        header.bind(on_release=lambda _: self.open_menu())  # mark, icon or title
        self.status = Label(size_hint=(0.5, None), height=dp(48), halign="right",
                            valign="middle", color=theme.rgba(theme.MUTED),
                            pos_hint={"right": 0.98, "top": 1})
        self.status.bind(size=lambda w, s: setattr(w, "text_size", s))
        for w in (self.shelf, header, self.status):
            self.root_layout.add_widget(w)
        self.add_widget(self.root_layout)

    def open_menu(self):
        self.side.open(self.root_layout)

    def on_pre_enter(self):
        self.refresh()

    def refresh(self):
        roms = self.app.rom_dir
        try:
            with open(os.path.join(self.app.base, "titles.json"), encoding="utf-8") as f:
                titles = json.load(f)
        except (OSError, ValueError):
            titles = {}
        error = None
        try:
            found = games.scan(roms, titles)
        except OSError as e:
            found, error = [], e.strerror
        query = self.search.text.lower()
        found = [g for g in found if query in g[0].lower()]
        if error:
            self.status.text = f"Cannot read {roms}: {error}"
        elif found:
            self.status.text = f"{len(found)} games"
        elif query:
            self.status.text = f"No game matches \"{query}\""
        else:
            self.status.text = f"No games yet. Copy games to {roms}"
        folders = art.cover_folders(self.app.art_dir, roms, self.app.base)
        self.shelf.set_games(found, folders)
        if not query:  # look for missing pictures in the background
            self.app.fetcher.want(found, folders)


class FolderScreen(Screen):
    """Browse to a folder: the games, or the artwork."""
    def __init__(self, app, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        self.path = Label(size_hint_y=None, height=dp(32), shorten=True)
        self.chooser = FileChooserListView(dirselect=True, filters=[lambda folder, name: False])
        self.chooser.bind(path=self.show_choice, selection=self.show_choice)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        use = Button(text="USE THIS FOLDER")
        use.bind(on_release=lambda _: self.on_use(self.chosen()))
        cancel = Button(text="CANCEL")
        cancel.bind(on_release=lambda _: setattr(app.sm, "current", "menu"))
        row.add_widget(use)
        row.add_widget(cancel)
        hint = Label(text="Tap a folder to pick it, double-tap to open it",
                     size_hint_y=None, height=dp(24))
        for w in (self.path, hint, self.chooser, row):
            root.add_widget(w)
        self.add_widget(root)

    def open(self, path, on_use):
        self.on_use = on_use
        self.chooser.path = path
        self.chooser.selection = []
        self.show_choice()

    def chosen(self):
        """The highlighted folder, or the one being browsed if none is."""
        picked = self.chooser.selection
        path = os.path.join(self.chooser.path, picked[0]) if picked else self.chooser.path
        return os.path.normpath(path)

    def show_choice(self, *_):
        self.path.text = self.chosen()


def allow_storage():
    """Android: ask for access to folders outside the app's own."""
    from jnius import autoclass
    if autoclass("android.os.Build$VERSION").SDK_INT < 30:
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.READ_EXTERNAL_STORAGE])
        return True
    if autoclass("android.os.Environment").isExternalStorageManager():
        return True
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = autoclass("android.content.Intent")(
        autoclass("android.provider.Settings").ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
        autoclass("android.net.Uri").parse("package:" + activity.getPackageName()))
    activity.startActivity(intent)
    return False


class OptionsScreen(Screen):
    """The core's own settings. Tap one to step through its choices."""
    waiting = None  # set while a button is being chosen
    focus = None    # the row a controller or keyboard is on; none for touch
    parent_is_settings = None  # on the button list: which settings it came from

    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        back = Button(text="BACK", size_hint_y=None, height=dp(48))
        back.bind(on_release=lambda _: setattr(app.sm, "current", "menu"))
        root.add_widget(back)
        self.back_button = back
        self.heading = Label(size_hint_y=None, height=dp(32), font_size=dp(20), bold=True)
        root.add_widget(self.heading)
        self.rows = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.rows.bind(minimum_height=self.rows.setter("height"))
        self.scroll = scroll = ScrollView()
        scroll.add_widget(self.rows)
        root.add_widget(scroll)
        self.add_widget(root)

    def row(self, text, on_tap):
        row = Button(text=text, size_hint_y=None, height=dp(48),
                     halign="center", valign="middle")
        row.bind(size=lambda w, size: setattr(w, "text_size", size))
        row.bind(on_release=on_tap)
        self.rows.add_widget(row)

    def items(self):
        """BACK and then the rows, top to bottom."""
        return [self.back_button] + self.rows.children[::-1]

    def show_focus(self):
        items = self.items()
        for i, item in enumerate(items):
            on = i == self.focus
            # the tint multiplies the grey button, so it is pushed past full
            item.background_color = ([c * 2.4 for c in theme.rgba(theme.ACCENT)[:3]] + [1]
                                     if on else (1, 1, 1, 1))
        if self.focus and self.scroll.height < self.rows.height:
            # set it outright: a scroll_to would run before the rows are placed
            below = len(items) - 1 - self.focus
            self.scroll.scroll_y = min(max(below / max(len(items) - 2, 1), 0), 1)

    def keep_focus(self, heading):
        """A refill of the same list stays put; a new list starts at the top."""
        if heading != self.heading.text and self.focus is not None:
            self.focus = 1
        self.heading.text = heading

    def move(self, by):
        count = len(self.items())
        self.focus = 1 if self.focus is None else (self.focus + by) % count
        self.show_focus()

    def activate(self, by=1):
        if self.focus is None:
            return self.move(0)
        item = self.items()[min(self.focus, len(self.items()) - 1)]
        if hasattr(item, "step"):
            item.step(item, by)
        elif by > 0:
            item.dispatch("on_release")

    def change(self, by):
        """Left and right only alter settings; they never open anything."""
        if self.focus is not None and hasattr(self.items()[self.focus], "step"):
            self.activate(by)

    def back(self):
        if self.parent_is_settings is None:
            self.app.sm.current = "menu"
        else:
            self.app.show_options(self.parent_is_settings)

    def fill_buttons(self, is_psp):
        """The button mapping for one engine. Tap an action to change it."""
        self.keep_focus("PPSSPP buttons" if is_psp else "MAME buttons")
        self.parent_is_settings = is_psp
        path = os.path.join(self.app.base, "options.json")
        chosen = libretro.load_chosen(path)
        self.rows.clear_widgets()
        for label, action in remap.ACTIONS[is_psp]:
            name = remap.NAMES[remap.button_for(chosen, is_psp, action)]
            self.row(f"{label}:  {name}",
                     lambda _, label=label, action=action: self.pick(is_psp, label, action))

        def reset(_):
            remap.reset(chosen, is_psp)
            libretro.save_chosen(path, chosen)
            self.fill_buttons(is_psp)

        self.row("Reset to standard", reset)
        self.row("Back to settings", lambda _: self.app.show_options(is_psp))
        self.show_focus()

    def pick(self, is_psp, label, action):
        """Choose by tapping a name, or by pressing that button on a controller."""
        grid = GridLayout(cols=4, spacing=dp(6), padding=dp(6))
        popup = Popup(title=f"Button for {label}: tap one, or press it on your controller",
                      content=grid, size_hint=(0.9, 0.8))

        def use(button):
            path = os.path.join(self.app.base, "options.json")
            chosen = libretro.load_chosen(path)
            remap.assign(chosen, is_psp, action, button)
            libretro.save_chosen(path, chosen)
            self.waiting = None
            popup.dismiss()
            self.fill_buttons(is_psp)

        for button, name in remap.NAMES.items():
            key = Button(text=name)
            key.bind(on_release=lambda _, button=button: use(button))
            grid.add_widget(key)
        self.waiting = use
        popup.bind(on_dismiss=lambda *_: setattr(self, "waiting", None))
        popup.open()

    def fill(self, heading, options, is_psp=False):
        self.keep_focus(heading)
        self.parent_is_settings = None
        path = os.path.join(self.app.base, "options.json")
        chosen = libretro.load_chosen(path)
        self.rows.clear_widgets()
        self.row("Edit touch controls", lambda _: self.app.edit_controls(is_psp))
        self.row("Button mapping", lambda _: self.fill_buttons(is_psp))
        for key, (desc, choices) in options.items():
            value = chosen.get(key, choices[0])
            row = Button(text=f"{desc}:  {value}", size_hint_y=None, height=dp(48),
                         halign="center", valign="middle")
            row.bind(size=lambda w, size: setattr(w, "text_size", size))

            def step(button, by=1, key=key, desc=desc, choices=choices):
                current = chosen.get(key, choices[0])
                i = choices.index(current) + by if current in choices else 0
                chosen[key] = choices[i % len(choices)]
                button.text = f"{desc}:  {chosen[key]}"
                libretro.save_chosen(path, chosen)
                if key == libretro.ENGINE_KEY:  # each engine has its own list
                    self.app.show_options()

            row.bind(on_release=lambda button, step=step: step(button))
            row.step = step
            self.rows.add_widget(row)
        self.show_focus()


class PlayScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        root = FloatLayout()
        self.view = GameView()
        self.controls = TouchControls(self.set_touch, app.stop_game, self.set_stick,
                                      self.set_right_stick)
        for w in (self.view, self.controls):
            root.add_widget(w)
        self.add_widget(root)
        self.app = app
        self.touch_held, self.pad_held = set(), set()
        self.touch_stick = self.pad_stick = self.right_stick = (0.0, 0.0)

    def set_touch(self, held):
        self.touch_held = held
        self.send()

    def set_pad(self, held):
        self.pad_held = held
        self.send()

    def set_stick(self, stick):
        self.touch_stick = stick
        self.send()

    def set_right_stick(self, stick):
        self.right_stick = stick
        self.send()

    def set_pad_stick(self, stick):
        self.pad_stick = stick
        self.send()

    def send(self):
        if self.app.core:
            self.app.core.pressed = self.touch_held | self.pad_held
            self.app.core.analog = (self.touch_stick if any(self.touch_stick)
                                    else self.pad_stick)
            self.app.core.analog_right = self.right_stick


class CabinetApp(App):
    title = "Cabinet"
    core = None
    event = None
    tv = None
    tv_check = None

    def build(self):
        self.base = base_dir()
        self.fetcher = artfetch.Fetcher(self.base, self.art_found, self.art_report)
        self.engines = updater.Updater(
            cores_dir(), self.core_dirs()[0],
            platform if platform in ("android", "win") else "linux", self.engine_report)
        self.settings = os.path.join(self.base, "settings.json")
        settings = libretro.load_chosen(self.settings)
        self.rom_dir = settings.get("rom_dir", os.path.join(self.base, "roms"))
        self.art_dir = settings.get("art_dir", "")
        self.icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
        for d in ("roms", "system", "saves", "art"):
            os.makedirs(os.path.join(self.base, d), exist_ok=True)
        self.sm = ScreenManager()
        self.menu = MenuScreen(self, name="menu")
        self.game = PlayScreen(self, name="play")
        self.sm.add_widget(self.menu)
        self.sm.add_widget(self.game)
        self.options = OptionsScreen(self, name="options")
        self.sm.add_widget(self.options)
        self.editor = layout.LayoutScreen(self, name="layout")
        self.sm.add_widget(self.editor)
        self.folder = FolderScreen(self, name="folder")
        self.sm.add_widget(self.folder)
        Window.clearcolor = theme.rgba(theme.BACKGROUND)
        Window.bind(on_keyboard=self.on_key)
        self.pad = Gamepad(self.on_pad, self.game.set_pad_stick)
        return self.sm

    def choose_folder(self):
        self.browse(self.rom_dir, self.set_rom_dir, "ROM FOLDER")

    @mainthread
    def art_found(self, game):
        self.menu.shelf.forget(game)

    @mainthread
    def art_report(self, message):
        self.menu.status.text = message or f"{len(self.menu.shelf.games)} games"

    def fetch_art(self):
        """Look again for every game still without a picture."""
        self.fetcher.stop()
        self.menu.refresh()

    @mainthread
    def engine_report(self, message):
        self.menu.status.text = message

    def update_engines(self):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        popup = Popup(title="Update engines", content=box, size_hint=(0.8, 0.7))
        for index, text in enumerate(self.engines.choices()):
            button = Button(text=text)

            def pick(_, index=index):
                popup.dismiss()
                self.engines.choose(index)

            button.bind(on_release=pick)
            box.add_widget(button)
        popup.open()

    def choose_art_folder(self):
        self.browse(self.art_dir or self.rom_dir, self.set_art_dir, "ARTWORK FOLDER")

    def browse(self, start, on_use, item):
        if platform == "android":
            if not allow_storage():
                self.menu.status.text = f"Allow file access, then press {item} again."
                return
            if start.startswith(self.base):
                start = "/storage/emulated/0"
        self.folder.open(start if os.path.isdir(start) else os.path.expanduser("~"), on_use)
        self.sm.current = "folder"

    def set_rom_dir(self, path):
        self.rom_dir = path
        self.remember("rom_dir", path)
        self.sm.current = "menu"
        self.menu.refresh()

    def set_art_dir(self, path):
        self.art_dir = path
        self.remember("art_dir", path)
        self.sm.current = "menu"
        self.menu.refresh()

    def remember(self, key, value):
        settings = libretro.load_chosen(self.settings)
        settings[key] = value
        libretro.save_chosen(self.settings, settings)

    def core_dirs(self):
        return os.path.join(self.base, "system"), os.path.join(self.base, "saves")

    def show_options(self, is_psp=False):
        here = os.path.dirname(os.path.abspath(__file__))
        latest = libretro.latest_mame(
            libretro.load_chosen(os.path.join(self.base, "options.json")))
        self.options.fill("PPSSPP settings" if is_psp else "MAME settings",
                          libretro.read_options(here, self.core_dirs()[1], is_psp, latest), is_psp)
        self.sm.current = "options"

    def edit_controls(self, is_psp):
        self.editor.open(is_psp)
        self.sm.current = "layout"

    def show_psp_options(self):
        self.show_options(True)

    def play(self, name):
        try:
            self.start_game(name)
        except Exception as e:  # say why, rather than sit on the menu or vanish
            self.stop_game()
            self.fail(f"{name} did not start.\n\n{type(e).__name__}: {e}")

    def fail(self, message):
        self.menu.status.text = " ".join(message.split())
        label = Label(text=message, halign="center", valign="middle")
        label.bind(size=lambda widget, size: setattr(widget, "text_size", size))
        Popup(title="Cabinet", content=label, size_hint=(0.8, 0.6)).open()

    def start_game(self, name):
        chosen = libretro.load_chosen(os.path.join(self.base, "options.json"))
        is_psp = games.is_psp(name)
        if is_psp:
            psp.prepare(self.core_dirs()[0], os.path.dirname(os.path.abspath(__file__)))
        latest = not is_psp and libretro.latest_mame(chosen)
        if is_psp:
            option_list, values = libretro.PSP_OPTION_LIST, chosen
        else:
            option_list, values = libretro.mame_settings(chosen, latest)
            art.give_mame(self.art_dir, name, os.path.join(self.rom_dir, name),
                          self.core_dirs()[0], latest)
        self.core = libretro.Core(core_path(is_psp, latest), *self.core_dirs(),
                                  values, option_list)
        self.core.mapping = remap.table(chosen, is_psp)
        if not self.core.load(os.path.join(self.rom_dir, name)):
            self.stop_game()
            why = ("PPSSPP could not open this file." if is_psp else
                   "The ROM zip must match the latest MAME set." if latest else
                   "The ROM zip must be from the MAME 2003-Plus (0.78) set.")
            self.fail(f"{name} would not load.\n\n{why}")
            return
        self.game.controls.set_psp(is_psp)
        self.game.controls.set_layout(chosen.get(LAYOUT_KEYS[is_psp], {}))
        self.pad.analog_mode(is_psp)
        self.screen_mode = chosen.get(libretro.PSP_SCREEN_KEY if is_psp else libretro.SCREEN_KEY,
                                      libretro.SCREEN_SIZES[0])
        self.game.view.mode = self.screen_mode
        self.game.view.key = None
        self.audio = Audio(self.core.sample_rate)
        self.debt = 0.0
        self.sm.current = "play"
        self.event = Clock.schedule_interval(self.tick, 0)
        if platform == "android":
            self.check_tv()
            self.tv_check = Clock.schedule_interval(self.check_tv, 1)

    def tick(self, dt):
        step = 1 / self.core.fps
        self.debt = min(self.debt + dt, step * 3)  # never spiral after a stall
        while self.debt >= step:
            self.core.run()
            self.debt -= step
            if self.core.stopped:
                self.stop_game()
                self.fail("The game closed. If it never appeared, the file may be damaged.")
                return
        self.audio.write(self.core.take_audio())
        if self.core.frame:
            on_tv = self.tv and not self.tv.failed
            screen = self.tv if on_tv else self.game.view
            screen.mode = self.screen_mode
            screen.show(self.core.frame, self.core.rotation, self.core.aspect)
            self.game.view.opacity = 0 if on_tv else 1

    def check_tv(self, *_):
        """Follow a TV being plugged in, cast to, or disconnected mid-game."""
        import tv
        display = tv.find_display()
        if self.tv and (display is None or display.getDisplayId() != self.tv.display_id):
            self.close_tv()
        if display is not None and not self.tv:
            self.tv = tv.TVScreen(display)

    def close_tv(self):
        if self.tv:
            self.tv.close()
            self.tv = None
        self.game.view.opacity = 1

    def stop_game(self):
        if self.event:
            self.event.cancel()
            self.event = None
            self.audio.close()
        if self.tv_check:
            self.tv_check.cancel()
            self.tv_check = None
        self.close_tv()
        self.game.controls.release_all()
        self.game.controls.opacity = 1
        self.game.pad_held = set()
        self.game.touch_stick = self.game.pad_stick = (0.0, 0.0)
        self.pad.analog_mode(False)
        if self.core:
            self.core.close()
            self.core = None
        self.game.view.key = None
        self.sm.current = "menu"

    def on_key(self, window, key, *_):
        # arrows and Enter drive the menu, for a keyboard or TV remote;
        # 27 is Esc and the Android back button, 319 the Menu key
        if self.sm.current == "menu":
            side = self.menu.side
            if side.parent:
                if key in (273, 274):
                    side.highlight(side.index + (1 if key == 274 else -1))
                elif key in (13, 271):
                    side.close() if side.search.focus else side.choose()
                elif key == 27:
                    side.close()
                else:
                    return False
            elif key in (27, 319):
                self.menu.open_menu()
            elif key in (275, 276):
                self.menu.shelf.move(1 if key == 275 else -1)
            elif key in (13, 271):
                self.menu.shelf.play()
            else:
                return False
            return True
        if self.sm.current == "options":
            if key in (273, 274):
                self.options.move(1 if key == 274 else -1)
            elif key in (275, 276):
                self.options.change(1 if key == 275 else -1)
            elif key in (13, 271):
                self.options.activate()
            elif key == 27:
                self.options.back()
            else:
                return False
            return True
        if key == 27:
            if self.sm.current == "layout":
                self.editor.done()
            else:
                self.stop_game()
            return True
        return False

    def on_pad(self, held, new):
        if self.sm.current == "play":
            if {libretro.SELECT, libretro.START} <= held:  # View + Menu ends the game
                self.stop_game()
                return
            if new:
                self.game.controls.opacity = 0  # a tap brings them back
            self.game.set_pad(held)
            return
        self.game.pad_held = set()
        if self.options.waiting:  # choosing a button: this press is the answer
            pressed = new & set(remap.NAMES)
            if pressed:
                self.options.waiting(min(pressed))
            return
        if self.sm.current == "options":
            if libretro.UP in new:
                self.options.move(-1)
            elif libretro.DOWN in new:
                self.options.move(1)
            elif libretro.LEFT in new:
                self.options.change(-1)
            elif libretro.RIGHT in new:
                self.options.change(1)
            elif libretro.B in new:  # Xbox A
                self.options.activate()
            elif libretro.A in new:  # Xbox B
                self.options.back()
            return
        if self.sm.current != "menu":
            if libretro.A in new:  # Xbox B
                if self.sm.current == "layout":
                    self.editor.done()
                else:
                    self.sm.current = "menu"
            return
        side, shelf = self.menu.side, self.menu.shelf
        if side.parent:
            if libretro.UP in new:
                side.highlight(side.index - 1)
            elif libretro.DOWN in new:
                side.highlight(side.index + 1)
            elif libretro.B in new:  # Xbox A
                side.choose()
            elif libretro.A in new or libretro.START in new:
                side.close()
        elif libretro.START in new or libretro.X in new:  # Menu or Y
            self.menu.open_menu()
        elif libretro.LEFT in new or libretro.UP in new:
            shelf.move(-1)
        elif libretro.RIGHT in new or libretro.DOWN in new:
            shelf.move(1)
        elif libretro.L in new or libretro.R in new:
            shelf.move(-10 if libretro.L in new else 10)
        elif libretro.B in new:
            shelf.play()

    def about(self):
        label = Label(text=theme.ABOUT, halign="center", valign="middle")
        label.bind(size=lambda widget, size: setattr(widget, "text_size", size))
        Popup(title="About", content=label, size_hint=(0.8, 0.6)).open()

    def on_pause(self):
        self.close_tv()  # it comes back on the next check
        return True

    def on_stop(self):
        self.stop_game()


if __name__ == "__main__":
    CabinetApp().run()
