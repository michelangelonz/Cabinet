"""Minimal libretro host (ctypes), enough to run the MAME and PPSSPP cores."""
import ctypes as C
import json
import os
from array import array

PIX_1555, PIX_8888, PIX_565 = 0, 1, 2
# joypad button ids
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A, X, L, R, L2, R2, L3, R3 = range(16)

import remap  # noqa: E402  (it needs the ids above)


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p),
                ("size", C.c_size_t), ("meta", C.c_char_p)]


class Geometry(C.Structure):
    _fields_ = [("base_width", C.c_uint), ("base_height", C.c_uint),
                ("max_width", C.c_uint), ("max_height", C.c_uint),
                ("aspect_ratio", C.c_float)]


class Timing(C.Structure):
    _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]


class AVInfo(C.Structure):
    _fields_ = [("geometry", Geometry), ("timing", Timing)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_void_p)]


ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
STATE = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
# printf-style in C; the two fixed arguments are enough to receive it
LOG = C.CFUNCTYPE(None, C.c_int, C.c_char_p)



VOIDFN = C.CFUNCTYPE(None)
FBO = C.CFUNCTYPE(C.c_size_t)
PROC = C.CFUNCTYPE(C.c_void_p, C.c_char_p)


class HWRender(C.Structure):
    _fields_ = [("context_type", C.c_int), ("context_reset", C.c_void_p),
                ("get_current_framebuffer", C.c_void_p), ("get_proc_address", C.c_void_p),
                ("depth", C.c_bool), ("stencil", C.c_bool), ("bottom_left_origin", C.c_bool),
                ("version_major", C.c_uint), ("version_minor", C.c_uint),
                ("cache_context", C.c_bool), ("context_destroy", C.c_void_p),
                ("debug_context", C.c_bool)]


HW_FRAME = C.c_void_p(-1).value  # video data: "the picture is in the framebuffer"

_tables = {}


