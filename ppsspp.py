"""Hand a PSP game to the separately installed PPSSPP app."""
import os
import shutil
import subprocess

PACKAGES = ("org.ppsspp.ppsspp", "org.ppsspp.ppssppgold")
ACTIVITY = "org.ppsspp.ppsspp.PpssppActivity"
# leaving the game from PPSSPP's pause menu comes straight back to Cabinet
ARGS = "--pause-menu-exit"


def document_uri(path, quote):
    """Android's address for a file, inside the tree of the folder holding the games.

    PPSSPP can open it once that folder has been chosen in PPSSPP itself.
    """
    parts = os.path.normpath(path).split("/")
    if parts[:4] == ["", "storage", "emulated", "0"]:
        volume, names = "primary", parts[4:]
    elif len(parts) > 3 and parts[1] == "storage":
        volume, names = parts[2], parts[3:]
    else:
        raise ValueError("Keep PSP games in a folder on phone storage or an SD card.")
    folder = names[:-1]
    if folder and folder[-1].lower() == "psp":
        folder = folder[:-1]  # the ROM folder, not its psp subfolder
    tree = volume + ":" + "/".join(folder)
    document = volume + ":" + "/".join(names)
    return ("content://com.android.externalstorage.documents/tree/"
            + quote(tree) + "/document/" + quote(document))


def start_android(path):
    """Raises RuntimeError if neither edition of PPSSPP is installed."""
    from jnius import JavaException, autoclass
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    scoped = autoclass("android.os.Build$VERSION").SDK_INT >= 30
    intent = Intent(Intent.ACTION_VIEW)
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
    if scoped:
        intent.setData(Uri.parse(document_uri(path, Uri.encode)))
        intent.putExtra("org.ppsspp.ppsspp.Args", ARGS)
    else:  # older Android takes a plain path
        intent.putExtra("org.ppsspp.ppsspp.Args", f'{ARGS} "{path}"')
    for package in PACKAGES:
        intent.setClassName(package, ACTIVITY)
        try:
            activity.startActivity(intent)
            return
        except JavaException as e:
            if "ActivityNotFoundException" not in str(e):
                raise
    raise RuntimeError("Install PPSSPP from the Play Store to play PSP games.")


def find_windows(base, saved=""):
    """The PPSSPP program, or None if it is in none of the usual places."""
    names = ("PPSSPPWindows64.exe", "PPSSPPWindows.exe")
    folders = [os.path.join(base, "PPSSPP")]
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(variable):
            folders.append(os.path.join(os.environ[variable], "PPSSPP"))
    paths = [saved] + [os.path.join(f, n) for f in folders for n in names]
    for path in paths:
        if path and os.path.isfile(path):
            return path
    return shutil.which("PPSSPPSDL") or shutil.which("ppsspp")


def start_desktop(program, path):
    return subprocess.Popen([program, ARGS, "--fullscreen", path],
                            cwd=os.path.dirname(program) or None)
