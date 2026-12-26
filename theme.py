"""Colours shared by the Android and Windows menus."""
BACKGROUND = (27, 27, 30)
PANEL = (21, 21, 23)
HIGHLIGHT = (38, 89, 78)
ACCENT = (63, 174, 145)
TEXT = (242, 242, 242)
MUTED = (154, 154, 162)

ABOUT = ("Cabinet\n\nAn arcade front end around the MAME 2003-Plus engine.\n"
         "Arcade games need ROM zips from the 0.78 set.\n"
         "PSP games run on the PPSSPP engine.")


def rgba(colour, alpha=1):
    return [c / 255 for c in colour] + [alpha]
