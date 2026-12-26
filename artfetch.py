"""Fetch missing cover pictures from the LaunchBox Games Database, in the background.

LaunchBox has no search service: it publishes the whole database as one zip. It is
fetched once, boiled down to a small index, and pictures are then fetched singly.
"""
import json
import os
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import covers
import games

METADATA_URL = "https://gamesdb.launchbox-app.com/Metadata.zip"
IMAGE_URL = "https://images.launchbox-app.com/"
PLATFORMS = {"Arcade": "arcade", "Sony PSP": "psp", "Nintendo Game & Watch": "gnw"}
# best kind of picture first
TYPES = ("Box - Front", "Advertisement Flyer - Front", "Box - Front - Reconstructed",
         "Fanart - Box - Front", "Arcade - Marquee", "Screenshot - Game Title",
         "Screenshot - Gameplay")
REGIONS = ("", "World", "North America", "United States", "Europe")
MONTH = 30 * 24 * 3600


def plain(name):
    """A title as compared: no (region), punctuation, case or trailing article."""
    name = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name).lower().replace("&", " and ")
    name = re.sub(r",\s*(the|an|a)\b", " ", name)
    name = re.sub(r"\b(the|an|a)\b", " ", name)
    return re.sub(r"[^a-z0-9]", "", name)


def records(archive, member, tags):
    """(tag, {child: text}) for each wanted record, without holding the file."""
    with archive.open(member) as stream:
        parse = ET.iterparse(stream, events=("start", "end"))
        root, depth = next(parse)[1], 0
        for event, element in parse:
            if event == "start":
                depth += 1
                continue
            depth -= 1
            if depth == 0:
                if element.tag in tags:
                    yield element.tag, {c.tag: (c.text or "") for c in element}
                root.clear()


def build_index(zip_path):
    ids, names, pictures = {}, {}, {}
    with zipfile.ZipFile(zip_path) as archive:
        for tag, r in records(archive, "Metadata.xml",
                              ("Game", "GameAlternateName", "GameImage")):
            key = r.get("DatabaseID")
            if tag == "Game":
                system = PLATFORMS.get(r.get("Platform"))
                if system:
                    ids[key] = system
                    names[system, plain(r.get("Name", ""))] = key
            elif tag == "GameAlternateName":
                names.setdefault((None, key, plain(r.get("AlternateName", ""))), key)
            elif r.get("Type") in TYPES and r.get("FileName"):
                region = r.get("Region", "")
                rank = (TYPES.index(r["Type"]),
                        REGIONS.index(region) if region in REGIONS else len(REGIONS))
                if key not in pictures or rank < pictures[key][0]:
                    pictures[key] = (rank, r["FileName"])
        for alias in [k for k in names if k[0] is None]:
            key = names.pop(alias)
            if key in ids:
                names.setdefault((ids[key], alias[2]), key)
        roms = {}
        if "Mame.xml" in archive.namelist():
            for _, r in records(archive, "Mame.xml", ("MameFile",)):
                if r.get("FileName") and r.get("Name"):
                    roms[r["FileName"].lower()] = plain(r["Name"])
    index = {system: {} for system in PLATFORMS.values()}
    for (system, name), key in names.items():
        if name and key in pictures:
            index[system][name] = pictures[key][1]
    index["roms"] = roms
    return index


def lookup(index, game, title):
    """The picture's file name for a game file, or None."""
    stem = games.stem(game)
    wanted = [plain(title), plain(stem)]
    if games.is_psp(game):
        systems = ("psp",)
    else:
        systems = ("arcade", "gnw")
        rom = index["roms"].get(stem.lower())
        if rom:
            wanted.insert(0, rom)
    for name in wanted:
        for system in systems:
            if name in index[system]:
                return index[system][name]
    return None


def download(url, path):
    """Fetch url to path, leaving nothing half-written behind."""
    context = None
    try:
        import ssl
        import certifi  # Android has no certificate list Python can read
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    request = urllib.request.Request(url, headers={"User-Agent": "Cabinet"})
    with urllib.request.urlopen(request, timeout=60, context=context) as reply:
        with open(path + ".part", "wb") as out:
            shutil.copyfileobj(reply, out)
    os.replace(path + ".part", path)


def load_index(base, report):
    path = os.path.join(base, "launchbox_index.json")
    old = None
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        if time.time() - os.path.getmtime(path) < MONTH:
            return old
    except (OSError, ValueError):
        pass
    archive = os.path.join(base, "launchbox.zip")
    try:
        report("Getting the artwork list (about 110 MB)")
        download(METADATA_URL, archive)
        report("Reading the artwork list")
        index = build_index(archive)
    except Exception:
        if old:
            return old
        raise
    finally:
        for leftover in (archive, archive + ".part"):
            if os.path.exists(leftover):
                os.remove(leftover)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(index, f)
    return index


class Fetcher:
    """One background worker. found and report are called from its thread."""
    def __init__(self, base, found, report):
        self.base, self.found, self.report = base, found, report
        self.folder = os.path.join(base, "covers")
        self.waiting, self.tried = [], set()
        self.lock = threading.Lock()
        self.busy = False

    def want(self, library, folders):
        """Queue the (title, file) games that have no picture yet."""
        with self.lock:
            for title, game in library:
                if game not in self.tried and not covers.find(game, folders + [self.folder]):
                    self.tried.add(game)
                    self.waiting.append((title, game))
            if self.busy or not self.waiting:
                return
            self.busy = True
        threading.Thread(target=self.work, daemon=True).start()

    def stop(self):
        with self.lock:
            self.waiting.clear()
            self.tried.clear()

    def work(self):
        got = 0
        try:
            os.makedirs(self.folder, exist_ok=True)
            index = load_index(self.base, self.report)
            while True:
                with self.lock:
                    if not self.waiting:
                        break
                    title, game = self.waiting.pop(0)
                picture = lookup(index, game, title)
                if not picture:
                    continue
                self.report(f"Getting art: {title}")
                ext = os.path.splitext(picture)[1].lower() or ".jpg"
                try:
                    download(IMAGE_URL + urllib.parse.quote(picture),
                             os.path.join(self.folder, games.stem(game) + ext))
                except OSError:
                    self.tried.discard(game)  # try again at the next scan
                    continue
                got += 1
                self.found(game)
            self.report(f"Added art for {got} games" if got else "")
        except Exception as e:  # no network, or the database has changed shape
            self.report(f"Could not get artwork: {e}")
            self.stop()
        finally:
            with self.lock:
                self.busy = False
