"""Android second screen: the game on a TV (HDMI or cast), controls on the phone."""
import time

from android.runnable import run_on_ui_thread
from jnius import autoclass, cast

import libretro

activity = autoclass("org.kivy.android.PythonActivity").mActivity
Presentation = autoclass("android.app.Presentation")
FrameLayout = autoclass("android.widget.FrameLayout")
Params = autoclass("android.widget.FrameLayout$LayoutParams")
ImageView = autoclass("android.widget.ImageView")
ScaleType = autoclass("android.widget.ImageView$ScaleType")
Bitmap = autoclass("android.graphics.Bitmap")
Config = autoclass("android.graphics.Bitmap$Config")
Matrix = autoclass("android.graphics.Matrix")
ByteBuffer = autoclass("java.nio.ByteBuffer")
DisplayMetrics = autoclass("android.util.DisplayMetrics")

BLACK, CENTER = -16777216, 17


def find_display():
    """The first screen Android offers for presentations, or None."""
    manager = cast("android.hardware.display.DisplayManager",
                   activity.getSystemService("display"))
    displays = manager.getDisplays("android.hardware.display.category.PRESENTATION")
    return displays[0] if displays else None


class TVScreen:
    def __init__(self, display):
        self.display_id = display.getDisplayId()
        self.window = self.image = None
        self.closed = self.failed = self.busy = False
        self.size = None
        self.sent = 0.0
        self.mode = "Original shape"
        self._open(display)

    @run_on_ui_thread
    def _open(self, display):
        if self.closed:
            return
        try:
            metrics = DisplayMetrics()
            display.getRealMetrics(metrics)
            self.width, self.height = metrics.widthPixels, metrics.heightPixels
            self.window = Presentation(activity, display)
            layout = FrameLayout(self.window.getContext())
            layout.setBackgroundColor(BLACK)
            self.image = ImageView(self.window.getContext())
            self.image.setScaleType(ScaleType.FIT_XY)
            layout.addView(self.image, Params(self.width, self.height, CENTER))
            self.window.setContentView(layout)
            self.window.show()
        except Exception as error:  # the screen went away or refused us
            print("TV screen failed:", error)
            self.failed = True

    def show(self, frame, rotation, aspect):
        if self.busy or self.failed or not self.image:
            return  # skip a frame rather than queue them up
        # copying a frame to Java shares the thread that reads the controls,
        # so send the TV 30 a second and leave the rest of the time for input
        now = time.monotonic()
        if now - self.sent < 0.030:
            return
        self.sent = now
        data, w, h = frame
        bitmap = Bitmap.createBitmap(w, h, Config.ARGB_8888)  # bytes are RGBA
        bitmap.copyPixelsFromBuffer(ByteBuffer.wrap(data))
        if rotation:
            matrix = Matrix()
            matrix.postRotate(-90 * rotation)  # Android turns clockwise
            bitmap = Bitmap.createBitmap(bitmap, 0, 0, w, h, matrix, False)
        self.busy = True
        self._draw(bitmap, aspect)

    @run_on_ui_thread
    def _draw(self, bitmap, aspect):
        try:
            if self.closed:
                return
            width, height = libretro.fit(self.width, self.height, aspect, self.mode)
            if (width, height) != self.size:
                self.size = (width, height)
                self.image.setLayoutParams(Params(width, height, CENTER))
            self.image.setImageBitmap(bitmap)
            self.image.getDrawable().setFilterBitmap(False)  # sharp pixels
        finally:
            self.busy = False

    @run_on_ui_thread
    def close(self):
        self.closed = True
        if self.window:
            self.window.dismiss()
            self.window = None
