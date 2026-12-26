"""The carousel's layout and motion, shared by the Kivy and wx pickers."""
# at the middle, one along, two along, gone: card scale, distance (of width), brightness
LOOKS = ((1.0, 0.0, 1.0), (0.68, 0.29, 0.6), (0.48, 0.43, 0.4), (0.3, 0.52, 0.2))


def start(shift, step):
    """Where the cards are, relative to their new places, just after a move."""
    return max(-1.5, min(1.5, shift + (1 if step > 0 else -1)))


def ease(shift, dt):
    shift *= 0.5 ** (min(dt, 0.05) / 0.05)  # half the way there every 50 ms
    return shift if abs(shift) > 0.01 else 0.0


def look(place):
    """(scale, distance, brightness) for a card this far from the middle."""
    far = min(abs(place), len(LOOKS) - 1)
    low = min(int(far), len(LOOKS) - 2)
    part = far - low
    return tuple(a + (b - a) * part for a, b in zip(LOOKS[low], LOOKS[low + 1]))


def places(count, shift):
    """(offset from the chosen game, position) for each card, the front one last."""
    reach = min(2, (count - 1) // 2)
    offsets = list(range(-reach, reach + 1))
    if count == 2:
        offsets = [0, 1]
    return sorted(((o, o + shift) for o in offsets), key=lambda c: (-abs(c[1]), c[0] == 0))
