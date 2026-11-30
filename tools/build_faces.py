#!/usr/bin/env python3
"""The three Nothing OS 5.0 faces. Writes faces/*/src/main/res/{raw/watchface.xml, values/strings.xml,
drawable-nodpi/*.png textures}. Previews: tools/render_previews.py (same model)."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image as PILImage, ImageDraw  # noqa: E402
from wff import (C, H, W, Arc, ArcText, BoolConfig, Circle, Clock, Draw, Dyn, Group, Image, Line, RRect,  # noqa: E402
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
    "twinkle_label": "Twinkling stars", "texture_label": "Dot texture",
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
def moon_nodes(cx, cy, radius, pitch, d):
    rnd = random.Random(7)
    lit_dots, unlit_dots = [], []
    pos = "[MOON_PHASE_POSITION]"
    n = int(radius / pitch)
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            u, v = ix * pitch / radius, iy * pitch / radius
            if u * u + v * v > 1.0:
                continue
            sq = math.sqrt(max(0.0, 1 - v * v))
            shade = 255 - int(rnd.random() ** 3 * 120)       # dimmer dots read as maria / craters
            if math.hypot(u + 0.3, v + 0.25) < 0.28 or math.hypot(u - 0.25, v - 0.35) < 0.18:
                shade = min(shade, 150)
            expr = ("%s < 14.765 ? (%s >= %s * cos(%s * 0.21277) ? %d : 0) : (%s <= %s * cos(%s * 0.21277) ? %d : 0)"
                    % (pos, fmt(u), fmt(sq), pos, shade, fmt(u), fmt(-sq), pos, shade))

            def fn(st, u=u, sq=sq, shade=shade):
                p = st["moon"] * 0.21277
                lit = (u >= sq * math.cos(p)) if st["moon"] < 14.765 else (u <= -sq * math.cos(p))
                return shade if lit else 0
            x, y = cx + ix * pitch, cy + iy * pitch
            unlit_dots.append(Circle(x, y, d, fill="#24FFFFFF"))
            lit_dots.append(dot(x, y, d, alpha=Dyn(expr, fn)))
    return Group([Draw(unlit_dots, amb=0), Group(lit_dots, amb=120)], name="moon", gyro=GYRO_BACK)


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

    # Night sky: a baked field of ~300 faint stars plus twinkling glints, slowly turning (one turn per
    # 10 min, continuous), with tilt parallax, and a shooting star every 20 s. All off in always-on.
    rnd = random.Random(42)

    def clear(x, y, pad=0):
        r = math.hypot(x - C, y - C)
        if r > 150 or (y > C + 50 and abs(r - 121) < 13) or (abs(x - C) < 72 and C + 56 < y < C + 80):
            return False                      # keep the weekday arc and the phase name legible
        return all(math.hypot(x - sx, y - sy) > 40 + pad for sx, sy in ((C - 108, C), (C + 108, C)))

    def paint_sky(g, k):
        sky = random.Random(9)
        n = 0
        while n < 320:
            r, a = 150 * math.sqrt(sky.random()), sky.uniform(0, 360)
            x, y = ring_xy(r, a)
            if not clear(x, y, -12):
                continue
            # a faint diagonal "milky way" band gets extra, finer stars
            band = abs((x - C) * 0.6 - (y - C) * 0.8) < 26
            if not band and sky.random() < 0.45:
                continue
            sz = sky.choice([0.9, 1.1, 1.3, 1.3, 1.6, 2.0]) * (0.8 if band else 1)
            al = int(min(230, 40 + sky.random() ** 2.2 * 200))
            g.ellipse([(x - sz) * k, (y - sz) * k, (x + sz) * k, (y + sz) * k], fill=(255, 255, 255, al))
            n += 1

    texture(os.path.join(res, "lunar_sky.png"), paint_sky)
    twinklers, glints = [], []
    while len(twinklers) < 26:
        r, a = rnd.uniform(40, 148), rnd.uniform(0, 360)
        x, y = ring_xy(r, a)
        if not clear(x, y):
            continue
        f, ph = rnd.uniform(0.5, 1.6), rnd.uniform(0, 6.28)
        base, amp = rnd.randint(30, 70), rnd.randint(120, 185)
        tw = Dyn("%d + %d * abs(sin([SECOND_MILLISECOND] * %s + %s))" % (base, amp, fmt(f), fmt(ph)),
                 lambda st, b=base, am=amp, f=f, ph=ph: b + am * abs(math.sin(st["sms"] * f + ph)))
        if len(glints) < 7 and r > 70:          # brighter stars with a soft halo
            glints.append(Draw([Circle(x, y, 11, fill="#26FFFFFF"), Circle(x, y, 3.6, fill=WHITE)], alpha=tw))
        else:
            twinklers.append(dot(x, y, rnd.choice([2.2, 2.6, 3.0]), alpha=tw))
    turn = Transform("angle", Dyn("([MINUTE] % 10 * 60 + [SECOND_MILLISECOND]) * 0.6",
                                  lambda st: ((st["m"] % 10) * 60 + st["sms"]) * 0.6))
    sky = Group([Image("lunar_sky", os.path.join(res, "lunar_sky.png")),
                 BoolConfig("twinkle", [Group(twinklers + glints)], [])], name="sky", angle=turn)
    # Shooting star: a short bright head and a longer dim tail sliding along a big off-centre arc.
    ph = "([SECOND_MILLISECOND] % 20)"
    pyph = lambda st: st["sms"] % 20
    mcx, mcy, mr = C - 330, C - 420, 520           # path: upper right, falling toward the centre
    head = lambda st: 122 + pyph(st) * 18
    hexpr = "122 + %s * 18" % ph
    meteor = Group([
        Draw([Arc(mcx, mcy, mr, Dyn(hexpr + " - 7", lambda st: head(st) - 7), Dyn(hexpr, head), "#66FFFFFF", 1.2)]),
        Draw([Arc(mcx, mcy, mr, Dyn(hexpr + " - 2", lambda st: head(st) - 2), Dyn(hexpr, head), WHITE, 2.0)]),
    ], name="meteor", alpha=Dyn("%s < 1.1 ? 255 * (1 - %s / 1.1) : 0" % (ph, ph),
                                lambda st: 255 * (1 - pyph(st) / 1.1) if pyph(st) < 1.1 else 0))
    nodes.append(Group([sky, BoolConfig("twinkle", [meteor], [])], name="night", amb=0, gyro=GYRO_BACK))
    nodes.append(moon_nodes(C, C - 2, 58, 7.25, 5.0))
    nodes.append(Text(C - 70, C + 60, 140, 16, "geistmono_medium", 9.5,
                      Txt("%s", [Dyn("[MOON_PHASE_TYPE_STRING]", lambda st: "Waxing gibbous")], upper=True),
                      alpha=110, amb=80, spacing=0.12))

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
    configs = [color_config("accent", "accent_label", ACCENTS), bool_config("twinkle", "twinkle_label"),
               bool_config("aod_accent", "aod_accent_label")]
    offs = [0.3, 0.2, 0.25, 0.2, 0.25, 0.0, 0.4, 0.1, 0.2, 0.25, 0.3, 0.3, 0.3, 0.3, 0.35, 0.55, 0.55, 0.55, 0.55, 0.0]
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


FACES = {
    "orbit": dict(build=orbit, label="Nothing Orbit", clock="DIGITAL"),
    "lunar": dict(build=lunar, label="Nothing Lunar", clock="ANALOG"),
    "matrix": dict(build=matrix, label="Nothing Matrix", clock="DIGITAL"),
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
