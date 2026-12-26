"""Bluetooth and USB controllers on Android, through Kivy's SDL2 joystick events."""
import ctypes

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.utils import platform

import libretro as lr

# SDL's button numbers for a pad on Android
BUTTONS = {0: lr.B, 1: lr.A, 2: lr.Y, 3: lr.X, 4: lr.SELECT, 6: lr.START,
           9: lr.L, 10: lr.R, 11: lr.UP, 12: lr.DOWN, 13: lr.LEFT, 14: lr.RIGHT}
PUSH = 16000  # how far a stick moves before it counts


class Gamepad:
    """on_change(held, newly_pressed) is called whenever the pad changes."""
    def __init__(self, on_change):
        self.on_change = on_change
        self.parts = {}  # source (button, stick axis, d-pad) -> set of ids
        self.held = set()
        self.opened = set()
        Window.bind(on_joy_button_down=self.down, on_joy_button_up=self.up,
                    on_joy_axis=self.axis, on_joy_hat=self.hat)
        self.sdl = None
        if platform == "android":
            # Kivy only opens pads present at launch; look for later ones too
            try:
                self.sdl = ctypes.CDLL("libSDL2.so")
                Clock.schedule_interval(self.scan, 2)
            except OSError:
                pass

    def scan(self, *_):
        present = set()
        for i in range(self.sdl.SDL_NumJoysticks()):
            ident = self.sdl.SDL_JoystickGetDeviceInstanceID(i)
            present.add(ident)
            if ident not in self.opened:
                self.sdl.SDL_JoystickOpen(i)
        if self.opened - present and self.parts:  # unplugged while held
            self.parts.clear()
            self.update()
        self.opened = present

    def set(self, source, ids):
        if ids:
            self.parts[source] = ids
        else:
            self.parts.pop(source, None)
        self.update()

    def update(self):
        held = set().union(*self.parts.values()) if self.parts else set()
        if held != self.held:
            new, self.held = held - self.held, held
            self.on_change(held, new)

    def down(self, window, stick, button):
        if button in BUTTONS:
            self.set((stick, "button", button), {BUTTONS[button]})

    def up(self, window, stick, button):
        self.set((stick, "button", button), set())

    def axis(self, window, stick, axis, value):
        if axis in (0, 1):  # left stick
            low, high = (lr.LEFT, lr.RIGHT) if axis == 0 else (lr.UP, lr.DOWN)
            ids = {low} if value < -PUSH else {high} if value > PUSH else set()
            self.set((stick, "axis", axis), ids)

    def hat(self, window, stick, hat, value):
        x, y = value
        ids = set()
        if x:
            ids.add(lr.RIGHT if x > 0 else lr.LEFT)
        if y:
            ids.add(lr.UP if y > 0 else lr.DOWN)
        self.set((stick, "hat", hat), ids)
