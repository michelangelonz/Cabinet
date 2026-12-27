"""Which pad button does what in a game, set separately for MAME and PPSSPP.

Buttons are libretro pad ids. A table is {action id: button id} and holds only
what differs from the standard layout; the d-pad and sticks are never remapped.
"""
import libretro as lr

NAMES = {lr.B: "A", lr.A: "B", lr.Y: "X", lr.X: "Y", lr.L: "LB", lr.R: "RB",
         lr.L2: "LT", lr.R2: "RT", lr.L3: "L3", lr.R3: "R3",
         lr.SELECT: "Coin / View", lr.START: "Start / Menu"}
BUTTONS = list(NAMES)
# (what the engine calls it, the id it listens for)
ACTIONS = {
    False: [("Button 1", lr.B), ("Button 2", lr.A), ("Button 3", lr.Y), ("Button 4", lr.X),
            ("Button 5", lr.L), ("Button 6", lr.R), ("Coin", lr.SELECT), ("Start", lr.START)],
    True: [("Cross", lr.B), ("Circle", lr.A), ("Square", lr.Y), ("Triangle", lr.X),
           ("L", lr.L), ("R", lr.R), ("Select", lr.SELECT), ("Start", lr.START)],
}
KEYS = {False: "cabinet_buttons_mame", True: "cabinet_buttons_psp"}


def table(chosen, is_psp):
    return {int(a): b for a, b in chosen.get(KEYS[is_psp], {}).items()}


def button_for(chosen, is_psp, action):
    return table(chosen, is_psp).get(action, action)


def assign(chosen, is_psp, action, button):
    """Give action this button; whichever action had it takes the old one."""
    now = {a: button_for(chosen, is_psp, a) for _, a in ACTIONS[is_psp]}
    for other, held in now.items():
        if held == button:
            now[other] = now[action]
    now[action] = button
    chosen[KEYS[is_psp]] = {str(a): b for a, b in now.items() if a != b}


def reset(chosen, is_psp):
    chosen.pop(KEYS[is_psp], None)


def apply(pressed, mapping):
    """The ids the engine should see for the buttons being held."""
    if not mapping:
        return pressed
    used = set(mapping) | set(mapping.values())
    return {a for a, b in mapping.items() if b in pressed} | (pressed - used)
