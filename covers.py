"""Find the cover picture for a game: <name>.png or .jpg in any art folder."""
import os

import games


def find(game, folders):
    name = games.stem(game)
    for folder in folders:
        for ext in (".png", ".jpg", ".jpeg"):
            path = os.path.join(folder, name + ext)
            if os.path.isfile(path):
                return path
    return None
