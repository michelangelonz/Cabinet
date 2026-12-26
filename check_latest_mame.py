"""Build check: can Cabinet's host drive the latest MAME core? (Pong needs no ROMs.)"""
import json
import os
import sys
import tempfile
import zipfile

import libretro as lr

work = tempfile.mkdtemp()
for folder in ("system", "saves"):
    os.mkdir(os.path.join(work, folder))
game = os.path.join(work, "pong.zip")
zipfile.ZipFile(game, "w").close()
option_list, values = lr.mame_settings({}, True)
core = lr.Core(os.environ["MAME_CORE_FILE"], os.path.join(work, "system"),
               os.path.join(work, "saves"), values, option_list)
if not core.load(game):
    sys.exit("pong did not load: %s" % core.log[-5:])
for _ in range(600):
    core.run()
if not core.frame:
    sys.exit("no picture: %s" % core.log[-5:])
data, width, height = core.frame
print("picture", width, "x", height, "aspect", round(core.aspect, 3), "fps", round(core.fps, 2),
      "lit pixels", sum(1 for i in range(0, len(data), 4) if data[i] > 128))
print("settings listed:", len(core.options))
for key, (desc, choices) in core.options.items():
    print(" ", key, "|", desc, "|", choices[0])
print("OPTIONS_JSON=" + json.dumps(core.options))
core.close()
print("closed cleanly")
