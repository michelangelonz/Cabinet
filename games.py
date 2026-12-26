"""What is in the ROM folder, and which engine each game belongs to."""
import os

MAME = (".zip",)
PSP = (".iso", ".cso", ".chd", ".pbp")


def is_psp(game):
    return game.lower().endswith(PSP)


def stem(game):
    """The file name without folder or extension, for titles and cover art."""
    return os.path.splitext(os.path.basename(game))[0]


def scan(folder, titles):
    """(title, file) for every game in folder and its psp subfolder.

    file is relative to folder. Raises OSError if folder cannot be read.
    """
    files = os.listdir(folder)
    found = [f for f in files if f.lower().endswith(MAME + PSP)]
    for sub in (f for f in files if f.lower() == "psp"):
        try:
            found += [sub + "/" + f for f in os.listdir(os.path.join(folder, sub)) if is_psp(f)]
        except OSError:
            pass
    return sorted((titles.get(stem(f), stem(f)), f) for f in found)
