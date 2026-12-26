"""Cabinet: a game selection screen and touch controls around a libretro MAME core."""
import json
import os

from kivy.app import App
from kivy.clock import Clock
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
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import platform

import libretro
from touch import TouchControls


def base_dir():
    if platform == "android":
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        return activity.getExternalFilesDir(None).getAbsolutePath()
    return os.path.dirname(os.path.abspath(__file__))


def core_path():
    if platform == "android":
        return "libmame2003_plus.so"  # packaged inside the APK
    ext = {"win": "dll", "macosx": "dylib"}.get(platform, "so")
    return os.environ.get("MAME_CORE", os.path.join(base_dir(), "mame2003_plus_libretro." + ext))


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


class MenuScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        root.add_widget(Label(text="CABINET", font_size=dp(32), bold=True,
                              size_hint_y=None, height=dp(48)))
        self.search = TextInput(hint_text="Search games", multiline=False,
                                size_hint_y=None, height=dp(44))
        self.search.bind(text=lambda *_: self.refresh())
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(self.search)
        options = Button(text="OPTIONS", size_hint_x=None, width=dp(120))
        options.bind(on_release=lambda _: app.show_options())
        row.add_widget(options)
        folder = Button(text="ROM FOLDER", size_hint_x=None, width=dp(140))
        folder.bind(on_release=lambda _: app.choose_folder())
        row.add_widget(folder)
        scan = Button(text="SCAN", size_hint_x=None, width=dp(90))
        scan.bind(on_release=lambda _: self.refresh())
        row.add_widget(scan)
        leave = Button(text="EXIT", size_hint_x=None, width=dp(90))
        leave.bind(on_release=lambda _: app.stop())
        row.add_widget(leave)
        root.add_widget(row)
        self.status = Label(size_hint_y=None, height=dp(28))
        root.add_widget(self.status)
        self.grid = GridLayout(cols=4, spacing=dp(12), size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"),
                       width=lambda g, w: setattr(g, "cols", max(2, int(w // dp(180)))))
        scroll = ScrollView()
        scroll.add_widget(self.grid)
        root.add_widget(scroll)
        self.add_widget(root)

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
            files = os.listdir(roms)
        except OSError as e:
            files, error = [], e.strerror
        games = sorted((titles.get(f[:-4], f[:-4]), f[:-4])
                       for f in files if f.lower().endswith(".zip"))
        query = self.search.text.lower()
        games = [g for g in games if query in g[0].lower()]
        self.grid.clear_widgets()
        if error:
            self.status.text = f"Cannot read {roms}: {error}"
        elif games:
            self.status.text = f"Games: {len(games)} in {roms}"
        else:
            self.status.text = f"No games. Copy ROM zips to {roms}"
        self.status.text_size = (Window.width - dp(32), None)
        for title, name in games:
            tile = BoxLayout(orientation="vertical", size_hint=(None, None),
                             size=(dp(170), dp(180)))
            art = os.path.join(self.app.base, "art", name + ".png")
            if os.path.exists(art):
                tile.add_widget(Image(source=art))
            button = Button(text=title, halign="center", valign="middle",
                            background_color=(0.35, 0.2, 0.6, 1))
            button.bind(size=lambda b, s: setattr(b, "text_size", (s[0] - dp(8), None)))
            button.bind(on_release=lambda _, n=name: self.app.play(n))
            if len(tile.children):
                button.size_hint_y, button.height = None, dp(48)
            tile.add_widget(button)
            self.grid.add_widget(tile)


class FolderScreen(Screen):
    """Browse to the folder that holds the ROM zips."""
    def __init__(self, app, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        self.path = Label(size_hint_y=None, height=dp(32), shorten=True)
        self.chooser = FileChooserListView(dirselect=True, filters=[lambda folder, name: False])
        self.chooser.bind(path=self.show_choice, selection=self.show_choice)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        use = Button(text="USE THIS FOLDER")
        use.bind(on_release=lambda _: app.set_rom_dir(self.chosen()))
        cancel = Button(text="CANCEL")
        cancel.bind(on_release=lambda _: setattr(app.sm, "current", "menu"))
        row.add_widget(use)
        row.add_widget(cancel)
        hint = Label(text="Tap a folder to pick it, double-tap to open it",
                     size_hint_y=None, height=dp(24))
        for w in (self.path, hint, self.chooser, row):
            root.add_widget(w)
        self.add_widget(root)

    def open(self, path):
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
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        back = Button(text="BACK", size_hint_y=None, height=dp(48))
        back.bind(on_release=lambda _: setattr(app.sm, "current", "menu"))
        root.add_widget(back)
        self.rows = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.rows.bind(minimum_height=self.rows.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.rows)
        root.add_widget(scroll)
        self.add_widget(root)

    def fill(self, options):
        path = os.path.join(self.app.base, "options.json")
        chosen = libretro.load_chosen(path)
        self.rows.clear_widgets()
        for key, (desc, choices) in options.items():
            value = chosen.get(key, choices[0])
            row = Button(text=f"{desc}:  {value}", size_hint_y=None, height=dp(48))

            def step(button, key=key, desc=desc, choices=choices):
                current = chosen.get(key, choices[0])
                i = choices.index(current) + 1 if current in choices else 0
                chosen[key] = choices[i % len(choices)]
                button.text = f"{desc}:  {chosen[key]}"
                libretro.save_chosen(path, chosen)

            row.bind(on_release=step)
            self.rows.add_widget(row)


class PlayScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        root = FloatLayout()
        self.view = GameView()
        self.controls = TouchControls(self.set_buttons)
        back = Button(text="EXIT", size_hint=(None, None), size=(dp(80), dp(40)),
                      pos_hint={"center_x": 0.5, "top": 1}, opacity=0.7)
        back.bind(on_release=lambda _: app.stop_game())
        for w in (self.view, self.controls, back):
            root.add_widget(w)
        self.add_widget(root)
        self.app = app

    def set_buttons(self, held):
        if self.app.core:
            self.app.core.pressed = held


class CabinetApp(App):
    title = "Cabinet"
    core = None
    event = None
    tv = None
    tv_check = None

    def build(self):
        self.base = base_dir()
        self.settings = os.path.join(self.base, "settings.json")
        self.rom_dir = libretro.load_chosen(self.settings).get(
            "rom_dir", os.path.join(self.base, "roms"))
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
        self.folder = FolderScreen(self, name="folder")
        self.sm.add_widget(self.folder)
        Window.bind(on_keyboard=self.on_key)
        return self.sm

    def choose_folder(self):
        start = self.rom_dir
        if platform == "android":
            if not allow_storage():
                self.menu.status.text = "Allow file access, then press ROM FOLDER again."
                return
            if start.startswith(self.base):
                start = "/storage/emulated/0"
        self.folder.open(start if os.path.isdir(start) else os.path.expanduser("~"))
        self.sm.current = "folder"

    def set_rom_dir(self, path):
        self.rom_dir = path
        libretro.save_chosen(self.settings, {"rom_dir": path})
        self.sm.current = "menu"
        self.menu.refresh()

    def core_dirs(self):
        return os.path.join(self.base, "system"), os.path.join(self.base, "saves")

    def show_options(self):
        try:
            self.options.fill(libretro.read_options(core_path(), *self.core_dirs()))
        except OSError as e:
            self.menu.status.text = f"Could not load the MAME core: {e}"
            return
        self.sm.current = "options"

    def play(self, name):
        try:
            chosen = libretro.load_chosen(os.path.join(self.base, "options.json"))
            self.core = libretro.Core(core_path(), *self.core_dirs(), chosen)
            ok = self.core.load(os.path.join(self.rom_dir, name + ".zip"))
        except OSError as e:
            self.menu.status.text = f"Could not load the MAME core: {e}"
            return
        if not ok:
            self.stop_game()
            self.menu.status.text = f"{name} would not load. Check the ROM set version."
            return
        self.screen_mode = chosen.get(libretro.SCREEN_KEY, libretro.SCREEN_SIZES[0])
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
        if self.core:
            self.core.close()
            self.core = None
        self.game.view.key = None
        self.sm.current = "menu"

    def on_key(self, window, key, *_):
        if key == 27 and self.sm.current != "menu":  # Android back button
            self.stop_game()
            return True
        return False

    def on_pause(self):
        self.close_tv()  # it comes back on the next check
        return True

    def on_stop(self):
        self.stop_game()


if __name__ == "__main__":
    CabinetApp().run()
