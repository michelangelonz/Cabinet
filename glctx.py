"""An off-screen OpenGL context for cores that draw with the graphics chip (PPSSPP).

The core draws into a framebuffer of our own and the finished picture is read
back as bytes, so it reaches the screen the same way a MAME frame does.
Android uses EGL; desktop borrows a hidden SDL window from pygame, which gives the
WGL or GLX context that PPSSPP's desktop build expects.
"""
import ctypes as C
import glob
import os
import sys

HW_OPENGL, HW_GLES3 = 1, 4
GLES = "ANDROID_ARGUMENT" in os.environ or "ANDROID_ROOT" in os.environ

FRAMEBUFFER, RENDERBUFFER, COLOR0, DEPTH_STENCIL = 0x8D40, 0x8D41, 0x8CE0, 0x821A
RGBA8, DEPTH24_STENCIL8, RGBA, UBYTE = 0x8058, 0x88F0, 0x1908, 0x1401
PIXEL_PACK_BUFFER, PACK_ALIGNMENT, PACK_ROW_LENGTH = 0x88EB, 0x0D05, 0x0D02


class _EGL:
    def __init__(self):
        egl = self.lib = C.CDLL("libEGL.so")
        P, I = C.c_void_p, C.c_int
        for name, res, args in (
                ("eglGetDisplay", P, [P]), ("eglInitialize", I, [P, P, P]),
                ("eglBindAPI", I, [C.c_uint]), ("eglChooseConfig", I, [P, P, P, I, P]),
                ("eglCreateContext", P, [P, P, P, P]), ("eglCreatePbufferSurface", P, [P, P, P]),
                ("eglMakeCurrent", I, [P, P, P, P]), ("eglGetCurrentContext", P, []),
                ("eglGetCurrentDisplay", P, []), ("eglGetCurrentSurface", P, [I]),
                ("eglDestroyContext", I, [P, P]), ("eglDestroySurface", I, [P, P]),
                ("eglGetProcAddress", P, [C.c_char_p])):
            f = getattr(egl, name)
            f.restype, f.argtypes = res, args
        self.display = egl.eglGetDisplay(None)
        if not self.display or not egl.eglInitialize(self.display, None, None):
            raise OSError("no EGL display")
        egl.eglBindAPI(0x30A0)  # OpenGL ES

        def ints(*values):
            return (I * (len(values) + 1))(*values, 0x3038)  # EGL_NONE ends the list

        config, count = P(), I()
        # pbuffer surface, ES3, 8 bits each of red, green, blue, alpha
        want = ints(0x3033, 1, 0x3040, 0x40,
                    0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8)
        if not egl.eglChooseConfig(self.display, want, C.byref(config), 1, C.byref(count)) \
                or not count.value:
            raise OSError("no suitable EGL config")
        self.context = egl.eglCreateContext(self.display, config, None,
                                            ints(0x3098, 3))
        self.surface = egl.eglCreatePbufferSurface(self.display, config, ints(0x3057, 8, 0x3056, 8))
        if not self.context or not self.surface:
            raise OSError("could not create an OpenGL context")
        self.library = C.CDLL("libGLESv3.so")

    def enter(self):
        egl = self.lib
        previous = (egl.eglGetCurrentDisplay(), egl.eglGetCurrentSurface(0x3059),
                    egl.eglGetCurrentSurface(0x305A), egl.eglGetCurrentContext())
        egl.eglMakeCurrent(self.display, self.surface, self.surface, self.context)
        return previous

    def leave(self, previous):
        display, draw, read, context = previous
        # give the app its own context back (or none)
        self.lib.eglMakeCurrent(display or self.display, draw, read, context)

    def address(self, name):
        found = self.lib.eglGetProcAddress(name)
        if not found:
            try:
                found = C.cast(getattr(self.library, name.decode()), C.c_void_p).value
            except AttributeError:
                pass
        return found

    def close(self):
        self.lib.eglDestroySurface(self.display, self.surface)
        self.lib.eglDestroyContext(self.display, self.context)


