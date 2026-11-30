#!/usr/bin/env python3
"""Generates the three Nothing-style faces (watchface.xml + strings) and preview SVGs.

Usage: python3 tools/build_faces.py            # writes faces/*/src/main/res/raw/watchface.xml
       python3 tools/render_previews.py        # renders PNG/GIF previews from the same model
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from wff import (C, RED, WHITE, Clock, Dot, Dyn, Group, Raw, Rotor, SweepTick, Text, Tick,
                 complication_slot, fmt, ring_xy, svg_color, watchface_xml, _svg_text)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UNLIT = 36          # 14 % white, the Glyph "off" dot
SECONDARY = 128     # 50 % white
MONEY_TAP_TODAY = "app.moneytap/app.moneytap.wear.complications.TodayComplication"
MONEY_TAP_LEFT = "app.moneytap/app.moneytap.wear.complications.RemainingComplication"
CRAFT_PENDING = "com.craftonwrist/com.craftonwrist.PendingComplication"

# ---- shared sources ----
SEC = Dyn("[SECOND]", lambda st: st["s"])
DOW = Dyn("[DAY_OF_WEEK_S]", lambda st: st["dow"])
DAY = Dyn("[DAY]", lambda st: st["day"])
MON = Dyn("[MONTH_S]", lambda st: st["mon"])
SWEEP = Dyn("[SECOND_MILLISECOND] * 6", lambda st: st["sms"] * 6)
GYRO = (Dyn("clamp([ACCELEROMETER_ANGLE_X], -30, 30) / 5", lambda st: st["ax"]),
        Dyn("clamp([ACCELEROMETER_ANGLE_Y], -30, 30) / 5", lambda st: st["ay"]))

RANGE_FRAC = ("(([COMPLICATION.RANGED_VALUE_VALUE] - [COMPLICATION.RANGED_VALUE_MIN]) / "
              "([COMPLICATION.RANGED_VALUE_MAX] - [COMPLICATION.RANGED_VALUE_MIN]))")


def comp_text_body(w, h, value_size, title_size, sample, with_bar=True):
    """SHORT_TEXT and RANGED_VALUE renderings for a rectangular slot: value, title, 10-dot bar."""
    vh = h * 0.55

    def texts():
        return "\n".join([
            Text(0, 0, w, vh, "geistmono_medium", value_size, "%s",
                 [Dyn("[COMPLICATION.TEXT]", None)]).xml(),
            Text(0, vh, w, h - vh - (10 if with_bar else 0), "geist_medium", title_size, "%s",
                 [Dyn("[COMPLICATION.TITLE]", None)], alpha=SECONDARY, upper=True, spacing=0.08).xml()])

    bar = []
    n, pitch, d = 10, 9, 5
    x0 = w / 2 - (n - 1) * pitch / 2
    for i in range(n):
        bar.append(Dot(x0 + i * pitch, h - 4, d, alpha=Dyn(
            "%s * %d > %d ? 255 : %d" % (RANGE_FRAC, n, i, UNLIT), None)).xml())
    xml = ('<Complication type="SHORT_TEXT">\n%s\n</Complication>\n'
           '<Complication type="RANGED_VALUE">\n%s\n%s\n</Complication>' % (texts(), texts(), "\n".join(bar)))

    def preview(st, x, y, op=1.0):
        if st["ambient"] and op == 0:
            return ""
        val, title, frac = sample
        s = _svg_text(x, y, w, vh, "geistmono_medium", value_size, WHITE, "CENTER", val, op)
        s += _svg_text(x, y + vh, w, h - vh - 10, "geist_medium", title_size, WHITE, "CENTER", title.upper(), op * 0.5, 0.08)
        if frac is not None:
            for i in range(n):
                lit = frac * n > i
                s += '<circle cx="%s" cy="%s" r="2.5" fill="#fff" opacity="%.2f"/>' % (
                    fmt(x + x0 + i * pitch), fmt(y + h - 4), op * (1 if lit else UNLIT / 255))
        return s
    return xml, preview


def comp_round_body(d, sample):
    """Circular slot: hairline ring, ranged arc, value and title."""
    r = d / 2
    ring = ('<PartDraw x="0" y="0" width="%s" height="%s"><Ellipse x="1" y="1" width="%s" height="%s">'
            '<Stroke color="#2EFFFFFF" thickness="1.5"/></Ellipse></PartDraw>' % (fmt(d), fmt(d), fmt(d - 2), fmt(d - 2)))
    arc = ('<PartDraw x="0" y="0" width="%s" height="%s"><Arc centerX="%s" centerY="%s" width="%s" height="%s" '
           'startAngle="0" endAngle="0"><Stroke color="#FFFFFFFF" thickness="3" cap="ROUND"/>'
           '<Transform target="endAngle" value="%s"/></Arc></PartDraw>'
           % (fmt(d), fmt(d), fmt(r), fmt(r), fmt(d - 3), fmt(d - 3), "clamp(%s, 0, 1) * 360" % RANGE_FRAC))

    def texts():
        return "\n".join([
            Text(4, d * 0.22, d - 8, d * 0.36, "geistmono_medium", 19, "%s", [Dyn("[COMPLICATION.TEXT]", None)]).xml(),
            Text(4, d * 0.56, d - 8, d * 0.2, "geist_medium", 10, "%s", [Dyn("[COMPLICATION.TITLE]", None)],
                 alpha=SECONDARY, upper=True, spacing=0.08).xml()])
    xml = ('<Complication type="SHORT_TEXT">\n%s\n%s\n</Complication>\n'
           '<Complication type="RANGED_VALUE">\n%s\n%s\n%s\n</Complication>' % (ring, texts(), ring, arc, texts()))

    def preview(st, x, y, op=1.0):
        val, title, frac = sample
        s = '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="#fff" stroke-opacity="%.2f" stroke-width="1.5"/>' % (
            fmt(x + r), fmt(y + r), fmt(r - 2), 0.18 * op)
        if frac is not None:
            import math
            rr = r - 1.5
            ang = frac * 2 * math.pi
            ex, ey = x + r + rr * math.sin(ang), y + r - rr * math.cos(ang)
            large = 1 if frac > 0.5 else 0
            s += ('<path d="M %s %s A %s %s 0 %d 1 %s %s" fill="none" stroke="#fff" stroke-width="3" '
                  'stroke-linecap="round" opacity="%.2f"/>' % (fmt(x + r), fmt(y + 1.5), fmt(rr), fmt(rr), large,
                                                             fmt(ex), fmt(ey), op))
        s += _svg_text(x + 4, y + d * 0.22, d - 8, d * 0.36, "geistmono_medium", 19, WHITE, "CENTER", val, op)
        s += _svg_text(x + 4, y + d * 0.56, d - 8, d * 0.2, "geist_medium", 10, WHITE, "CENTER", title.upper(), op * 0.5, 0.08)
        return s
    return xml, preview


def slot(slot_id, name, x, y, w, h, body, default_system, default_type, primary=None, primary_type=None,
         amb_op=0.5, oval=False):
    xml, prev = body
    node = complication_slot(slot_id, name, x, y, w, h, ["SHORT_TEXT", "RANGED_VALUE", "EMPTY"],
                             default_system, default_type, primary, primary_type, xml,
                             amb_alpha=int(255 * amb_op))
    if oval:
        node._xml = node._xml.replace('<BoundingBox x="0" y="0"', '<BoundingOval x="0" y="0"')
    node._svg = lambda st: prev(st, x, y, amb_op if st["ambient"] else 1.0)
    return node


# =====================================================================
# Face 1: GLYPH - seconds fill a 60-dot ring, a red comet leads; Geist Pixel Circle hero.
# =====================================================================
def glyph():
    ring_r = 206
    ring = []
    for i in range(60):
        x, y = ring_xy(ring_r, i * 6)
        ring.append(Dot(x, y, 9 if i % 5 == 0 else 6, alpha=Dyn(
            "[SECOND] > %d ? 255 : %d" % (i, UNLIT), lambda st, i=i: 255 if st["s"] > i else UNLIT)))
    comet = []
    for k, (d, al) in enumerate([(13, 255), (9, 150), (8, 90), (7, 40)]):
        x, y = ring_xy(ring_r, -2.2 * k)
        comet.append((x, y, d, RED, al))

    # Always-on: 12 dim hour dots and one white dot riding the current minute.
    amb_dots = []
    for i in range(12):
        x, y = ring_xy(ring_r, i * 30)
        amb_dots.append(Dot(x, y, 6, alpha=110))
    minute_dot = Rotor([(C, C - ring_r, 9, WHITE, 255)],
                       Dyn("[MINUTE] * 6", lambda st: st["m"] * 6))

    nodes = [
        Group("seconds_ring", ring, amb_alpha=0),
        Rotor(comet, SWEEP, amb_alpha=0),
        Group("ambient_ring", amb_dots + [minute_dot], alpha=0, amb_alpha=255),
        Text(0, 84, 450, 30, "geistmono_medium", 20, "%s %s", [DOW, DAY], alpha=SECONDARY, upper=True,
             spacing=0.12, launch="CALENDAR"),
        Group("hero", [
            Clock(0, 108, 450, 116, "hh", "geistpixel_circle", 136),
            Clock(0, 216, 450, 116, "mm", "geistpixel_circle", 136),
        ], gyro=GYRO),
        slot(0, "slot_bottom", 145, 330, 160, 62, comp_text_body(160, 62, 24, 12, ("420", "Today", 0.42)),
             "STEP_COUNT", "SHORT_TEXT", MONEY_TAP_TODAY, "RANGED_VALUE"),
    ]
    return nodes


# =====================================================================
# Face 2: MICRO - info-dense micrographics, HR-synced pulse, red seconds sweep.
# =====================================================================
def micro():
    minor, major = [], []
    for i in range(60):
        if i % 5 == 0:
            x1, y1 = ring_xy(204, i * 6)
            x2, y2 = ring_xy(219, i * 6)
            major.append(Tick(x1, y1, x2, y2, 3, alpha=150))
        else:
            x1, y1 = ring_xy(212, i * 6)
            x2, y2 = ring_xy(219, i * 6)
            minor.append(Tick(x1, y1, x2, y2, 1.5, alpha=50))

    steps_arc, batt_arc = [], []
    n = 13
    for i in range(n):
        thr = (i + 1) * 100.0 / n
        x, y = ring_xy(190, 238 + i * (64 / (n - 1)))
        steps_arc.append(Dot(x, y, 7, alpha=Dyn("[STEP_PERCENT] >= %s ? 255 : %d" % (fmt(thr), UNLIT),
                                                lambda st, t=thr: 255 if st["step_pct"] >= t else UNLIT)))
        x, y = ring_xy(190, 122 - i * (64 / (n - 1)))
        batt_arc.append(Dot(x, y, 7, alpha=Dyn("[BATTERY_PERCENT] >= %s ? 255 : %d" % (fmt(thr), UNLIT),
                                               lambda st, t=thr: 255 if st["battery"] >= t else UNLIT)))

    pulse = Dyn("[HEART_RATE] > 0 ? 70 + 185 * pow(abs(sin([SECOND_MILLISECOND] * [HEART_RATE] / 60 * 3.14159)), 6) : 60",
                lambda st: 70 + 185 * abs(__import__("math").sin(st["sms"] * st["hr"] / 60 * 3.14159)) ** 6)
    low = Dyn("[BATTERY_PERCENT] <= 20 ? 255 : 0", lambda st: 255 if st["battery"] <= 20 else 0)
    ok = Dyn("[BATTERY_PERCENT] > 20 ? 255 : 0", lambda st: 0 if st["battery"] <= 20 else 255)

    cols = [(78, 98), (176, 98), (274, 98)]
    row_y, kick_y = 198, 226

    nodes = [
        Group("minor_ticks", minor, amb_alpha=0),
        Group("major_ticks", major, amb_alpha=150),
        Group("steps_arc", steps_arc, amb_alpha=0),
        Group("battery_arc", batt_arc, amb_alpha=0),
        SweepTick(196, 219, 3, RED, SWEEP),
        Text(0, 66, 450, 26, "geist_semibold", 16, "%s %s %s", [DOW, DAY, MON], alpha=SECONDARY,
             upper=True, spacing=0.12, launch="CALENDAR"),
        Group("time", [Clock(0, 92, 450, 104, "hh:mm", "geistmono_medium", 88)], gyro=GYRO),
        Group("data_row", [
            Group("steps", [
                Text(cols[0][0], row_y, cols[0][1], 28, "geistmono_medium", 21, "%s",
                     [Dyn("[STEP_COUNT]", lambda st: st["steps"])]),
                Text(cols[0][0], kick_y, cols[0][1], 16, "geist_medium", 11, "STEPS", alpha=SECONDARY, spacing=0.1),
            ]),
            Group("heart", [
                Dot(cols[1][0] + 18, row_y + 14, 8, color=RED, alpha=pulse),
                Text(cols[1][0] + 26, row_y, 60, 28, "geistmono_medium", 21, "%s",
                     [Dyn("[HEART_RATE]", lambda st: st["hr"])], align="START"),
                Text(cols[1][0], kick_y, cols[1][1], 16, "geist_medium", 11, "BPM", alpha=SECONDARY, spacing=0.1),
            ], launch="HEALTH_HEART_RATE"),
            Group("battery", [
                Text(cols[2][0], row_y, cols[2][1], 28, "geistmono_medium", 21, "%s",
                     [Dyn("[BATTERY_PERCENT]", lambda st: st["battery"])], alpha=ok),
                Text(cols[2][0], row_y, cols[2][1], 28, "geistmono_medium", 21, "%s",
                     [Dyn("[BATTERY_PERCENT]", lambda st: st["battery"])], color=RED, alpha=low),
                Text(cols[2][0], kick_y, cols[2][1], 16, "geist_medium", 11, "BATT %", alpha=SECONDARY, spacing=0.1),
            ], launch="BATTERY_STATUS"),
        ], amb_alpha=0),
        slot(0, "slot_left", 139, 262, 80, 80, comp_round_body(80, ("1.2k", "Left", 0.64)),
             "WATCH_BATTERY", "RANGED_VALUE", MONEY_TAP_LEFT, "RANGED_VALUE", amb_op=0, oval=True),
        slot(1, "slot_right", 231, 262, 80, 80, comp_round_body(80, ("4", "Craft", None)),
             "UNREAD_NOTIFICATION_COUNT", "SHORT_TEXT", CRAFT_PENDING, "SHORT_TEXT", amb_op=0, oval=True),
    ]
    # Pulse uses '>' inside; Dot.xml quotes it.  Heart kicker etc. are static.
    return nodes


# =====================================================================
# Face 3: MATRIX - 5x7 dot-matrix numerals with a scan wave every minute.
# =====================================================================
FONT5x7 = {
    0: "01110 10001 10011 10101 11001 10001 01110",
    1: "00100 01100 00100 00100 00100 00100 01110",
    2: "01110 10001 00001 00010 00100 01000 11111",
    3: "11111 00010 00100 00010 00001 10001 01110",
    4: "00010 00110 01010 10010 11111 00010 00010",
    5: "11111 10000 11110 00001 00001 10001 01110",
    6: "00110 01000 10000 11110 10001 10001 01110",
    7: "11111 00001 00010 00100 01000 01000 01000",
    8: "01110 10001 10001 01110 10001 10001 01110",
    9: "01110 10001 10001 01111 00001 00010 01100",
}
GLYPHS = {k: [row for row in v.split()] for k, v in FONT5x7.items()}


def matrix():
    import math
    pitch, dot = 22, 14
    x0 = C - 5 * pitch          # 11 columns: 0-4 digit, 5 gap, 6-10 digit
    y0 = C - 7 * pitch          # 15 rows: 0-6 hours, 7 gap, 8-14 minutes
    hour = "([IS_24_HOUR_MODE] ? [HOUR_0_23] : [HOUR_1_12])"
    digit_expr = [
        ("floor(%s / 10)" % hour, lambda st: (st["h24"] if st["is24"] else st["h12"]) // 10),
        ("(%s %% 10)" % hour, lambda st: (st["h24"] if st["is24"] else st["h12"]) % 10),
        ("[MINUTE_TENS_DIGIT]", lambda st: st["m"] // 10),
        ("[MINUTE_UNITS_DIGIT]", lambda st: st["m"] % 10),
    ]
    slots = [(0, 0), (6, 0), (0, 8), (6, 8)]   # (col offset, row offset) for each digit

    unlit_rows, lit = [], []
    for row in range(15):
        row_dots = []
        for col in range(11):
            if col == 5 or row == 7:
                continue
            row_dots.append(Dot(x0 + col * pitch, y0 + row * pitch, dot, alpha=255))
        wave = Dyn("%d + 150 * clamp(1 - abs(%d - [SECOND_MILLISECOND] * 15), 0, 1)" % (UNLIT, row),
                   lambda st, r=row: UNLIT + 150 * max(0, min(1, 1 - abs(r - st["sms"] * 15))))
        if row != 7:
            unlit_rows.append(Group("scan_row_%d" % row, row_dots, alpha=wave))

    for (cx, ry), (dexpr, dfn) in zip(slots, digit_expr):
        for r in range(7):
            for c in range(5):
                mask = sum(1 << k for k in range(10) if GLYPHS[k][r][c] == "1")
                if mask == 0:
                    continue
                if mask == 1023:
                    alpha = 255
                else:
                    alpha = Dyn("floor(%d / pow(2, %s)) %% 2 == 1 ? 255 : 0" % (mask, dexpr),
                                lambda st, m=mask, f=dfn: 255 if (m >> f(st)) & 1 else 0)
                lit.append(Dot(x0 + (cx + c) * pitch, y0 + (ry + r) * pitch, dot, alpha=alpha, scale_amb=0.6))

    blink = Dyn("[SECOND] % 2 == 0 ? 255 : 40", lambda st: 255 if st["s"] % 2 == 0 else 40)
    nodes = [
        Group("matrix", [
            Group("unlit", unlit_rows, amb_alpha=0),
            Group("lit", lit),
            Dot(C, C, dot, color=RED, alpha=blink, amb_alpha=0),
        ], gyro=GYRO),
        slot(0, "slot_top", 165, 20, 120, 36, comp_text_body(120, 36, 16, 9, ("72%", "Batt", None), with_bar=False),
             "WATCH_BATTERY", "SHORT_TEXT", amb_op=0.4),
        Text(0, 396, 450, 24, "geistmono_medium", 16, "%s %s", [DOW, DAY], alpha=SECONDARY, amb_alpha=100,
             upper=True, spacing=0.12, launch="CALENDAR"),
    ]
    return nodes


FACES = {
    "glyph": dict(build=glyph, label="Nothing Glyph", slots=["slot_bottom"]),
    "micro": dict(build=micro, label="Nothing Micro", slots=["slot_left", "slot_right"]),
    "matrix": dict(build=matrix, label="Nothing Matrix", slots=["slot_top"]),
}
SLOT_LABELS = {"slot_bottom": "Bottom", "slot_left": "Left", "slot_right": "Right", "slot_top": "Top"}


def write_faces():
    for key, face in FACES.items():
        res = os.path.join(ROOT, "faces", key, "src", "main", "res")
        os.makedirs(os.path.join(res, "raw"), exist_ok=True)
        os.makedirs(os.path.join(res, "values"), exist_ok=True)
        with open(os.path.join(res, "raw", "watchface.xml"), "w") as f:
            f.write(watchface_xml(face["build"]()))
        strings = ['<string name="app_name">%s</string>' % face["label"]]
        strings += ['<string name="%s">%s</string>' % (s, SLOT_LABELS[s]) for s in face["slots"]]
        with open(os.path.join(res, "values", "strings.xml"), "w") as f:
            f.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    %s\n</resources>\n'
                    % "\n    ".join(strings))
        print("wrote", key)


if __name__ == "__main__":
    write_faces()
