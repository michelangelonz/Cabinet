"""The artwork folder the user can choose: cover pictures and MAME bezel zips."""
import os
import shutil


def cover_folders(chosen, rom_dir, base):
    """Where to look for <game>.png, first match wins."""
    usual = [os.path.join(rom_dir, "art"), os.path.join(base, "art")]
    usual.append(os.path.join(base, "covers"))  # fetched by artfetch, so tried last
    return [chosen] + usual if chosen else usual


def give_mame(chosen, game, rom_path, system_dir, latest=False):
    """Copy this game's bezel zip to where the MAME core looks for it."""
    if not chosen:
        return
    name = os.path.splitext(os.path.basename(game))[0] + ".zip"
    source = os.path.join(chosen, name)
    if not os.path.isfile(source):
        return
    if os.path.exists(rom_path) and os.path.samefile(source, rom_path):
        return  # the ROM folder was picked: that zip is the game, not its bezel
    folder = os.path.join(system_dir, "mame" if latest else "mame2003-plus", "artwork")
    os.makedirs(folder, exist_ok=True)
    shutil.copyfile(source, os.path.join(folder, name))
