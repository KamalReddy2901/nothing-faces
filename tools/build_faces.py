#!/usr/bin/env python3
"""The three Nothing OS 5.0 faces. Writes faces/*/src/main/res/{raw/watchface.xml, values/strings.xml,
drawable-nodpi/*.png textures}. Previews: tools/render_previews.py (same model)."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image as PILImage, ImageDraw  # noqa: E402
from wff import (C, H, W, Arc, ArcText, BoolConfig, ListConfig, list_config, Circle, Clock, Draw, Dyn, Group, Image, Line, RRect,  # noqa: E402
                 Slot, Text, Transform, Txt, bool_config, color_config, dot, ease_in_out, fmt, ring_xy,
                 stagger, svg_text, watchface_xml)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WHITE = "#FFFFFFFF"
SURFACE = "#FF1B1B1B"
HAIR = "#2EFFFFFF"            # 18 %
ACCENT = "[CONFIGURATION.accent.0]"
UNLIT = 36                    # 14 % white, the Glyph "off" dot
GHOST = 22                    # 9 %: matrix ghost dots, dim enough that lit digits pop on the watch
DIM = 128                     # 50 %

ACCENTS = [("0", "accent_red", "#FFD71921"), ("1", "accent_orange", "#FFFF6A1F"),
           ("2", "accent_yellow", "#FFFFC21A"), ("3", "accent_white", "#FFFFFFFF")]
STRINGS = {
    "accent_label": "Accent", "accent_red": "Nothing red", "accent_orange": "Signal orange",
    "accent_yellow": "Glyph yellow", "accent_white": "Mono white",
    "aod_accent_label": "Accent in always-on", "ring_numbers_label": "Seconds numbers",
    "twinkle_label": "Star flares", "hero_label": "Centre", "hero_moon": "Moon", "hero_penguin": "Penguin", "texture_label": "Dot texture",
    "slot_top": "Top", "slot_left": "Left", "slot_right": "Right", "slot_bottom": "Bottom",
    "slot_lower_left": "Lower left", "slot_lower_right": "Lower right",
    "flavor_signal": "Signal", "flavor_mono": "Mono", "flavor_amber": "Amber", "flavor_glyph": "Glyph",
}

MONEY_TAP_TODAY = "app.moneytap/app.moneytap.wear.complications.TodayComplication"
MONEY_TAP_LEFT = "app.moneytap/app.moneytap.wear.complications.RemainingComplication"
CRAFT_PENDING = "com.craftonwrist/com.craftonwrist.PendingComplication"
STRUCTURED_NEXT = "app.structuredonwrist/app.structuredonwrist.NextTaskComplication"

GYRO = (Dyn("clamp([ACCELEROMETER_ANGLE_X], -30, 30) / 6", lambda st: st["ax"]),
        Dyn("clamp([ACCELEROMETER_ANGLE_Y], -30, 30) / 6", lambda st: st["ay"]))
GYRO_BACK = (Dyn("clamp([ACCELEROMETER_ANGLE_X], -30, 30) / -10", lambda st: -st["ax"] * 0.6),
             Dyn("clamp([ACCELEROMETER_ANGLE_Y], -30, 30) / -10", lambda st: -st["ay"] * 0.6))

SAMPLES = {   # preview-only complication data: (text, title, ranged fraction or None)
    MONEY_TAP_TODAY: ("₹420", "Today", 0.42), MONEY_TAP_LEFT: ("₹1.2k", "Left", 0.64),
    CRAFT_PENDING: ("4", "Tasks", None), STRUCTURED_NEXT: ("Gym 18:30", "Next", None),
    "HEART_RATE": ("72", "BPM", None), "STEP_COUNT": ("6240", "Steps", 0.62), "DAY_AND_DATE": ("Mon 30", "", None),
    "WATCH_BATTERY": ("72%", "Batt", 0.72),
}

RANGE_FRAC = ("clamp(([COMPLICATION.RANGED_VALUE_VALUE] - [COMPLICATION.RANGED_VALUE_MIN]) / "
              "([COMPLICATION.RANGED_VALUE_MAX] - [COMPLICATION.RANGED_VALUE_MIN]), 0, 1)")
CTEXT = Dyn("[COMPLICATION.TEXT]")
CTITLE = Dyn("[COMPLICATION.TITLE]")


def stepped(st, dur):
    """Displayed second count for a [SECOND]-driven Transform with an eased Animation of `dur` s."""
    f = st["sms"] - st["s"]
    return st["s"] - 1 + ease_in_out(min(f / dur, 1.0))


# ---------------------------------------------------------------- textures (PNG, drawn 2x then downsampled)

def texture(path, painter):
    big = PILImage.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    painter(ImageDraw.Draw(big), 2)
    big.resize((W, H), PILImage.LANCZOS).save(path, optimize=True)


def paint_dot_field(rmax, pitch, d, a_in, a_out):
    def p(g, k):
        n = int(W / pitch) + 2
        for iy in range(n):
            for ix in range(n):
                x = ix * pitch + (pitch / 2 if iy % 2 else 0)
                y = iy * pitch * 0.866
                r = math.hypot(x - C, y - C)
                if r > rmax:
                    continue
                a = int(a_in + (a_out - a_in) * (r / rmax) ** 1.6)
                g.ellipse([(x - d / 2) * k, (y - d / 2) * k, (x + d / 2) * k, (y + d / 2) * k], fill=(255, 255, 255, a))
    return p


def paint_ticks(r_out, n, minor_len, major_every, major_len, minor_w, major_w, a_minor, a_major):
    def p(g, k):
        for i in range(n):
            ang = i * 360 / n
            major = i % major_every == 0
            ln = major_len if major else minor_len
            x1, y1 = ring_xy(r_out - ln, ang)
            x2, y2 = ring_xy(r_out, ang)
            g.line([x1 * k, y1 * k, x2 * k, y2 * k], fill=(255, 255, 255, a_major if major else a_minor),
                   width=round((major_w if major else minor_w) * k))
    return p


# ---------------------------------------------------------------- complication bodies

def arc_slot(slot_id, name, mid, span, r, primary, primary_type, default_system, default_type, bottom):
    """Arc complication with a self-sizing pill: its length follows the text length (Concentric's trick)."""
    s0, e0 = mid - span / 2, mid + span / 2
    deg_per_char = 7.4 / r * 180 / math.pi
    half = "clamp((textLength([COMPLICATION.TEXT]) + textLength([COMPLICATION.TITLE]) + 1) * %s / 2 + 5, 6, %s)" % (
        fmt(deg_per_char), fmt(span / 2))

    def half_py(text, title):
        return max(6, min(span / 2, (len(text) + len(title) + 1) * deg_per_char / 2 + 5))

    pill = Arc(C, C, r, Dyn("%s - %s" % (fmt(mid), half)), Dyn("%s + %s" % (fmt(mid), half)), SURFACE, 24)
    direction, a_start, a_end = ("COUNTER_CLOCKWISE", e0, s0) if bottom else ("CLOCKWISE", s0, e0)
    label = ArcText(C, C, r, a_start, a_end, "geistmono_medium", 12, Txt("%s %s", [CTEXT, CTITLE], upper=True),
                    direction=direction)
    progress = Arc(C, C, r - 15, Dyn("%s - %s" % (fmt(mid), half)),
                   Dyn("%s - %s + 2 * %s * %s" % (fmt(mid), half, half, RANGE_FRAC)), ACCENT, 2.5)
    bodies = {"SHORT_TEXT": [Draw([pill], amb=0), label],
              "RANGED_VALUE": [Draw([pill], amb=0), Draw([progress]), label]}

    def preview(st):
        text, title, frac = SAMPLES.get(primary, SAMPLES.get(default_system, ("--", "", None)))
        hh = half_py(text, title)
        out = "" if st["ambient"] else Arc(C, C, r, mid - hh, mid + hh, SURFACE, 24).svg(st)
        if frac is not None:
            out += Arc(C, C, r - 15, mid - hh, mid - hh + 2 * hh * frac, ACCENT, 2.5).svg(st)
        out += ArcText(C, C, r, a_start, a_end, "geistmono_medium", 12,
                       Txt((text + " " + title).upper()), direction=direction).svg(st)
        return out

    return Slot(slot_id, name, 0, 0, W, H, bodies, default_system, default_type, primary, primary_type,
                bounding="ARC", arc=(C, C, r, s0, e0, 30), amb=150, preview=preview)


def box_slot(slot_id, name, x, y, w, h, primary, primary_type, default_system, default_type, value_size=20, amb=150):
    vh = h * 0.6
    value = Text(0, 0, w, vh, "geistmono_medium", value_size, Txt("%s", [CTEXT]))
    title = Text(0, vh - 2, w, h - vh, "geist_medium", 10, Txt("%s", [CTITLE], upper=True), alpha=DIM, spacing=0.1)
    R = 900.0
    half = math.degrees((w * 0.32) / R)
    bar = Arc(w / 2, h + 3 + R, R, -half, Dyn("%s + %s * %s" % (fmt(-half), fmt(2 * half), RANGE_FRAC)), ACCENT, 2.4)
    track = Arc(w / 2, h + 3 + R, R, -half, half, HAIR, 2.4)
    bodies = {"SHORT_TEXT": [value, title], "RANGED_VALUE": [value, title, Draw([track, bar], 0, 0, w, h + 6)]}

    def preview(st):
        text, ttl, frac = SAMPLES.get(primary, SAMPLES.get(default_system, ("--", "", None)))
        out = svg_text(0, 0, w, vh, "geistmono_medium", value_size, WHITE, "CENTER", text, 1, st)
        out += svg_text(0, vh - 2, w, h - vh, "geist_medium", 10, WHITE, "CENTER", ttl.upper(), DIM / 255, st, 1)
        if frac is not None:
            out += track.svg(st) + Arc(w / 2, h + 3 + R, R, -half, -half + 2 * half * frac, ACCENT, 2.4).svg(st)
        return out

    return Slot(slot_id, name, x, y, w, h, bodies, default_system, default_type, primary, primary_type,
                amb=amb, preview=preview)


def subdial_slot(slot_id, name, cx, cy, d, primary, primary_type, default_system, default_type):
    """Chronograph sub-dial: 12 tick dots, ranged arc in the accent, value + title."""
    r = d / 2
    ticks = [Circle(r + (r - 5) * math.sin(math.radians(i * 30)), r - (r - 5) * math.cos(math.radians(i * 30)),
                    2.2 if i % 3 else 3.2, fill=WHITE if i % 3 == 0 else "#66FFFFFF") for i in range(12)]
    ring = Circle(r, r, d, stroke=HAIR, sw=1.2)
    bar = Arc(r, r, r - 11, 0, Dyn("360 * %s" % RANGE_FRAC), ACCENT, 3)
    value = Text(4, r - 15, d - 8, 22, "geistmono_medium", 17, Txt("%s", [CTEXT]))
    title = Text(4, r + 6, d - 8, 14, "geist_medium", 9, Txt("%s", [CTITLE], upper=True), alpha=DIM, spacing=0.1)
    base = Draw([Circle(r, r, d, fill="#FF000000"), ring] + ticks, cx - r, cy - r, d, d, amb=110)
    bodies = {"SHORT_TEXT": [value, title], "RANGED_VALUE": [Draw([bar], 0, 0, d, d), value, title]}

    def preview(st):
        text, ttl, frac = SAMPLES.get(primary, SAMPLES.get(default_system, ("--", "", None)))
        out = ""
        if frac is not None:
            out += Arc(r, r, r - 11, 0, 360 * frac, ACCENT, 3).svg(st)
        out += svg_text(4, r - 15, d - 8, 22, "geistmono_medium", 17, WHITE, "CENTER", text, 1, st)
        out += svg_text(4, r + 6, d - 8, 14, "geist_medium", 9, WHITE, "CENTER", ttl.upper(), DIM / 255, st, 0.9)
        return out

    # The dial face sits outside the slot so it still shows when a provider has no data yet.
    return [base, Slot(slot_id, name, cx - r, cy - r, d, d, bodies, default_system, default_type, primary,
                       primary_type, bounding="OVAL", amb=110, preview=preview)]


# =====================================================================
# ORBIT - digital. The 60-second ring turns under a fixed accent marker
# (odometer), minute and day progress run as dotted tracks inside it.
# =====================================================================
def orbit(res):
    texture(os.path.join(res, "orbit_texture.png"), paint_dot_field(200, 9, 1.8, 14, 40))

    # Free-flowing: driven by the millisecond clock, so it glides and still hits each second on time.
    ring_rot = Transform("angle", Dyn("[SECOND_MILLISECOND] * -6", lambda st: -st["sms"] * 6))
    upright = lambda: Transform("angle", Dyn("[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6))

    tick_shapes = []
    for i in range(60):
        if i % 5 == 0:
            x1, y1 = ring_xy(204, i * 6)
            x2, y2 = ring_xy(217, i * 6)
            tick_shapes.append(Line(x1, y1, x2, y2, WHITE, 2.6))
        else:
            x, y = ring_xy(212, i * 6)
            tick_shapes.append(Circle(x, y, 3.4, fill="#8CFFFFFF"))
    labels = []
    for i in range(12):
        x, y = ring_xy(189, i * 30)
        labels.append(Text(x - 16, y - 10, 32, 20, "geistmono_medium", 14, Txt("%02d" % (i * 5)), alpha=200,
                           angle=upright()))
    ring = Group([Draw(tick_shapes, amb=80), BoolConfig("ring_numbers", [Group(labels, amb=0)], [])],
                 name="seconds_ring", angle=ring_rot)

    marker = Draw([Circle(C, C - 211, 9, fill=ACCENT)])

    minute_frac = Dyn("[MINUTE] * 6 + [SECOND] / 10", lambda st: st["m"] * 6 + st["s"] / 10)
    tracks = Group([
        Draw([Arc(C, C, 171, 0, 360, "#2EFFFFFF", 3.2, dots=60)], amb=0),
        Draw([Arc(C, C, 171, 0, minute_frac, "#E6FFFFFF", 3.2, dots=60)], amb=110),
    ], name="minute_track")

    # Weekday strip, Monday first. Active day: accent disc (outline in always-on).
    days = [("M", 2), ("T", 3), ("W", 4), ("T", 5), ("F", 6), ("S", 7), ("S", 1)]
    pitch, x0, y = 25, C - 3 * 25, 126
    active = lambda k: Dyn("[DAY_OF_WEEK] == %d ? 255 : 0" % k, lambda st, k=k: 255 if st["dow"] == k else 0)
    fills, outlines, letters = [], [], []
    for i, (ch, k) in enumerate(days):
        cx = x0 + i * pitch
        fills.append(Draw([Circle(11, 11, 22, fill=ACCENT)], cx - 11, y - 11, 22, 22, alpha=active(k)))
        outlines.append(Draw([Circle(11, 11, 22, stroke=WHITE, sw=1.4)], cx - 11, y - 11, 22, 22, alpha=active(k)))
        letters.append(Text(cx - 11, y - 11, 22, 22, "geist_semibold", 12, Txt(ch),
                            alpha=Dyn("[DAY_OF_WEEK] == %d ? 255 : 120" % k,
                                      lambda st, k=k: 255 if st["dow"] == k else 120)))
    week = Group([
        BoolConfig("aod_accent", [Group(fills)], [Group(fills, amb=0), Group([Group(outlines)], alpha=0, amb=255)]),
        Group(letters, amb=110),
    ], name="weekday")

    hero = Group([
        Clock(40, 148, 186, 150, "hh", "geistpixel_circle", 128, align="END"),
        Draw([RRect(236, 186, 132, 74, 37, stroke=WHITE, sw=2.6)]),
        Clock(236, 186, 132, 74, "mm", "geistmono_medium", 52),
        Text(236, 264, 132, 20, "geistmono_medium", 14, Txt("%s %s", [Dyn("[DAY]", lambda st: st["day"]),
                                                                       Dyn("[MONTH_S]", lambda st: st["mon_s"])],
                                                            upper=True), alpha=150, amb=110, spacing=0.1,
             launch="CALENDAR"),
    ], name="hero", gyro=GYRO)

    nodes = [
        BoolConfig("texture", [Image("orbit_texture", os.path.join(res, "orbit_texture.png"), amb=0)], []),
        tracks, ring,
        BoolConfig("aod_accent", [marker], [Draw([Circle(C, C - 211, 9, fill=ACCENT)], amb=0),
                                            Draw([Circle(C, C - 211, 9, stroke=WHITE, sw=1.6)], alpha=0, amb=255)]),
        week, hero,
        arc_slot(0, "slot_top", 0, 92, 153, STRUCTURED_NEXT, "SHORT_TEXT", "NEXT_EVENT", "SHORT_TEXT", False),
        arc_slot(1, "slot_lower_left", 216, 58, 153, MONEY_TAP_TODAY, "RANGED_VALUE", "STEP_COUNT",
                 "SHORT_TEXT", True),
        arc_slot(2, "slot_lower_right", 144, 58, 153, CRAFT_PENDING, "SHORT_TEXT", "WATCH_BATTERY",
                 "RANGED_VALUE", True),
        box_slot(3, "slot_bottom", C - 48, 312, 96, 42, None, None, "HEART_RATE", "SHORT_TEXT"),
    ]
    configs = [color_config("accent", "accent_label", ACCENTS), bool_config("ring_numbers", "ring_numbers_label"),
               bool_config("texture", "texture_label"), bool_config("aod_accent", "aod_accent_label")]
    for n, off in zip(nodes, [0.0, 0.2, 0.1, 0.6, 0.3, 0.5, 0.35, 0.35, 0.35, 0.4]):
        stagger(n, off)
    flavors = [("0", "flavor_signal", [("accent", "0"), ("ring_numbers", "TRUE"), ("texture", "TRUE"), ("aod_accent", "TRUE")]),
               ("1", "flavor_mono", [("accent", "3"), ("ring_numbers", "TRUE"), ("texture", "FALSE"), ("aod_accent", "FALSE")]),
               ("2", "flavor_amber", [("accent", "1"), ("ring_numbers", "FALSE"), ("texture", "TRUE"), ("aod_accent", "TRUE")])]
    return nodes, configs, flavors


# =====================================================================
# LUNAR - analog perpetual calendar: month / date / weekday rings, a
# dot-matrix moon with the real phase, twinkling stars, skeleton hands.
# =====================================================================
GYRO_FAR = (Dyn("clamp([ACCELEROMETER_ANGLE_X], -30, 30) / -18", lambda st: -st["ax"] / 3),
            Dyn("clamp([ACCELEROMETER_ANGLE_Y], -30, 30) / -18", lambda st: -st["ay"] / 3))
MOON_STYLE = os.environ.get("MOON_STYLE", "halftone")
DIAL_WINDOW = os.environ.get("DIAL_WINDOW", "aperture")


def moon_nodes(cx, cy, radius, style=MOON_STYLE):
    """Dot-matrix moon with the real phase. Brightness falls off softly across the terminator, the
    dark side is ghost dots with a slightly brighter rim (earthshine), and maria read as dimmer (glyph) or smaller (halftone) dots."""
    pitch, d = (8.0, 5.6) if style == "glyph" else (7.0, 5.8)
    pos = "[MOON_PHASE_POSITION]"
    soft = 0.22
    maria = [(-0.30, -0.25, 0.30), (0.22, -0.32, 0.20), (0.05, 0.30, 0.24), (-0.38, 0.28, 0.14), (0.42, 0.12, 0.12)]
    lit_dots, ghost_dots = [], []
    n = int(radius / pitch) + 1
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            u, v = ix * pitch / radius, iy * pitch / radius
            rr = u * u + v * v
            if rr > 1.0:
                continue
            sq = math.sqrt(max(0.0, 1 - v * v))
            m = max([max(0.0, 1 - math.hypot(u - mx, v - my) / mr) for mx, my, mr in maria] + [0.0])
            limb = 1 - 0.25 * rr ** 2                       # gentle limb darkening
            if style == "glyph":
                shade, dd = int(255 * limb * (1 - 0.42 * min(1, m * 1.6))), d
            else:
                shade, dd = int(255 * limb), d * (1 - 0.5 * min(1, m * 1.5)) * (1 - 0.15 * rr)
            dark = 0
            span = shade - dark
            k_wax = "clamp((%s - %s * cos(%s * 0.21277)) / %s, 0, 1)" % (fmt(u), fmt(sq), pos, fmt(soft))
            k_wan = "clamp((%s * cos(%s * 0.21277) - %s) / %s, 0, 1)" % (fmt(-sq), pos, fmt(u), fmt(soft))
            expr = "%d + %d * (%s < 14.765 ? %s : %s)" % (dark, span, pos, k_wax, k_wan)

            def fn(st, u=u, sq=sq, dark=dark, span=span):
                c = math.cos(st["moon"] * 0.21277)
                k = (u - sq * c) / soft if st["moon"] < 14.765 else (-sq * c - u) / soft
                return dark + span * max(0.0, min(1.0, k))
            x, y = cx + ix * pitch, cy + iy * pitch
            # ghost dots hold the disc; the outer ring is a touch brighter, a hint of earthshine on the limb
            ghost_dots.append(Circle(x, y, dd, fill="#24FFFFFF" if rr > 0.72 else "#17FFFFFF"))
            lit_dots.append(dot(x, y, dd, alpha=Dyn(expr, fn)))
    parts = [Draw(ghost_dots, amb=0), Group(lit_dots, amb=130)]
    if style == "halftone":
        parts.insert(0, Draw([Arc(cx, cy, radius + 9, 0, 360, "#38FFFFFF", 2.2, dots=48)], amb=0))
    return Group(parts, name="moon", gyro=GYRO_BACK)


PENGUIN = [            # k body, w belly, e eye, p blush, b beak, f feet, l/r flippers
    "....kkkkk....",
    "..kkkkkkkkk..",
    ".kkkkkkkkkkk.",
    ".kkkekkkekkk.",
    ".kkpkkbkkpkk.",
    ".kkkkwwwkkkk.",
    "lkkkwwwwwkkkr",
    "lkkwwwwwwwkkr",
    "llkwwwwwwwkrr",
    "llkwwwwwwwkrr",
    ".lkwwwwwwwkr.",
    "..kkwwwwwkk..",
    "...kkkkkkk...",
    "...ff...ff...",
]


def penguin_nodes(cx, cy, pitch=7.4, d=5.6):
    """Dot-matrix penguin. Blinks every few seconds, waddles every 12 s, waves its right flipper every
    17 s; in always-on it falls asleep (eyes closed, a little dotted 'z z')."""
    rows, cols = len(PENGUIN), len(PENGUIN[0])
    x0, y0 = cx - (cols - 1) / 2 * pitch, cy - (rows - 1) / 2 * pitch
    pos = lambda r, c: (x0 + c * pitch, y0 + r * pitch)
    body, belly, accent, blush, eyes, closed, lflip, rflip = [], [], [], [], [], [], [], []
    for r, line in enumerate(PENGUIN):
        for c, ch in enumerate(line):
            x, y = pos(r, c)
            if ch in "kl":
                (lflip if ch == "l" else body).append(Circle(x, y, d, fill="#73FFFFFF"))
            elif ch == "r":
                rflip.append(Circle(x, y, d, fill="#73FFFFFF"))
            elif ch == "w":
                belly.append(Circle(x, y, d, fill=WHITE))
            elif ch in "bf":
                accent.append(Circle(x, y, d + (0.6 if ch == "b" else 0), fill=ACCENT))
            elif ch == "p":
                body.append(Circle(x, y, d, fill="#73FFFFFF"))
                blush.append(Circle(x, y, d, fill=ACCENT))
            elif ch == "e":
                body.append(Circle(x, y, d, fill="#73FFFFFF"))
                eyes += [Circle(x, y, d + 3.0, fill=WHITE), Circle(x + 0.9, y + 0.9, 3.2, fill="#FF000000")]
                closed.append(Line(x - 3.6, y + 0.5, x + 3.6, y + 0.5, WHITE, 1.8))
    t = "[SECOND_MILLISECOND]"
    blink_on = lambda v: (v % 4.3 < 0.16) or (v % 13.0 > 6.0 and v % 13.0 < 6.16) or (v % 13.0 > 6.32 and v % 13.0 < 6.48)
    blink = "(%s %% 4.3 < 0.16 || (%s %% 13 > 6 && %s %% 13 < 6.16) || (%s %% 13 > 6.32 && %s %% 13 < 6.48))" % ((t,) * 5)
    eyes_open = Draw(eyes, alpha=Dyn("%s ? 0 : 255" % blink, lambda st: 0 if blink_on(st["sms"]) else 255), amb=0)
    eyes_shut = Group([Draw(closed, alpha=Dyn("%s ? 255 : 0" % blink,
                                              lambda st: 255 if blink_on(st["sms"]) else 0))], amb=0)
    sleepy = Group([Draw(closed)], alpha=0, amb=200)
    # sleep 'z z': two tiny dot-matrix z's above the head, always-on only
    zs = []
    for (zx, zy, zp) in ((cx + 38, cy - 62, 3.4), (cx + 54, cy - 80, 4.2)):
        for (r, c) in ((0, 0), (0, 1), (0, 2), (1, 1), (2, 0), (2, 1), (2, 2)):
            zs.append(Circle(zx + c * zp, zy + r * zp, zp * 0.8, fill=WHITE))
    zzz = Group([Draw(zs)], alpha=0, amb=150)
    sx, sy = pos(7, 11)                                  # right shoulder: flipper pivot
    wave_on = lambda v: (v + 7) % 17 < 1.6
    wave = Transform("angle", Dyn(
        "((%s + 7) %% 17 < 1.6) ? -28 * abs(sin(%s * 7.85)) : 0" % (t, t),
        lambda st: -28 * abs(math.sin(st["sms"] * 7.85)) if wave_on(st["sms"]) else 0))
    flip_r = Draw(rflip, angle=wave, pivot=(sx / W, sy / H))
    feet_y = pos(rows - 1, 0)[1] + d / 2
    waddle = Transform("angle", Dyn(
        "(%s %% 12 < 1.9) ? 6 * sin(%s * 9.42) : 0" % (t, t),
        lambda st: 6 * math.sin(st["sms"] * 9.42) if st["sms"] % 12 < 1.9 else 0))
    figure = Group([
        Draw(body + lflip, amb=70), flip_r,
        Draw(belly, amb=120), BoolConfig("aod_accent", [Draw(accent)], [Draw(accent, amb=0)]),
        Draw(blush, alpha=150, amb=0),
        eyes_open, eyes_shut, sleepy,
    ], name="penguin_figure", angle=waddle, pivot=(cx / W, feet_y / H))
    return Group([figure, zzz], name="penguin", gyro=GYRO_BACK)


def sky_nodes():
    """A restrained sky: 16 precise dots that never move except with wrist tilt; three of them flare
    briefly, one at a time, every 13 to 23 s."""
    rnd = random.Random(11)
    pts = []
    while len(pts) < 16:
        r, a = rnd.uniform(78, 150), rnd.uniform(0, 360)
        x, y = ring_xy(r, a)
        if any(math.hypot(x - sx, y - sy) < 46 for sx, sy in ((C - 108, C), (C + 108, C))):
            continue
        if y > C + 50 and abs(r - 121) < 16 or abs(x - C) < 72 and C + 54 < y < C + 82:
            continue                                       # weekday arc and phase name
        if abs(x - C) < 66 and 80 < y < 128:               # top complication
            continue
        if any(math.hypot(x - px, y - py) < 34 for px, py, _, _ in pts):
            continue
        pts.append((x, y, rnd.choice([2.0, 2.4, 2.4, 3.0]), rnd.choice([70, 90, 110, 140, 170])))
    stars = []
    for i, (x, y, d, a) in enumerate(pts):
        if i < 3:
            period, off = (13, 17, 23)[i], (2.0, 8.5, 15.0)[i]
            flare = "clamp(1 - abs(([SECOND_MILLISECOND] + %s) %% %d - 1) / 1, 0, 1)" % (fmt(off), period)
            stars.append(dot(x, y, d + 0.6, alpha=Dyn(
                "%d + %d * %s" % (a, 255 - a, flare),
                lambda st, a=a, p=period, o=off: a + (255 - a) * max(0, min(1, 1 - abs((st["sms"] + o) % p - 1))))))
        else:
            stars.append(dot(x, y, d, alpha=a))
    twinklers, still = stars[:3], stars[3:]
    plain = [dot(x, y, d, alpha=a) for x, y, d, a in pts[:3]]
    return Group([Group(still), BoolConfig("twinkle", [Group(twinklers)], [Group(plain)])],
                 name="sky", amb=0, gyro=GYRO_FAR)


def lunar(res):
    texture(os.path.join(res, "lunar_ticks.png"), paint_ticks(219, 180, 5, 15, 12, 1.1, 2.4, 110, 255))
    nodes = [Image("lunar_ticks", os.path.join(res, "lunar_ticks.png"), amb=90)]

    # Month ring
    months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    pills, labels = [], []
    for k, name in enumerate(months, start=1):
        mid = (k - 1) * 30 + 15
        on = Dyn("[MONTH] == %d ? 255 : 0" % k, lambda st, k=k: 255 if st["month"] == k else 0)
        pills.append(Draw([Arc(C, C, 194, mid - 10, mid + 10, ACCENT, 15)], alpha=on))
        bottom = 90 < mid < 270
        labels.append(ArcText(C, C, 194, mid + 14 if bottom else mid - 14, mid - 14 if bottom else mid + 14,
                              "geist_semibold", 11, Txt(name), direction="COUNTER_CLOCKWISE" if bottom else "CLOCKWISE",
                              alpha=Dyn("[MONTH] == %d ? 255 : 105" % k,
                                        lambda st, k=k: 255 if st["month"] == k else 105), amb=200, spacing=0.06))
    nodes.append(BoolConfig("aod_accent", [Group(pills)], [Group(pills, amb=0)]))
    nodes.append(Group(labels, name="months"))

    # Date ring 1-31
    dpills, dlabels = [], []
    for k in range(1, 32):
        x, y = ring_xy(170, (k - 1) * 360 / 31)
        dpills.append(Draw([Circle(11, 11, 21, fill=ACCENT)], x - 11, y - 11, 22, 22,
                           alpha=Dyn("[DAY] == %d ? 255 : 0" % k, lambda st, k=k: 255 if st["day"] == k else 0)))
        dlabels.append(Text(x - 14, y - 9, 28, 18, "geistmono_medium", 10.5, Txt(str(k)),
                            alpha=Dyn("[DAY] == %d ? 255 : ([DAYS_IN_MONTH] >= %d ? 110 : 35)" % (k, k),
                                      lambda st, k=k: 255 if st["day"] == k else (110 if st["dim"] >= k else 35)),
                            amb=170))
    nodes.append(BoolConfig("aod_accent", [Group(dpills)], [Group(dpills, amb=0)]))
    nodes.append(Group(dlabels, name="dates"))

    # Sky and moon
    nodes.append(sky_nodes())
    phase_name = Text(C - 70, C + 60, 140, 16, "geistmono_medium", 9.5,
                      Txt("%s", [Dyn("[MOON_PHASE_TYPE_STRING]", lambda st: "Waxing gibbous")], upper=True),
                      alpha=110, amb=80, spacing=0.12)
    nodes.append(ListConfig("hero", [("0", [moon_nodes(C, C - 2, 56), phase_name]),
                                     ("1", [penguin_nodes(C, C + 4)])]))

    # Weekday arc along the bottom, upright labels
    days = [("MON", 2), ("TUE", 3), ("WED", 4), ("THU", 5), ("FRI", 6), ("SAT", 7), ("SUN", 1)]
    wfill, wtext = [], []
    for i, (nm, k) in enumerate(days):
        ang = 180 - (i - 3) * 17
        x, y = ring_xy(121, ang)
        on = lambda st, k=k: st["dow"] == k
        wfill.append(Draw([RRect(0, 0, 32, 17, 8.5, fill=ACCENT)], x - 16, y - 8.5, 32, 17,
                          alpha=Dyn("[DAY_OF_WEEK] == %d ? 255 : 0" % k, lambda st, on=on: 255 if on(st) else 0)))
        wtext.append(Text(x - 18, y - 9, 36, 18, "geist_semibold", 9.5, Txt(nm), spacing=0.06,
                          alpha=Dyn("[DAY_OF_WEEK] == %d ? 255 : 95" % k, lambda st, on=on: 255 if on(st) else 95),
                          amb=170))
    nodes.append(BoolConfig("aod_accent", [Group(wfill)], [Group(wfill, amb=0)]))
    nodes.append(Group(wtext, name="weekdays"))

    nodes += [
        *subdial_slot(0, "slot_left", C - 108, C, 68, MONEY_TAP_LEFT, "RANGED_VALUE", "WATCH_BATTERY", "RANGED_VALUE"),
        *subdial_slot(1, "slot_right", C + 108, C, 68, CRAFT_PENDING, "SHORT_TEXT", "STEP_COUNT", "RANGED_VALUE"),
        box_slot(2, "slot_top", C - 60, 86, 120, 34, STRUCTURED_NEXT, "SHORT_TEXT", "NEXT_EVENT", "SHORT_TEXT",
                 value_size=14, amb=120),
    ]

    # Skeleton hands
    hour = Transform("angle", Dyn("([HOUR_0_11] + [MINUTE] / 60) * 30", lambda st: (st["h11"] + st["m"] / 60) * 30))
    minute = Transform("angle", Dyn("([MINUTE] + [SECOND] / 60) * 6", lambda st: (st["m"] + st["s"] / 60) * 6))
    second = Transform("angle", Dyn("[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6))
    nodes += [
        Draw([RRect(C - 7.5, C - 104, 15, 104 + 16, 7.5, stroke=WHITE, sw=2.6),
              RRect(C - 2, C - 96, 4, 28, 2, fill=WHITE)], angle=hour),
        Draw([RRect(C - 6, C - 166, 12, 166 + 18, 6, stroke=WHITE, sw=2.4),
              RRect(C - 1.8, C - 158, 3.6, 34, 1.8, fill=WHITE)], angle=minute),
        Draw([Circle(C, C, 16, fill=WHITE)]),
        BoolConfig("aod_accent", [Draw([Circle(C, C, 8, fill=ACCENT)])], [Draw([Circle(C, C, 8, fill=ACCENT)], amb=0)]),
        Draw([Line(C, C + 34, C, C - 182, ACCENT, 1.8, "BUTT"), Circle(C, C + 30, 9, stroke=ACCENT, sw=2),
              Circle(C, C, 9, fill=ACCENT), Circle(C, C, 3.4, fill="#FF000000")], angle=second, amb=0),
    ]
    configs = [color_config("accent", "accent_label", ACCENTS),
               list_config("hero", "hero_label", [("0", "hero_moon"), ("1", "hero_penguin")]),
               bool_config("twinkle", "twinkle_label"), bool_config("aod_accent", "aod_accent_label")]
    offs = [0.3, 0.2, 0.25, 0.2, 0.25, 0.0, 0.4, 0.2, 0.25, 0.3, 0.3, 0.3, 0.3, 0.35, 0.55, 0.55, 0.55, 0.55, 0.0]
    for n, off in zip(nodes, offs):
        stagger(n, off)
    flavors = [("0", "flavor_signal", [("accent", "0"), ("twinkle", "TRUE"), ("aod_accent", "TRUE")]),
               ("1", "flavor_mono", [("accent", "3"), ("twinkle", "TRUE"), ("aod_accent", "FALSE")]),
               ("2", "flavor_amber", [("accent", "1"), ("twinkle", "TRUE"), ("aod_accent", "TRUE")])]
    return nodes, configs, flavors


# =====================================================================
# MATRIX - 5x7 dot-matrix numerals on a dot field, a spinning comet ring
# for the seconds, Glyph bars for steps and battery, scan wave per minute.
# =====================================================================
FONT5x7 = {
    0: "01110 10001 10011 10101 11001 10001 01110", 1: "00100 01100 00100 00100 00100 00100 01110",
    2: "01110 10001 00001 00010 00100 01000 11111", 3: "11111 00010 00100 00010 00001 10001 01110",
    4: "00010 00110 01010 10010 11111 00010 00010", 5: "11111 10000 11110 00001 00001 10001 01110",
    6: "00110 01000 10000 11110 10001 10001 01110", 7: "11111 00001 00010 00100 01000 01000 01000",
    8: "01110 10001 10001 01110 10001 10001 01110", 9: "01110 10001 10001 01111 00001 00010 01100",
}
GLYPHS = {k: v.split() for k, v in FONT5x7.items()}


WEATHER_GLYPHS = {
    "sun": ("....#.... .#.....#. ...###... ..#####.. #.#####.# ..#####.. ...###... .#.....#. ....#....",
            "([WEATHER.CONDITION] == 1 || [WEATHER.CONDITION] == 8) && [WEATHER.IS_DAY]",
            lambda w: w["cond"] in (1, 8) and w["day"]),
    "moon": ("...####.. ..###.... .###..... .###..... .###..... .###..... .###..... ..###.... ...####..",
             "([WEATHER.CONDITION] == 1 || [WEATHER.CONDITION] == 8) && ![WEATHER.IS_DAY]",
             lambda w: w["cond"] in (1, 8) and not w["day"]),
    "partly": (".#.#..... ..###.... .#####... ..##.###. .#.#####. ..####### ..####### ...#####. .........",
               "[WEATHER.CONDITION] == 14", lambda w: w["cond"] == 14),
    "cloud": ("......... ...###... ..#####.. .#######. ######### ######### .#######. ......... .........",
              "[WEATHER.CONDITION] == 2", lambda w: w["cond"] == 2),
    "rain": ("...###... ..#####.. .#######. ######### .#######. ......... .#..#..#. ......... #..#..#..",
             "([WEATHER.CONDITION] == 4 || [WEATHER.CONDITION] == 6 || [WEATHER.CONDITION] == 12)",
             lambda w: w["cond"] in (4, 6, 12)),
    "storm": ("...###... ..#####.. .#######. ######### .###.###. ....#.... ...##.... ....#.... ...#.....",
              "[WEATHER.CONDITION] == 9", lambda w: w["cond"] == 9),
    "snow": ("...###... ..#####.. .#######. ######### .#######. ......... #.#.#.#.# ......... .#.#.#.#.",
             "([WEATHER.CONDITION] == 5 || [WEATHER.CONDITION] == 7 || [WEATHER.CONDITION] == 10 || [WEATHER.CONDITION] == 11)",
             lambda w: w["cond"] in (5, 7, 10, 11)),
    "fog": ("......... #######.. ......... ..####### ......... #######.. ......... ..####### .........",
            "([WEATHER.CONDITION] == 3 || [WEATHER.CONDITION] == 13)", lambda w: w["cond"] in (3, 13)),
    "wind": ("......... ######... ......#.. .......#. ########. ......... #####.#.. ......#.. .....#...",
             "[WEATHER.CONDITION] == 15", lambda w: w["cond"] == 15),
}


def weather_glyph(cx, cy, pitch=4.4, d=3.5):
    """9x9 ghost-dot weather icon for every WEATHER.CONDITION, plus temperature; '--' when unavailable."""
    unknown = "......... ......... ......... ......... ..#####.. ......... ......... ......... ........."
    weather = lambda st: st.get("weather", {"avail": True, "cond": 14, "day": True, "temp": 24})
    dots = []
    for r in range(9):
        for c in range(9):
            terms, fns = [], []
            for rows, expr, fn in WEATHER_GLYPHS.values():
                if rows.split()[r][c] == "#":
                    terms.append("(%s)" % expr)
                    fns.append(fn)
            unk = unknown.split()[r][c] == "#"
            if not terms and not unk:
                expr, fn = "%d" % GHOST, (lambda st: GHOST)
            else:
                parts = []
                if terms:
                    parts.append("([WEATHER.IS_AVAILABLE] && (%s))" % " || ".join(terms))
                if unk:
                    parts.append("(![WEATHER.IS_AVAILABLE] || [WEATHER.CONDITION] == 0)")
                expr = "%s ? 255 : %d" % (" || ".join(parts), GHOST)

                def fn(st, fns=fns, unk=unk):
                    w = weather(st)
                    on = (w["avail"] and any(f(w) for f in fns)) or (unk and (not w["avail"] or w["cond"] == 0))
                    return 255 if on else GHOST
            x, y = cx - 4 * pitch + c * pitch, cy - 4 * pitch + r * pitch
            dots.append(dot(x, y, d, alpha=Dyn(expr, fn) if terms or unk else GHOST))
    avail = Dyn("[WEATHER.IS_AVAILABLE] ? 255 : 0", lambda st: 255 if weather(st)["avail"] else 0)
    unavail = Dyn("[WEATHER.IS_AVAILABLE] ? 0 : 160", lambda st: 0 if weather(st)["avail"] else 160)
    temp = Dyn("[WEATHER.TEMPERATURE]", lambda st: weather(st)["temp"])
    return Group([
        Group(dots, amb=0),
        Text(cx + 24, cy - 12, 60, 24, "geistmono_medium", 17, Txt("%s°", [temp]), align="START", alpha=avail, amb=150),
        Text(cx + 24, cy - 12, 60, 24, "geistmono_medium", 17, Txt("--°"), align="START", alpha=unavail, amb=150),
    ], name="weather")


def matrix(res):
    texture(os.path.join(res, "matrix_field.png"), paint_dot_field(222, 11, 2.0, 12, 20))
    pitch, d = 20, 14.5
    x0, y0 = C - 5 * pitch, C - 7 * pitch
    hour = "([IS_24_HOUR_MODE] ? [HOUR_0_23] : [HOUR_1_12])"
    hval = lambda st: st["h24"] if st["is24"] else st["h12"]
    digits = [("floor(%s / 10)" % hour, lambda st: hval(st) // 10), ("(%s %% 10)" % hour, lambda st: hval(st) % 10),
              ("[MINUTE_TENS_DIGIT]", lambda st: st["m"] // 10), ("[MINUTE_UNITS_DIGIT]", lambda st: st["m"] % 10)]
    origins = [(0, 0), (6, 0), (0, 8), (6, 8)]

    unlit_rows = []
    for row in range(15):
        if row == 7:
            continue
        shapes = [Circle(x0 + c * pitch, y0 + row * pitch, 9, fill=WHITE) for c in range(11) if c != 5]
        wave = Dyn("%d + 150 * clamp(1 - abs(%d - [SECOND_MILLISECOND] * 15), 0, 1)" % (GHOST, row),
                   lambda st, r=row: GHOST + 150 * max(0, min(1, 1 - abs(r - st["sms"] * 15))))
        unlit_rows.append(Draw(shapes, alpha=wave))
    lit = []
    for (cx, ry), (dexpr, dfn) in zip(origins, digits):
        for r in range(7):
            for c in range(5):
                mask = sum(1 << k for k in range(10) if GLYPHS[k][r][c] == "1")
                if not mask:
                    continue
                alpha = 255 if mask == 1023 else Dyn(
                    "floor(%d / pow(2, %s)) %% 2 == 1 ? 255 : 0" % (mask, dexpr),
                    lambda st, m=mask, f=dfn: 255 if (m >> f(st)) & 1 else 0)
                lit.append(dot(x0 + (cx + c) * pitch, y0 + (ry + r) * pitch, d, alpha=alpha, scale_amb=0.62))

    blink = Dyn("[SECOND] % 2 == 0 ? 255 : 50", lambda st: 255 if st["s"] % 2 == 0 else 50)
    # Comet ring: 60 dots with a fading tail; the ring glides continuously with the seconds.
    comet = []
    for k in range(60):
        x, y = ring_xy(213, -k * 6)
        if k == 0:
            comet.append(Circle(x, y, 9, fill=ACCENT))
        else:
            a = max(40, int(240 * (1 - k / 22) ** 1.4)) if k < 22 else 40
            comet.append(Circle(x, y, 5.2 if k < 8 else 4.4, fill="#%02XFFFFFF" % a))
    spin = Transform("angle", Dyn("[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6))

    def glyph_bar(x, source, pyval, launch):
        """Ten Glyph-style capsules: full ones white, the one being filled in the accent, the rest a dim track."""
        segs = []
        for i in range(10):
            y = C + 62 - i * 14
            lvl = (i + 1) * 10
            segs.append(Draw([RRect(x - 3.5, y - 5.5, 7, 11, 3.5, fill="#40FFFFFF")]))
            segs.append(Draw([RRect(x - 3.5, y - 5.5, 7, 11, 3.5, fill=WHITE)],
                             alpha=Dyn("%s >= %d ? 255 : 0" % (source, lvl),
                                       lambda st, l=lvl: 255 if pyval(st) >= l else 0)))
            segs.append(Draw([RRect(x - 3.5, y - 5.5, 7, 11, 3.5, fill=ACCENT)],
                             alpha=Dyn("(%s >= %d && %s < %d) ? 255 : 0" % (source, lvl - 10, source, lvl),
                                       lambda st, l=lvl: 255 if l - 10 <= pyval(st) < l else 0)))
        return Group(segs, amb=0, launch=launch)

    unlit_group = Group(unlit_rows, amb=0)
    nodes = [
        BoolConfig("texture", [Image("matrix_field", os.path.join(res, "matrix_field.png"), amb=0)], []),
        Group([Draw(comet)], name="comet_ring", angle=spin, amb=0),
        glyph_bar(50, "clamp([STEP_PERCENT], 0, 100)", lambda st: st["step_pct"], None),
        glyph_bar(400, "[BATTERY_PERCENT]", lambda st: st["battery"], "BATTERY_STATUS"),
        Text(28, C + 72, 44, 14, "geist_medium", 9, Txt("STEP"), alpha=170, amb=0, spacing=0.1),
        Text(378, C + 72, 44, 14, "geist_medium", 9, Txt("BATT"), alpha=170, amb=0, spacing=0.1),
        Group([unlit_group, Group(lit),
               BoolConfig("aod_accent", [dot(C, C, d, color=ACCENT, alpha=blink, amb=255)],
                          [dot(C, C, d, color=ACCENT, alpha=blink, amb=0)])], name="matrix", gyro=GYRO),
        box_slot(0, "slot_top", C + 8, 34, 96, 40, None, None, "DAY_AND_DATE", "SHORT_TEXT", value_size=16, amb=100),
        box_slot(1, "slot_bottom", C - 60, 374, 120, 40, MONEY_TAP_TODAY, "RANGED_VALUE", "DAY_AND_DATE",
                 "SHORT_TEXT", value_size=16, amb=100),
        weather_glyph(C - 82, 54),
    ]
    configs = [color_config("accent", "accent_label", ACCENTS), bool_config("texture", "texture_label"),
               bool_config("aod_accent", "aod_accent_label")]
    for n, off in zip(nodes, [0.0, 0.05, 0.15, 0.15, 0.15, 0.15, 0.45, 0.3, 0.3, 0.3]):
        stagger(n, off)
    stagger(unlit_group, 0.2)
    flavors = [("0", "flavor_signal", [("accent", "0"), ("texture", "TRUE"), ("aod_accent", "TRUE")]),
               ("1", "flavor_mono", [("accent", "3"), ("texture", "FALSE"), ("aod_accent", "FALSE")]),
               ("2", "flavor_glyph", [("accent", "2"), ("texture", "TRUE"), ("aod_accent", "TRUE")])]
    return nodes, configs, flavors


# =====================================================================
# Shared bits for the analog family
# =====================================================================
def const_angle(deg):
    return Transform("angle", Dyn(fmt(deg), lambda st, d=deg: d))


def skeleton_hands(hour_len=104, min_len=166, hw=15, mw=12):
    hour = Transform("angle", Dyn("([HOUR_0_11] + [MINUTE] / 60) * 30", lambda st: (st["h11"] + st["m"] / 60) * 30))
    minute = Transform("angle", Dyn("([MINUTE] + [SECOND_MILLISECOND] / 60) * 6",
                                    lambda st: (st["m"] + st["sms"] / 60) * 6))
    return [
        Draw([RRect(C - hw / 2, C - hour_len, hw, hour_len + 16, hw / 2, stroke=WHITE, sw=2.6),
              RRect(C - 2, C - hour_len + 8, 4, 28, 2, fill=WHITE)], angle=hour),
        Draw([RRect(C - mw / 2, C - min_len, mw, min_len + 18, mw / 2, stroke=WHITE, sw=2.4),
              RRect(C - 1.8, C - min_len + 8, 3.6, 34, 1.8, fill=WHITE)], angle=minute),
    ]


DATE_TXT = Txt("%s %s", [Dyn("[DAY_OF_WEEK_S]", lambda st: st["dow_s"]), Dyn("[DAY]", lambda st: st["day"])],
               upper=True)
FLAVORS_2 = [("0", "flavor_signal", [("accent", "0"), ("aod_accent", "TRUE")]),
             ("1", "flavor_mono", [("accent", "3"), ("aod_accent", "FALSE")]),
             ("2", "flavor_amber", [("accent", "1"), ("aod_accent", "TRUE")])]


def accent_dot(nodes_on, nodes_off_amb):
    return BoolConfig("aod_accent", nodes_on, nodes_off_amb)


# =====================================================================
# DIAL - the dials turn, the index stays. Hours, minutes and seconds are
# three concentric rings gliding under a fixed loupe at 12 o'clock.
# =====================================================================
def dial(res):
    texture(os.path.join(res, "dial_texture.png"), paint_dot_field(88, 9, 1.7, 34, 10))

    def near(pos, k, per, width):
        """0..1: how close label value k is to the loupe (12 o'clock) on a ring of `per` units."""
        expr, fn = pos
        e = "clamp(1 - abs((%s - %s + %s) %% %s - %s) / %s, 0, 1)" % (
            expr, fmt(k), fmt(per * 1.5), fmt(per), fmt(per / 2), fmt(width))
        f = lambda st: max(0.0, min(1.0, 1 - abs((fn(st) - k + per * 1.5) % per - per / 2) / width))
        return e, f

    def ring(name, r, values, per, pos, rot_expr, rot_fn, small, big, ticks, amb_labels, big_color=WHITE, dur=None):
        """A rotating ring whose labels stay upright (counter-rotated, like Orbit) and swell to `big`
        size as they pass under the loupe. small/big: (family, size, max alpha)."""
        rot = Transform("angle", Dyn("%s * -1" % rot_expr, lambda st: -rot_fn(st)), dur,
                        "EASE_IN_OUT" if dur else "LINEAR", "COUNTER_CLOCKWISE" if dur else None)
        up = lambda: Transform("angle", Dyn(rot_expr, rot_fn), dur, "EASE_IN_OUT" if dur else "LINEAR",
                               "CLOCKWISE" if dur else None)
        labels = []
        for k, txt in values:
            ang = k / per * 360
            x, y = ring_xy(r, ang)
            e, f = near(pos, k, per, per / 22)
            sf, ss, sa = small
            # labels fade out as they slide under the window, where the fixed readout takes over
            labels.append(Text(x - ss * 1.4, y - ss * 0.8, ss * 2.8, ss * 1.6, sf, ss, Txt(txt),
                               alpha=Dyn("%d * (1 - %s)" % (sa, e), lambda st, f=f: sa * (1 - f(st))), angle=up()))
        return Group([Draw(ticks, amb=0), Group(labels, amb=amb_labels)], name=name, angle=rot)

    hpos = ("([HOUR_0_11] + [MINUTE] / 60)", lambda st: st["h11"] + st["m"] / 60)
    mpos = ("([MINUTE] + [SECOND_MILLISECOND] / 60)", lambda st: st["m"] + st["sms"] / 60)
    spos = ("[SECOND_MILLISECOND]", lambda st: st["sms"])

    # Hours: dotted outer track, Geist Pixel numerals.
    hticks = [Circle(*ring_xy(214, i * 2.5), 2.0 if i % 12 else 4.2, fill="#4DFFFFFF" if i % 12 else "#CCFFFFFF")
              for i in range(144)]
    hours = ring("hour_ring", 186, [(k, "%d" % (k or 12)) for k in range(12)], 12, hpos,
                 "([HOUR_0_11] + [MINUTE] / 60 + [SECOND] / 3600) * 30",
                 lambda st: (st["h11"] + st["m"] / 60 + st["sms"] / 3600) * 30,
                 ("geistpixel_circle", 22, 150), None, hticks, 210)
    # Minutes: fine tick track (majors every 5), mono numerals.
    mticks = []
    for i in range(120):
        ang = i * 3
        major, mid = i % 10 == 0, i % 2 == 0
        x1, y1 = ring_xy(161, ang)
        x2, y2 = ring_xy(161 - (9 if major else 5 if mid else 3), ang)
        mticks.append(Line(x1, y1, x2, y2, WHITE if major else "#8CFFFFFF" if mid else "#40FFFFFF",
                           1.8 if major else 1.1))
    minutes = ring("minute_ring", 136, [(k * 5, "%02d" % (k * 5)) for k in range(12)], 60, mpos,
                   "([MINUTE] + [SECOND_MILLISECOND] / 60) * 6", lambda st: (st["m"] + st["sms"] / 60) * 6,
                   ("geistmono_medium", 12, 130), None, mticks, 150)
    # Seconds: a ring of dots, every fifth one brighter; labels every 10 s.
    sticks = [Circle(*ring_xy(113, i * 6), 2.0 if i % 5 else 3.2, fill="#59FFFFFF" if i % 5 else "#D9FFFFFF")
              for i in range(60)]
    seconds = ring("second_ring", 99, [(k * 10, "%02d" % (k * 10)) for k in range(6)], 60, spos,
                   "[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6,
                   ("geistmono_medium", 9, 110), None, sticks, 0)

    hair = Draw([Circle(C, C, 2 * 168, stroke="#1FFFFFFF", sw=1), Circle(C, C, 2 * 124, stroke="#1FFFFFFF", sw=1)],
                amb=0)
    # The window over 12 o'clock, one cell per ring; the rings slide underneath and each cell holds a
    # fixed, centred readout. Styles: aperture (curved wedge), brackets (spotlight), chamfer (cutout).
    style = DIAL_WINDOW
    div1, div2 = C - 166, C - 122
    win = []
    if style == "aperture":
        al = 11.5
        r0, r1 = 92, 221
        win.append(Draw([Arc(C, C, (r0 + r1) / 2, -al, al, "#F2000000", r1 - r0, "BUTT")]))
        win.append(Draw([Arc(C, C, r1, -al, al, WHITE, 1.4, "BUTT"), Arc(C, C, r0, -al, al, WHITE, 1.4, "BUTT"),
                         Line(*ring_xy(r0, -al), *ring_xy(r1, -al), WHITE, 1.4),
                         Line(*ring_xy(r0, al), *ring_xy(r1, al), WHITE, 1.4),
                         Arc(C, C, 166, -al, al, "#59FFFFFF", 1, "BUTT"), Arc(C, C, 122, -al, al, "#59FFFFFF", 1, "BUTT")],
                        amb=150))
        cells = [(C - 40, 8, 80, 48), (C - 34, 59, 68, 44), (C - 30, 103, 60, 30)]
    elif style == "brackets":
        # Spotlight: everything outside the window is dimmed by a scrim; four dot brackets frame it.
        lx, lw, ly, lh = C - 38, 76, 8, 132
        win.append(Draw([Arc(C, C, 156, 11, 349, "#8C000000", 132, "BUTT")], amb=0))
        dots_ = []
        for cx_, cy_, sx, sy in ((lx, ly, 1, 1), (lx + lw, ly, -1, 1), (lx, ly + lh, 1, -1), (lx + lw, ly + lh, -1, -1)):
            for i in range(3):
                dots_.append(Circle(cx_ + sx * i * 5, cy_, 3, fill=WHITE))
                if i:
                    dots_.append(Circle(cx_, cy_ + sy * i * 5, 3, fill=WHITE))
        for y in (div1, div2):
            dots_ += [Circle(lx + 2, y, 2, fill="#80FFFFFF"), Circle(lx + lw - 2, y, 2, fill="#80FFFFFF")]
        win.append(Draw(dots_, amb=150))
        cells = [(lx, ly + 2, lw, div1 - ly - 2), (lx, div1, lw, div2 - div1), (lx, div2, lw, ly + lh - div2)]
    else:   # chamfer
        lx, lw, ly, lh, ch = C - 38, 76, 8, 132, 14
        win.append(Draw([RRect(lx, ly, lw, lh, 0, fill="#F2000000")]))
        win.append(Draw([Line(lx, ly, lx + lw - ch, ly, WHITE, 1.4), Line(lx + lw - ch, ly, lx + lw, ly + ch, WHITE, 1.4),
                         Line(lx + lw, ly + ch, lx + lw, ly + lh, WHITE, 1.4),
                         Line(lx + lw, ly + lh, lx + 22, ly + lh, WHITE, 1.4),
                         Line(lx, ly, lx, ly + lh - 18, WHITE, 1.4),
                         Line(lx + 14, div1, lx + lw, div1, "#59FFFFFF", 1),
                         Line(lx + 14, div2, lx + lw, div2, "#59FFFFFF", 1)], amb=150))
        for (txt, y0, y1) in (("H", ly, div1), ("M", div1, div2), ("S", div2, ly + lh)):
            win.append(Text(lx + 3, y0 + 3, 12, 12, "geistmono_medium", 8, Txt(txt), alpha=140, amb=0))
        cells = [(lx + 6, ly + 2, lw - 6, div1 - ly - 2), (lx + 6, div1, lw - 6, div2 - div1),
                 (lx + 6, div2, lw - 6, ly + lh - div2)]
    readout = [
        Clock(*cells[0], "hh", "geistpixel_circle", 34, amb=255),
        Clock(*cells[1], "mm", "geistmono_medium", 24, amb=220),
        Clock(*cells[2], "ss", "geistmono_medium", 15, color=ACCENT if style != "brackets" else WHITE, amb=0),
    ]
    date = Text(C - 60, C - 62, 120, 18, "geistmono_medium", 13, DATE_TXT, alpha=200, amb=150, spacing=0.12,
                launch="CALENDAR")
    slots = [
        box_slot(0, "slot_left", C - 80, C - 30, 76, 46, MONEY_TAP_TODAY, "RANGED_VALUE", "STEP_COUNT", "SHORT_TEXT",
                 value_size=17, amb=120),
        box_slot(1, "slot_right", C + 4, C - 30, 76, 46, CRAFT_PENDING, "SHORT_TEXT", "WATCH_BATTERY",
                 "RANGED_VALUE", value_size=17, amb=120),
        box_slot(2, "slot_bottom", C - 55, C + 26, 110, 40, STRUCTURED_NEXT, "SHORT_TEXT", "NEXT_EVENT",
                 "SHORT_TEXT", value_size=14, amb=120),
    ]
    nodes = [
        Image("dial_texture", os.path.join(res, "dial_texture.png"), amb=0),
        hair, seconds, minutes, hours, Group(win, name="window"), *readout, date, *slots,
    ]
    # Power-down: texture and seconds go first, then minute ticks, then hours settle; loupe stays.
    for n, off in zip(nodes, [0.0, 0.05, 0.0, 0.2, 0.4, 0.55, 0.6, 0.5, 0.0, 0.3, 0.3, 0.3, 0.3]):
        stagger(n, off)
    configs = [color_config("accent", "accent_label", ACCENTS)]
    return nodes, configs, [(i, n, [o for o in opts if o[0] == "accent"]) for i, n, opts in FLAVORS_2]


# =====================================================================
# GLOW - a Glyph-light analog: hands are lines of glowing dots, the
# seconds are a comet on a ring of ghost dots, Glyph strips for data.
# =====================================================================
def glow(res):
    R = 206
    # Ghost ring; a light sweep runs round it in the first second of every minute.
    ring = []
    for k in range(60):
        x, y = ring_xy(R, k * 6)
        base = 70 if k % 5 == 0 else 34
        sweep = Dyn("%d + 185 * clamp(1 - abs([SECOND_MILLISECOND] * 60 - %d) / 5, 0, 1)" % (base, k),
                    lambda st, b=base, k=k: b + 185 * max(0, min(1, 1 - abs(st["sms"] * 60 - k) / 5)))
        ring.append(dot(x, y, 6.5 if k % 5 == 0 else 4.6, alpha=sweep))
    hour_dots = Group([dot(*ring_xy(R, k * 30), 6.5, alpha=110) for k in range(12)], alpha=0, amb=255)

    comet = [Circle(C, C - R, 12, fill=ACCENT)]
    for i in range(1, 16):
        x, y = ring_xy(R, -i * 2.6)
        a = int(230 * (1 - i / 16) ** 1.6)
        comet.append(Circle(x, y, max(3.0, 8.5 - i * 0.35), fill="#%02XFFFFFF" % a))
    spin = Transform("angle", Dyn("[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6))

    def dot_hand(r0, r1, step, d, transform, name, amb):
        halos, cores = [], []
        r = r0
        while r <= r1:
            halos.append(Circle(C, C - r, d * 2.3, fill="#24FFFFFF"))
            cores.append(Circle(C, C - r, d, fill=WHITE))
            r += step
        return Group([Draw(halos, amb=0), Draw(cores)], name=name, angle=transform, amb=amb)

    hour = Transform("angle", Dyn("([HOUR_0_11] + [MINUTE] / 60) * 30", lambda st: (st["h11"] + st["m"] / 60) * 30))
    minute = Transform("angle", Dyn("([MINUTE] + [SECOND_MILLISECOND] / 60) * 6",
                                    lambda st: (st["m"] + st["sms"] / 60) * 6))

    def strip(a0, a1, source, pyval, launch, label, lx):
        track = Arc(C, C, 178, a0, a1, "#2EFFFFFF", 5)
        frac = "clamp(%s, 0, 100) / 100" % source
        fill = Arc(C, C, 178, a0, Dyn("%s + %s * %s" % (fmt(a0), fmt(a1 - a0), frac),
                                      lambda st: a0 + (a1 - a0) * max(0, min(100, pyval(st))) / 100), WHITE, 5)
        lbl = Text(lx, C - 8, 46, 16, "geist_medium", 9, Txt(label), alpha=150, spacing=0.12)
        return Group([Draw([track]), Draw([fill]), lbl], amb=0, launch=launch)

    nodes = [
        Group(ring, name="ghost_ring", amb=0),
        hour_dots,
        Group([strip(232, 308, "[STEP_PERCENT]", lambda st: st["step_pct"], None, "STEP", 46),
               strip(128, 52, "[BATTERY_PERCENT]", lambda st: st["battery"], "BATTERY_STATUS", "BATT", 358)],
              name="strips", gyro=GYRO_BACK),
        Text(C - 60, C + 66, 120, 18, "geistmono_medium", 13, DATE_TXT, alpha=190, amb=140, spacing=0.12,
             launch="CALENDAR"),
        box_slot(0, "slot_top", C - 60, 78, 120, 44, STRUCTURED_NEXT, "SHORT_TEXT", "NEXT_EVENT", "SHORT_TEXT",
                 value_size=15, amb=120),
        box_slot(1, "slot_bottom", C - 50, 330, 100, 44, MONEY_TAP_TODAY, "RANGED_VALUE", "HEART_RATE",
                 "SHORT_TEXT", value_size=17, amb=120),
        dot_hand(22, 100, 12.5, 8, hour, "hour_hand", 255),
        dot_hand(22, 172, 11.5, 6.5, minute, "minute_hand", 255),
        Group([Draw(comet)], name="comet", angle=spin, amb=0),
        Draw([Circle(C, C, 16, stroke=WHITE, sw=2)]),
        accent_dot([Draw([Circle(C, C, 8, fill=ACCENT)])], [Draw([Circle(C, C, 8, fill=ACCENT)], amb=0)]),
    ]
    for n, off in zip(nodes, [0.0, 0.3, 0.1, 0.3, 0.35, 0.35, 0.55, 0.5, 0.0, 0.6, 0.6]):
        stagger(n, off)
    configs = [color_config("accent", "accent_label", ACCENTS), bool_config("aod_accent", "aod_accent_label")]
    return nodes, configs, FLAVORS_2


# =====================================================================
# MOVEMENT - a skeleton dot movement: gears that really turn, a ticking
# escape wheel, a swinging balance and a mainspring that is the battery.
# =====================================================================
def gear(cx, cy, r, rot, spokes=3, tooth=3.2, alpha_hex="B3", amb=0, extra=()):
    pad = 8
    w = 2 * r + 2 * pad
    L = r + pad
    n = max(10, int(2 * math.pi * r / 7.5))
    col = "#%sFFFFFF" % alpha_hex
    shapes = [Circle(L + r * math.sin(2 * math.pi * k / n), L - r * math.cos(2 * math.pi * k / n), tooth, fill=col)
              for k in range(n)]
    shapes.append(Circle(L, L, 2 * r - 9, stroke=col, sw=1.4))
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        shapes.append(Line(L + 6 * math.sin(a), L - 6 * math.cos(a), L + (r - 6) * math.sin(a),
                           L - (r - 6) * math.cos(a), col, 1.6))
    shapes.append(Circle(L, L, 9, stroke=col, sw=1.6))
    shapes += [s(L) for s in extra]
    return Draw(shapes, cx - L, cy - L, w, w, angle=rot, amb=amb)


def movement(res):
    texture(os.path.join(res, "movement_ticks.png"), paint_ticks(219, 120, 5, 10, 13, 1.0, 2.6, 100, 255))
    t = "[SECOND_MILLISECOND]"
    centre_wheel = gear(C, C, 46, Transform("angle", Dyn("([MINUTE] + %s / 60) * 6" % t,
                                                         lambda st: (st["m"] + st["sms"] / 60) * 6)), spokes=4)
    # Small seconds on the fourth wheel: one turn a minute, accent pointer dot on its rim.
    sec_extra = (lambda L: Circle(L, L - 30, 7, fill=ACCENT),)
    fourth = gear(C - 72, C + 26, 30, Transform("angle", Dyn("%s * -6" % t, lambda st: -st["sms"] * 6)), spokes=3,
                  extra=sec_extra, alpha_hex="CC")
    third = gear(C - 34, C - 62, 24, Transform("angle", Dyn("([MINUTE] * 60 + %s) * -0.6" % t,
                                                            lambda st: -(st["m"] * 60 + st["sms"]) * 0.6)), spokes=3)
    escape = gear(C + 54, C + 58, 18, Transform("angle", Dyn("floor(%s * 5) * 7.2" % t,
                                                             lambda st: math.floor(st["sms"] * 5) * 7.2)),
                  spokes=5, tooth=2.8)
    # Balance wheel: swings +-150 degrees 2.5 times a second; drawn under a fixed bridge.
    bx, by, br = C, C + 98, 40
    swing = Transform("angle", Dyn("150 * sin(%s * 15.708)" % t, lambda st: 150 * math.sin(st["sms"] * 15.708)))
    bal = [Arc(br + 6, br + 6, br, 0, 360, "#E6FFFFFF", 2.6, dots=28)]
    for k in range(4):
        a = math.pi / 2 * k
        bal.append(Line(br + 6, br + 6, br + 6 + (br - 3) * math.sin(a), br + 6 - (br - 3) * math.cos(a), WHITE, 1.6))
        bal.append(Circle(br + 6 + br * math.sin(a + 0.4), br + 6 - br * math.cos(a + 0.4), 5, fill=WHITE))
    balance = Draw(bal, bx - br - 6, by - br - 6, 2 * br + 12, 2 * br + 12, angle=swing, amb=0)
    hair = Draw([Circle(bx, by, d, stroke="#40FFFFFF", sw=1) for d in (14, 22, 30, 38)], amb=0)
    bridge = Draw([RRect(bx - 70, by - 9, 140, 18, 9, stroke="#B3FFFFFF", sw=2),
                   Circle(bx - 58, by, 6, stroke="#B3FFFFFF", sw=1.6), Circle(bx + 58, by, 6, stroke="#B3FFFFFF", sw=1.6)],
                  amb=0)
    jewel = Draw([Circle(bx, by, 9, fill=ACCENT), Circle(bx, by, 3.4, fill="#FF000000")], amb=0)

    # Mainspring barrel = battery: the accent arc is how much power is left.
    px, py, pr = C + 72, C - 58, 36
    barrel_rot = Transform("angle", Dyn("([HOUR_0_11] * 60 + [MINUTE]) * -0.5",
                                        lambda st: -(st["h11"] * 60 + st["m"]) * 0.5))
    barrel = gear(px, py, pr, barrel_rot, spokes=0, tooth=2.6, alpha_hex="80")
    power = Draw([Arc(px, py, pr - 9, 0, Dyn("[BATTERY_PERCENT] * 3.6", lambda st: st["battery"] * 3.6), ACCENT, 3.2)],
                 amb=0, launch="BATTERY_STATUS")
    pwr_lbl = Text(px - 30, py - 8, 60, 16, "geistmono_medium", 10,
                   Txt("%s", [Dyn("[BATTERY_PERCENT]", lambda st: st["battery"])]), alpha=200, amb=0)

    indices = []
    for k in range(12):
        x, y = ring_xy(196, k * 30)
        if k % 3 == 0:
            indices.append(Draw([RRect(-4, -12, 8, 24, 4, fill=WHITE)], x - 4, y - 12, 8, 24, angle=const_angle(k * 30)))
        else:
            indices.append(dot(x, y, 7))
    move = Group([centre_wheel, third, fourth, escape, hair, balance, bridge, jewel, barrel, power, pwr_lbl],
                 name="movement", gyro=GYRO_BACK)
    nodes = [
        Image("movement_ticks", os.path.join(res, "movement_ticks.png"), amb=90),
        Group(indices, name="indices", amb=200),
        move,
        box_slot(0, "slot_top", C - 60, 66, 120, 40, STRUCTURED_NEXT, "SHORT_TEXT", "NEXT_EVENT", "SHORT_TEXT",
                 value_size=14, amb=120),
        box_slot(1, "slot_left", C - 172, C - 22, 74, 44, MONEY_TAP_TODAY, "RANGED_VALUE", "STEP_COUNT",
                 "SHORT_TEXT", value_size=15, amb=120),
        box_slot(2, "slot_right", C + 98, C - 22, 74, 44, CRAFT_PENDING, "SHORT_TEXT", "HEART_RATE", "SHORT_TEXT",
                 value_size=15, amb=120),
        Text(C - 50, C + 148, 100, 16, "geistmono_medium", 11, DATE_TXT, alpha=170, amb=130, spacing=0.12,
             launch="CALENDAR"),
        *skeleton_hands(110, 172),
        Draw([Circle(C, C, 16, fill=WHITE)]),
        accent_dot([Draw([Circle(C, C, 8, fill=ACCENT)])], [Draw([Circle(C, C, 8, fill=ACCENT)], amb=0)]),
    ]
    for n, off in zip(nodes, [0.3, 0.35, 0.0, 0.3, 0.3, 0.3, 0.35, 0.55, 0.55, 0.6, 0.6]):
        stagger(n, off)
    configs = [color_config("accent", "accent_label", ACCENTS), bool_config("aod_accent", "aod_accent_label")]
    return nodes, configs, FLAVORS_2


FACES = {
    "orbit": dict(build=orbit, label="Nothing Orbit", clock="DIGITAL"),
    "lunar": dict(build=lunar, label="Nothing Lunar", clock="ANALOG"),
    "matrix": dict(build=matrix, label="Nothing Matrix", clock="DIGITAL"),
    "dial": dict(build=dial, label="Nothing Dial", clock="ANALOG"),
    "glow": dict(build=glow, label="Nothing Glow", clock="ANALOG"),
    "movement": dict(build=movement, label="Nothing Movement", clock="ANALOG"),
}


def res_dir(key):
    return os.path.join(ROOT, "faces", key, "src", "main", "res")


def build(key):
    res = res_dir(key)
    os.makedirs(os.path.join(res, "drawable-nodpi"), exist_ok=True)
    return FACES[key]["build"](os.path.join(res, "drawable-nodpi"))


def write_faces():
    for key, face in FACES.items():
        res = res_dir(key)
        for sub in ("raw", "values"):
            os.makedirs(os.path.join(res, sub), exist_ok=True)
        nodes, configs, flavors = build(key)
        with open(os.path.join(res, "raw", "watchface.xml"), "w") as f:
            f.write(watchface_xml(nodes, configs, face["clock"], flavors))
        strings = {"app_name": face["label"], **STRINGS}
        with open(os.path.join(res, "values", "strings.xml"), "w") as f:
            f.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n%s</resources>\n' % "".join(
                '    <string name="%s">%s</string>\n' % (k, v) for k, v in strings.items()))
        print("wrote", key)


if __name__ == "__main__":
    write_faces()