def _rgba_table(fmt):
    """Lookup from a 16-bit pixel to a packed RGBA value."""
    if fmt not in _tables:
        green_bits = 6 if fmt == PIX_565 else 5
        green_max = (1 << green_bits) - 1
        _tables[fmt] = array("I", (
            ((v >> (5 + green_bits)) & 31) * 255 // 31
            | (((v >> 5) & green_max) * 255 // green_max) << 8
            | ((v & 31) * 255 // 31) << 16
            | 0xFF000000 for v in range(65536)))
    return _tables[fmt]


class Core:
    def __init__(self, core_path, system_dir, save_dir, chosen=None,
                 option_list="core_options.json"):
        self.option_list = option_list
        self.gl = None             # off-screen OpenGL, for cores that ask
        self._reset = self._destroy = None
        self.analog = (0.0, 0.0)   # left stick, -1 to 1, down and right positive
        self.analog_right = (0.0, 0.0)
        self.mapping = {}  # see remap.py
        self.stopped = False       # the core asked to be closed
        self.chosen = chosen or {}  # option key -> value picked by the user
        self.options = {}          # key -> (description, choices)
        self.lib = C.CDLL(core_path)
        self._sysdir = C.create_string_buffer(system_dir.encode())
        self._savedir = C.create_string_buffer(save_dir.encode())
        self._vars = {}
        self.pixfmt = PIX_1555
        self.rotation = 0          # quarter turns, counter-clockwise
        self.pressed = set()       # buttons held by player 1
        self.frame = None          # (RGBA bytes, width, height)
        self.audio = bytearray()   # interleaved 16-bit stereo
        self.loaded = False
        self.fps, self.sample_rate, self.aspect = 60.0, 48000, 4 / 3

        self.log = []              # the core's error messages, unformatted
        self._log = LOG(self._on_log)
        # keep references so the callbacks are not garbage collected
        self._cbs = (ENV(self._env), VIDEO(self._video), SAMPLE(self._sample),
                     BATCH(self._batch), POLL(lambda: None), STATE(self._state))
        names = ("environment", "video_refresh", "audio_sample",
                 "audio_sample_batch", "input_poll", "input_state")
        self.lib.retro_set_environment(self._cbs[0])
        self.lib.retro_init()
        for name, cb in zip(names[1:], self._cbs[1:]):
            getattr(self.lib, "retro_set_" + name)(cb)
        self.lib.retro_load_game.restype = C.c_bool

    def load(self, rom_path):
        self._rom = rom_path.encode()
        info = GameInfo(self._rom, None, 0, None)
        if not self.lib.retro_load_game(C.byref(info)):
            return False
        av = AVInfo()
        self.lib.retro_get_system_av_info(C.byref(av))
        g = av.geometry
        self.fps = av.timing.fps or 60.0
        self.sample_rate = int(av.timing.sample_rate) or 48000
        self.aspect = g.aspect_ratio if g.aspect_ratio > 0 else g.base_width / g.base_height
        self.loaded = True
        if self.gl:
            with self.gl:
                self.gl.make_target(max(g.max_width, g.base_width),
                                    max(g.max_height, g.base_height))
                self._reset()
        # the core only lists its settings once a game loads, so keep them
        save_chosen(os.path.join(self._savedir.value.decode(), self.option_list), self.options)
        return True

    def run(self):
        if self.gl:
            with self.gl:
                self.lib.retro_run()
        else:
            self.lib.retro_run()

    def reset(self):
        self.lib.retro_reset()

    def close(self):
        if self.gl:
            with self.gl:
                self._unload()
            self.gl.close()
            self.gl = None
        else:
            self._unload()

    def _unload(self):
        if self.loaded:
            if self.gl and self._destroy:
                self._destroy()
            self.lib.retro_unload_game()
            self.loaded = False
        self.lib.retro_deinit()

    def take_audio(self):
        data, self.audio = bytes(self.audio), bytearray()
        return data

    # ---- callbacks -------------------------------------------------
    def _env(self, cmd, data):
        if cmd == 1:    # SET_ROTATION
            self.rotation = C.cast(data, C.POINTER(C.c_uint))[0] % 4
        elif cmd == 3:  # GET_CAN_DUPE
            C.cast(data, C.POINTER(C.c_bool))[0] = True
        elif cmd in (9, 31):  # system / save directory
            buf = self._sysdir if cmd == 9 else self._savedir
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.addressof(buf)
        elif cmd == 10:  # SET_PIXEL_FORMAT
            self.pixfmt = C.cast(data, C.POINTER(C.c_uint))[0]
        elif cmd == 16:  # SET_VARIABLES: remember each default
            items = C.cast(data, C.POINTER(Variable))
            i = 0
            while items[i].key:
                key = items[i].key.decode()
                text = C.string_at(items[i].value).decode(errors="replace")
                desc, _, spec = text.partition("; ")
                choices = spec.split("|")
                value = self.chosen.get(key)
                if value not in choices:
                    value = choices[0]
                self.options[key] = (desc, choices)
                self._vars[items[i].key] = C.create_string_buffer(value.encode())
                i += 1
        elif cmd == 15:  # GET_VARIABLE
            var = C.cast(data, C.POINTER(Variable))[0]
            if var.key not in self._vars:
                return False
            var.value = C.addressof(self._vars[var.key])
        elif cmd == 17:  # GET_VARIABLE_UPDATE
            C.cast(data, C.POINTER(C.c_bool))[0] = False
        elif cmd == 27:  # GET_LOG_INTERFACE: MAME 2003-Plus calls it unchecked
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(self._log, C.c_void_p)
        elif cmd == 56:  # GET_PREFERRED_HW_RENDER
            import glctx
            C.cast(data, C.POINTER(C.c_uint))[0] = glctx.Context.kind
        elif cmd == 14:  # SET_HW_RENDER
            return self._start_gl(C.cast(data, C.POINTER(HWRender))[0])
        elif cmd == 7:   # SHUTDOWN: the game could not start, or has quit
            self.stopped = True
        elif cmd == 32:  # SET_SYSTEM_AV_INFO: latest MAME changes size and speed
            av = C.cast(data, C.POINTER(AVInfo))[0]
            self.fps = av.timing.fps or self.fps
            if av.geometry.aspect_ratio > 0:
                self.aspect = av.geometry.aspect_ratio
        elif cmd == 37:  # SET_GEOMETRY
            g = C.cast(data, C.POINTER(Geometry))[0]
            if g.aspect_ratio > 0:
                self.aspect = g.aspect_ratio
        else:
            return False
        return True

    def _start_gl(self, hw):
        import glctx
        if hw.context_type not in (1, 2, 3, 4, 5):  # OpenGL only, not Vulkan or Direct3D
            return False
        try:
            self.gl = self.gl or glctx.Context()
        except (OSError, ImportError) as e:  # the core falls back to software
            self.log.append(f"OpenGL unavailable: {e}")
            return False
        self._reset = VOIDFN(hw.context_reset)
        self._destroy = VOIDFN(hw.context_destroy) if hw.context_destroy else None
        self._fbo_cb = FBO(lambda: self.gl.fbo.value)
        self._proc_cb = PROC(self.gl.address)
        hw.get_current_framebuffer = C.cast(self._fbo_cb, C.c_void_p)
        hw.get_proc_address = C.cast(self._proc_cb, C.c_void_p)
        return True

    def _on_log(self, level, text):
        if level >= 3 and text:  # 3 = error
            self.log.append(text.decode(errors="replace").strip())

    def _video(self, data, width, height, pitch):
        if not data:  # duplicated frame
            return
        if data == HW_FRAME:
            self.frame = (self.gl.read(width, height), width, height)
            return
        row = width * (4 if self.pixfmt == PIX_8888 else 2)
        raw = C.string_at(data, pitch * (height - 1) + row)
        if pitch != row:
            raw = b"".join(raw[y * pitch:y * pitch + row] for y in range(height))
        if self.pixfmt == PIX_8888:   # BGRX -> RGBA
            px = bytearray(raw)
            px[0::4], px[2::4] = raw[2::4], raw[0::4]
            px[3::4] = b"\xff" * (width * height)
            raw = bytes(px)
        else:
            raw = array("I", map(_rgba_table(self.pixfmt).__getitem__, array("H", raw))).tobytes()
        self.frame = (raw, width, height)  # always RGBA

    def _sample(self, left, right):
        self.audio += array("h", (left, right)).tobytes()

    def _batch(self, data, frames):
        self.audio += C.string_at(data, frames * 4)
        return frames

    def _state(self, port, device, index, ident):
        if port == 0 and device & 0xFF == 5:  # analog
            stick = {0: self.analog, 1: self.analog_right}.get(index)
            return int(stick[ident] * 32767) if stick and ident < 2 else 0
        return int(port == 0 and device & 0xFF == 1
                   and ident in remap.apply(self.pressed, self.mapping))


OPTION_LIST = "core_options.json"
PSP_OPTION_LIST = "psp_options.json"
SCREEN_KEY = "cabinet_screen"
PSP_SCREEN_KEY = "cabinet_psp_screen"
SCREEN_SIZES = ["Original shape", "A bit wider", "Stretch to fill"]
ENGINE_KEY = "cabinet_engine"
ENGINES = ["MAME 2003-Plus", "Latest MAME"]
NEW_OPTION_LIST = "mame_latest_options.json"
# latest MAME looks games up in software lists unless told not to, which
# stops single-game zips such as Game & Watch from loading
NEW_DEFAULTS = {"mame_softlists_enable": "disabled", "mame_softlists_auto_media": "disabled"}


def latest_mame(chosen):
    return chosen.get(ENGINE_KEY) == ENGINES[1]


def mame_settings(chosen, latest):
    """(option list file, values) for the MAME engine in use."""
    if latest:
        return NEW_OPTION_LIST, {**NEW_DEFAULTS, **chosen}
    return OPTION_LIST, chosen


def fit(width, height, aspect, mode):
    """Size of the picture inside a width x height screen."""
    if mode == "Stretch to fill":
        return width, height
    w, h = width, width / aspect
    if h > height:
        w, h = height * aspect, height
    if mode == "A bit wider":  # stretch only the short side, by up to 20%
        w, h = min(width, w * 1.2), min(height, h * 1.2)
    return int(w), int(h)


# settings Cabinet leaves out: ones it cannot honour (graphics backend, VR, moved
# folders), per-game clock speeds, and network addresses entered digit by digit
HIDDEN = ("ppsspp_backend", "ppsspp_vr_mode", "core_sys_subfolder", "core_save_subfolder",
          "_cpu_clock_scale", "change_mac_address", "pro_ad_hoc_server_address")


def read_options(bundle_dir, save_dir, is_psp, latest=False):
    """One engine's settings screen: screen size, then everything the engine offers.

    The list shipped with Cabinet is there from the start; the one saved when a
    game last loaded takes over from it.
    """
    if is_psp:
        shipped, saved = "psp_settings.json", PSP_OPTION_LIST
    elif latest:
        shipped, saved = "mame_latest_settings.json", NEW_OPTION_LIST
    else:
        shipped, saved = "mame_settings.json", OPTION_LIST
    core = load_chosen(os.path.join(bundle_dir, shipped))
    core.update(load_chosen(os.path.join(save_dir, saved)))
    if latest and not is_psp:  # show Cabinet's defaults first, as the ones in use
        for key, value in NEW_DEFAULTS.items():
            if key in core:
                desc, choices = core[key]
                core[key] = (desc, [value] + [c for c in choices if c != value])
    options = {} if is_psp else {ENGINE_KEY: ("MAME engine", ENGINES)}
    options[PSP_SCREEN_KEY if is_psp else SCREEN_KEY] = ("Screen size", SCREEN_SIZES)
    options.update((k, v) for k, v in core.items() if not any(word in k for word in HIDDEN))
    return options


def load_chosen(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_chosen(path, chosen):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(chosen, f, indent=1)
