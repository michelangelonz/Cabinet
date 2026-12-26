"""Fetch newer latest-MAME and PPSSPP engines from libretro, inside the app.

Each download is kept under a new name and a small pointer file says which to use,
so an engine already loaded is never overwritten and going back is just as easy.
"""
import ctypes
import os
import threading
import time
import zipfile

import artfetch

NAMES = {"mame": "Latest MAME", "ppsspp": "PPSSPP"}  # core file stem: what to call it
BUILDBOT = "https://buildbot.libretro.com/"
PPSSPP_ASSETS = BUILDBOT + "assets/system/PPSSPP.zip"
EXT = {"android": "so", "linux": "so", "win": "dll"}


def url(name, system):
    """Where libretro publishes this core; system is android, win or linux."""
    if system == "android":
        return f"{BUILDBOT}nightly/android/latest/arm64-v8a/{name}_libretro_android.so.zip"
    place = "windows" if system == "win" else "linux"
    return f"{BUILDBOT}nightly/{place}/x86_64/latest/{name}_libretro.{EXT[system]}.zip"


def current(folder, name):
    """The downloaded engine in use, or None for the one that came with Cabinet."""
    try:
        with open(os.path.join(folder, name + ".txt"), encoding="utf-8") as f:
            path = os.path.join(folder, f.read().strip())
    except OSError:
        return None
    return path if os.path.isfile(path) else None


def describe(folder, name):
    path = current(folder, name)
    if not path:
        return "built-in"
    return time.strftime("updated %d %b %Y", time.localtime(os.path.getmtime(path)))


def tidy(folder, name, keep=None):
    for file in os.listdir(folder):
        if file.startswith(name + "-") and file != keep:
            try:
                os.remove(os.path.join(folder, file))
            except OSError:  # Windows holds on to an engine that has been played
                pass


def restore(folder):
    """Go back to the engines that came with Cabinet."""
    for name in NAMES:
        pointer = os.path.join(folder, name + ".txt")
        if os.path.exists(pointer):
            os.remove(pointer)
            tidy(folder, name)


def check(path):
    """Raise unless this file loads and is a libretro core."""
    if ctypes.CDLL(path).retro_api_version() != 1:
        raise ValueError("this is not an engine Cabinet can use")


def install(name, folder, system_dir, system, report):
    os.makedirs(folder, exist_ok=True)
    archive = os.path.join(folder, "download.zip")
    file = f"{name}-{time.strftime('%Y%m%d%H%M%S')}.{EXT[system]}"
    path = os.path.join(folder, file)
    try:
        report(f"Downloading {NAMES[name]}")
        artfetch.download(url(name, system), archive)
        report(f"Unpacking {NAMES[name]}")
        with zipfile.ZipFile(archive) as z:
            member = next(m for m in z.namelist() if m.endswith("." + EXT[system]))
            with open(path, "wb") as out, z.open(member) as core:
                while block := core.read(1 << 20):
                    out.write(block)
        check(path)
        if name == "ppsspp":  # its fonts and data move with it
            artfetch.download(PPSSPP_ASSETS, archive)
            with zipfile.ZipFile(archive) as z:
                z.extractall(system_dir)
        pointer = os.path.join(folder, name + ".txt")
        with open(pointer + ".part", "w", encoding="utf-8") as f:
            f.write(file)
        os.replace(pointer + ".part", pointer)
        tidy(folder, name, keep=file)
    except Exception:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
        raise
    finally:
        if os.path.exists(archive):
            os.remove(archive)


class Updater:
    """One download at a time; report is called from its thread."""
    def __init__(self, folder, system_dir, system, report):
        self.folder, self.system_dir = folder, system_dir
        self.system, self.report = system, report
        self.busy = False

    def choices(self):
        return [f"Update {title}  ({describe(self.folder, name)})"
                for name, title in NAMES.items()] + ["Use the built-in engines"]

    def choose(self, index):
        if self.busy:
            self.report("An update is already running")
        elif index == len(NAMES):
            if os.path.isdir(self.folder):
                restore(self.folder)
            self.report("Using the built-in engines")
        else:
            self.busy = True
            threading.Thread(target=self.work, args=(list(NAMES)[index],), daemon=True).start()

    def work(self, name):
        try:
            install(name, self.folder, self.system_dir, self.system, self.report)
            self.report(f"{NAMES[name]} updated")
        except Exception as e:  # no network or a bad download: the old engine stays
            self.report(f"{NAMES[name]} not updated: {e}")
        finally:
            self.busy = False
