"""What the PPSSPP core needs beyond the game: the core file and its fonts and data."""
import os
import zipfile

ASSETS = "ppsspp_assets.zip"  # packed into the app by the build


def prepare(system_dir, bundle_dir):
    """Unpack PPSSPP's data files into system_dir, once per new copy of the zip."""
    bundle = os.path.join(bundle_dir, ASSETS)
    if not os.path.isfile(bundle):
        return
    mark = os.path.join(system_dir, "ppsspp_assets.done")
    size = str(os.path.getsize(bundle))
    try:
        with open(mark) as f:
            if f.read() == size:
                return
    except OSError:
        pass
    with zipfile.ZipFile(bundle) as z:
        z.extractall(system_dir)  # the zip holds a PPSSPP folder
    with open(mark, "w") as f:
        f.write(size)
