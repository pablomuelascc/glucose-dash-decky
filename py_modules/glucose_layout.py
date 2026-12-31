"""What the corner badge looks like, as a list of shapes: pure Python, so it can be checked off the Deck.

Digits are seven-segment shapes and the arrow is a polygon, so the overlay needs no fonts on the Deck.
Ops: ("rect", x, y, w, h, rgb), ("poly", [(x, y), ...], rgb), ("round", x, y, w, h, r, argb) for the background.
"""
import math

GREEN, PURPLE, ORANGE, YELLOW, RED, GRAY, WHITE = 0x34C759, 0xB04CFF, 0xFF9500, 0xFFCC00, 0xFF3B30, 0x8E8E93, 0xFFFFFF
BACKGROUND = 0xB4000000  # black, ~70 % opaque (premultiplied ARGB)

#       a
#     f   b
#       g
#     e   c
#       d
SEGMENTS = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
    "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g",
}
ANGLES = {"Flat": 0, "FortyFiveUp": -45, "SingleUp": -90, "DoubleUp": -90,
          "FortyFiveDown": 45, "SingleDown": 90, "DoubleDown": 90}


def color_for(mgdl, low, high):
    """Fixed account rule: high purple, in range green, low red / orange / yellow."""
    if mgdl > high:
        return PURPLE
    if mgdl < 54:
        return RED
    if mgdl < low:
        return ORANGE
    if mgdl < low + 10:
        return YELLOW
    return GREEN


def text_for(mgdl, unit):
    return f"{mgdl / 18.0:.1f}" if unit == "mmol" else str(mgdl)


def _digit(ch, x, y, w, h, t, rgb):
    ops, mid = [], y + (h - t) / 2
    seg = {
        "a": (x + t, y, w - 2 * t, t), "g": (x + t, mid, w - 2 * t, t), "d": (x + t, y + h - t, w - 2 * t, t),
        "f": (x, y + t / 2, t, h / 2 - t / 2), "b": (x + w - t, y + t / 2, t, h / 2 - t / 2),
        "e": (x, y + h / 2, t, h / 2 - t / 2), "c": (x + w - t, y + h / 2, t, h / 2 - t / 2),
    }
    for s in SEGMENTS.get(ch, ""):
        ops.append(("rect", *seg[s], rgb))
    return ops


def _text(s, x, y, h, rgb):
    """Seven-segment text of height h from (x, y); returns (ops, width)."""
    w, t, gap = h * 0.55, max(2.0, h * 0.14), h * 0.18
    ops, cx = [], x
    for ch in s:
        if ch == ".":
            ops.append(("rect", cx, y + h - t, t, t, rgb))
            cx += t + gap
        elif ch == "'":
            ops.append(("rect", cx, y, t * 0.8, h * 0.35, rgb))
            cx += t + gap
        elif ch == "1":  # narrow one: no empty space on its left
            ops += _digit(ch, cx - (w - t), y, w, h, t, rgb)
            cx += t + gap
        else:
            ops += _digit(ch, cx, y, w, h, t, rgb)
            cx += w + gap
    return ops, cx - x - gap


def _arrow(cx, cy, size, angle_deg, rgb):
    L, t, head = size, size * 0.22, size * 0.45
    shaft = [(-L / 2, -t / 2), (L / 2 - head, -t / 2), (L / 2 - head, t / 2), (-L / 2, t / 2)]
    tip = [(L / 2 - head, -head * 0.75), (L / 2, 0), (L / 2 - head, head * 0.75)]
    a = math.radians(angle_deg)
    rot = lambda p: (round(cx + p[0] * math.cos(a) - p[1] * math.sin(a)), round(cy + p[0] * math.sin(a) + p[1] * math.cos(a)))
    return [("poly", [rot(p) for p in shaft], rgb), ("poly", [rot(p) for p in tip], rgb)]


def badge(mgdl, direction, minutes_old, unit="mgdl", low=70, high=180, scale=1.0):
    """Shapes and (width, height) of the badge. mgdl None = no reading ("--").
    From 10 min old it turns gray and shows its age (12'); from 15 min it is "--": too old to trust."""
    if minutes_old is not None and minutes_old >= 15:
        mgdl = None
    pad, h = 8 * scale, 30 * scale
    stale = mgdl is None or minutes_old is None or minutes_old >= 10
    rgb = GRAY if stale else color_for(mgdl, low, high)
    body, x = [], pad
    ops, w = _text("--" if mgdl is None else text_for(mgdl, unit), x, pad, h, rgb)
    body += ops
    x += w
    angle = ANGLES.get(direction) if mgdl is not None else None
    if angle is not None:
        size = h * 0.8
        x += 6 * scale
        body += _arrow(x + size / 2, pad + h / 2, size, angle, rgb)
        if direction in ("DoubleUp", "DoubleDown"):
            x += size * 0.55
            body += _arrow(x + size / 2, pad + h / 2, size, angle, rgb)
        x += size
    if stale and mgdl is not None and minutes_old is not None:
        x += 8 * scale
        ops, w = _text(f"{minutes_old}'", x, pad + h * 0.45, h * 0.55, GRAY)
        body += ops
        x += w
    width, height = round(x + pad), round(h + 2 * pad)
    return [("round", 0, 0, width, height, round(height / 2.6), BACKGROUND)] + body, (width, height)


if __name__ == "__main__":  # self-check
    ops, (w, h) = badge(152, "FortyFiveUp", 2)
    assert ops[0][0] == "round" and w > h > 0
    assert all(0 <= p[0] <= w and 0 <= p[1] <= h for o in ops if o[0] == "poly" for p in o[1])
    assert all(o[5] == GREEN for o in ops if o[0] == "rect")
    assert badge(250, "Flat", 1)[0][1][5] == PURPLE and badge(50, None, 1)[0][1][5] == RED
    assert badge(120, None, 14)[0][1][5] == GRAY and text_for(153, "mmol") == "8.5"
    assert len([o for o in badge(None, None, None)[0] if o[0] == "rect"]) == 2  # "--"
    assert badge(150, "Flat", 14) != badge(None, None, None) == badge(150, "Flat", 15)
    print("ok")
