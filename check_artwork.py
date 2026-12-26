"""Build check: does the LaunchBox download still give pictures for known games?"""
import os
import tempfile

import artfetch

base = tempfile.mkdtemp()
index = artfetch.load_index(base, print)
print({k: len(v) for k, v in index.items()})
for game, title in (("pacman.zip", "pacman"), ("sf2.zip", "sf2"), ("gnw_dkong.zip", "gnw_dkong"),
                    ("psp/God of War - Chains of Olympus (USA).iso",
                     "God of War - Chains of Olympus (USA)")):
    print(game, "->", artfetch.lookup(index, game, title))
picture = artfetch.lookup(index, "pacman.zip", "pacman")
out = os.path.join(base, "pacman.jpg")
artfetch.download(artfetch.IMAGE_URL + picture, out)
print("downloaded", os.path.getsize(out), "bytes")