class _SDL:
    """Desktop: a hidden pygame window owns the context."""
    def __init__(self):
        import pygame
        pygame.display.init()
        pygame.display.set_mode((16, 16), pygame.OPENGL | pygame.HIDDEN)
        self.pygame = pygame
        folder = os.path.dirname(pygame.__file__)
        bundled = (glob.glob(os.path.join(folder, "SDL2.dll"))
                   + glob.glob(os.path.join(folder + ".libs", "libSDL2-2*.so*")))
        sdl = C.CDLL(bundled[0] if bundled else "libSDL2-2.0.so.0")
        self.get = sdl.SDL_GL_GetProcAddress
        self.get.restype, self.get.argtypes = C.c_void_p, [C.c_char_p]

    def enter(self):
        return None  # wx draws without OpenGL, so ours stays current

    def leave(self, previous):
        pass

    def address(self, name):
        return self.get(name)

    def close(self):
        pass  # pygame's event loop, used for the controller, needs the display


class Context:
    kind = HW_GLES3 if GLES else HW_OPENGL

    def __init__(self):
        self.platform = _EGL() if GLES else _SDL()
        self.fbo, self.buffers, self._previous = C.c_uint(0), None, []

    def address(self, name):
        return self.platform.address(name)

    def __enter__(self):
        self._previous.append(self.platform.enter())

    def __exit__(self, *_):
        self.platform.leave(self._previous.pop())

    def _gl(self, name, *types):
        address = self.address(name.encode())
        if not address:
            raise OSError("OpenGL lacks " + name)
        proto = C.WINFUNCTYPE if sys.platform == "win32" else C.CFUNCTYPE
        return proto(None, *types)(address)

    def make_target(self, width, height):
        """The framebuffer the core draws into. Call with the context entered."""
        U, I, P = C.c_uint, C.c_int, C.c_void_p
        self.buffers = (U * 2)()
        self._gl("glGenFramebuffers", I, P)(1, C.byref(self.fbo))
        self._gl("glGenRenderbuffers", I, P)(2, self.buffers)
        bind = self._gl("glBindRenderbuffer", U, U)
        store = self._gl("glRenderbufferStorage", U, U, I, I)
        self._gl("glBindFramebuffer", U, U)(FRAMEBUFFER, self.fbo.value)
        attach = self._gl("glFramebufferRenderbuffer", U, U, U, U)
        for buffer, form, at in zip(self.buffers, (RGBA8, DEPTH24_STENCIL8),
                                    (COLOR0, DEPTH_STENCIL)):
            bind(RENDERBUFFER, buffer)
            store(RENDERBUFFER, form, width, height)
            attach(FRAMEBUFFER, at, RENDERBUFFER, buffer)
        self._bind = self._gl("glBindFramebuffer", U, U)
        self._unpack = self._gl("glBindBuffer", U, U)
        self._pixelstore = self._gl("glPixelStorei", U, I)
        self._read = self._gl("glReadPixels", I, I, I, I, U, U, P)

    def read(self, width, height):
        """The picture as top-down RGBA bytes."""
        self._bind(FRAMEBUFFER, self.fbo.value)
        self._unpack(PIXEL_PACK_BUFFER, 0)
        self._pixelstore(PACK_ALIGNMENT, 4)
        self._pixelstore(PACK_ROW_LENGTH, 0)
        row = width * 4
        pixels = C.create_string_buffer(row * height)
        self._read(0, 0, width, height, RGBA, UBYTE, pixels)
        raw = pixels.raw
        flipped = bytearray(b"".join(raw[y * row:(y + 1) * row]
                                     for y in range(height - 1, -1, -1)))
        flipped[3::4] = b"\xff" * (width * height)  # the core leaves alpha as it likes
        return bytes(flipped)

    def close(self):
        self.platform.close()
