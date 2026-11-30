"""Tiny scene model that emits Watch Face Format XML and an SVG preview from one source.

Every dynamic value is a Dyn: the WFF expression string that ships in watchface.xml,
plus a Python function that evaluates the same thing for the preview renderer.
Previews are an approximation of the on-watch renderer, not a pixel-exact copy.
"""
import math
from xml.sax.saxutils import escape, quoteattr

W = H = 450
C = W / 2
WHITE = "#FFFFFFFF"
RED = "#FFD71921"
RED_SVG = "#D71921"


class Dyn:
    def __init__(self, expr, fn):
        self.expr = expr
        self.fn = fn

    def __call__(self, st):
        return self.fn(st)


def val(v, st):
    return v(st) if callable(v) else v


def a(v):
    return quoteattr(str(v))


def svg_color(c):
    # #AARRGGBB -> (#RRGGBB, alpha)
    if len(c) == 9:
        return "#" + c[3:], int(c[1:3], 16) / 255
    return c, 1.0


def fmt(n):
    return ("%.2f" % n).rstrip("0").rstrip(".")


def ifmt(n):
    """Part/group geometry must be integers in WFF."""
    return "%d" % round(n)


def ambient_variant(alpha):
    if alpha is None:
        return ""
    return '<Variant mode="AMBIENT" target="alpha" value="%d"/>' % alpha


def eff_alpha(node, st):
    if st["ambient"] and node.amb_alpha is not None:
        return node.amb_alpha / 255
    return val(node.alpha, st) / 255


class Node:
    alpha = 255
    amb_alpha = None


class Group(Node):
    def __init__(self, name, children, amb_alpha=None, gyro=None, alpha=255, launch=None,
                 x=0, y=0, w=W, h=H):
        self.name, self.children, self.amb_alpha, self.gyro = name, children, amb_alpha, gyro
        self.alpha, self.launch = alpha, launch
        self.x, self.y, self.w, self.h = x, y, w, h

    def xml(self):
        out = ['<Group name=%s x="%s" y="%s" width="%s" height="%s" alpha="%d">'
               % (a(self.name), ifmt(self.x), ifmt(self.y), ifmt(self.w), ifmt(self.h),
                  self.alpha if not callable(self.alpha) else 255)]
        if callable(self.alpha):
            out.append('<Transform target="alpha" value=%s/>' % a(self.alpha.expr))
        out.append(ambient_variant(self.amb_alpha))
        if self.gyro:
            out.append('<Gyro x=%s y=%s/>' % (a(self.gyro[0].expr), a(self.gyro[1].expr)))
        if self.launch:
            out.append('<Launch target=%s/>' % a(self.launch))
        out += [c.xml() for c in self.children]
        out.append("</Group>")
        return "\n".join(o for o in out if o)

    def svg(self, st):
        dx = dy = 0
        if self.gyro and not st["ambient"]:
            dx, dy = self.gyro[0](st), self.gyro[1](st)
        op = eff_alpha(self, st)
        inner = "".join(c.svg(st) for c in self.children)
        return '<g transform="translate(%s %s)" opacity="%.3f">%s</g>' % (
            fmt(self.x + dx), fmt(self.y + dy), op, inner)


class Dot(Node):
    """A filled circle, its own PartDraw so alpha can be driven per dot."""

    def __init__(self, cx, cy, d, color=WHITE, alpha=255, amb_alpha=None, scale_amb=None):
        self.cx, self.cy, self.d, self.color = cx, cy, d, color
        self.alpha, self.amb_alpha, self.scale_amb = alpha, amb_alpha, scale_amb

    def xml(self):
        fx, fy = self.cx - self.d / 2, self.cy - self.d / 2
        x, y = math.floor(fx), math.floor(fy)
        box = math.ceil(self.d) + 1
        static_alpha = 255 if callable(self.alpha) else self.alpha
        out = ['<PartDraw x="%d" y="%d" width="%d" height="%d" alpha="%d">'
               % (x, y, box, box, static_alpha)]
        if callable(self.alpha):
            out.append('<Transform target="alpha" value=%s/>' % a(self.alpha.expr))
        out.append(ambient_variant(self.amb_alpha))
        if self.scale_amb:
            out.append('<Variant mode="AMBIENT" target="scaleX" value="%s"/>' % fmt(self.scale_amb))
            out.append('<Variant mode="AMBIENT" target="scaleY" value="%s"/>' % fmt(self.scale_amb))
        out.append('<Ellipse x="%s" y="%s" width="%s" height="%s"><Fill color="%s"/></Ellipse>'
                   % (fmt(fx - x), fmt(fy - y), fmt(self.d), fmt(self.d), self.color))
        out.append("</PartDraw>")
        return "\n".join(o for o in out if o)

    def svg(self, st):
        col, ca = svg_color(self.color)
        op = eff_alpha(self, st) * ca
        if op <= 0.003:
            return ""
        r = self.d / 2 * (self.scale_amb if (st["ambient"] and self.scale_amb) else 1)
        return '<circle cx="%s" cy="%s" r="%s" fill="%s" opacity="%.3f"/>' % (
            fmt(self.cx), fmt(self.cy), fmt(r), col, op)


class Rotor(Node):
    """Full-canvas PartDraw of dots, rotated about the centre by an angle expression."""

    def __init__(self, dots, angle, amb_alpha=None):
        self.dots, self.angle, self.amb_alpha = dots, angle, amb_alpha  # dots: (cx, cy, d, color, alpha)

    def xml(self):
        out = ['<PartDraw x="0" y="0" width="%d" height="%d" pivotX="0.5" pivotY="0.5">' % (W, H),
               '<Transform target="angle" value=%s/>' % a(self.angle.expr),
               ambient_variant(self.amb_alpha)]
        for cx, cy, d, color, al in self.dots:
            col = color if al == 255 else "#%02X%s" % (al, color[3:])
            out.append('<Ellipse x="%s" y="%s" width="%s" height="%s"><Fill color="%s"/></Ellipse>'
                       % (fmt(cx - d / 2), fmt(cy - d / 2), fmt(d), fmt(d), col))
        out.append("</PartDraw>")
        return "\n".join(o for o in out if o)

    def svg(self, st):
        op = eff_alpha(self, st)
        if op <= 0:
            return ""
        s = "".join('<circle cx="%s" cy="%s" r="%s" fill="%s" opacity="%.3f"/>'
                    % (fmt(cx), fmt(cy), fmt(d / 2), svg_color(color)[0], al / 255)
                    for cx, cy, d, color, al in self.dots)
        return '<g transform="rotate(%.3f %s %s)" opacity="%.3f">%s</g>' % (
            self.angle(st), fmt(C), fmt(C), op, s)


class Tick(Node):
    def __init__(self, x1, y1, x2, y2, width, color=WHITE, alpha=255, amb_alpha=None, cap="ROUND"):
        self.p = (x1, y1, x2, y2)
        self.width, self.color, self.alpha, self.amb_alpha, self.cap = width, color, alpha, amb_alpha, cap

    def xml(self):
        x1, y1, x2, y2 = self.p
        static_alpha = 255 if callable(self.alpha) else self.alpha
        out = ['<PartDraw x="0" y="0" width="%d" height="%d" alpha="%d">' % (W, H, static_alpha)]
        if callable(self.alpha):
            out.append('<Transform target="alpha" value=%s/>' % a(self.alpha.expr))
        out.append(ambient_variant(self.amb_alpha))
        out.append('<Line startX="%s" startY="%s" endX="%s" endY="%s"><Stroke color="%s" thickness="%s" cap="%s"/></Line>'
                   % (fmt(x1), fmt(y1), fmt(x2), fmt(y2), self.color, fmt(self.width), self.cap))
        out.append("</PartDraw>")
        return "\n".join(o for o in out if o)

    def svg(self, st):
        op = eff_alpha(self, st)
        if op <= 0.003:
            return ""
        x1, y1, x2, y2 = self.p
        return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" '
                'stroke-linecap="%s" opacity="%.3f"/>' % (fmt(x1), fmt(y1), fmt(x2), fmt(y2),
                                                         svg_color(self.color)[0], fmt(self.width),
                                                         self.cap.lower(), op))


class SweepTick(Node):
    """A single line from the centre-referenced ring, rotated by an expression (seconds sweep)."""

    def __init__(self, r1, r2, width, color, angle, amb_alpha=0):
        self.r1, self.r2, self.width, self.color, self.angle, self.amb_alpha = r1, r2, width, color, angle, amb_alpha

    def xml(self):
        return "\n".join(o for o in [
            '<PartDraw x="0" y="0" width="%d" height="%d" pivotX="0.5" pivotY="0.5">' % (W, H),
            '<Transform target="angle" value=%s/>' % a(self.angle.expr),
            ambient_variant(self.amb_alpha),
            '<Line startX="%s" startY="%s" endX="%s" endY="%s"><Stroke color="%s" thickness="%s" cap="ROUND"/></Line>'
            % (fmt(C), fmt(C - self.r2), fmt(C), fmt(C - self.r1), self.color, fmt(self.width)),
            "</PartDraw>"] if o)

    def svg(self, st):
        if st["ambient"] and self.amb_alpha == 0:
            return ""
        return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" stroke-linecap="round" '
                'transform="rotate(%.3f %s %s)"/>' % (fmt(C), fmt(C - self.r2), fmt(C), fmt(C - self.r1),
                                                      svg_color(self.color)[0], fmt(self.width),
                                                      self.angle(st), fmt(C), fmt(C)))


FONT_CSS = {
    "geistpixel_circle": ("Geist Pixel Circle", 400),
    "geist_medium": ("Geist", 500), "geist_semibold": ("Geist", 600),
    "geistmono_medium": ("Geist Mono", 500), "geistmono_regular": ("Geist Mono", 400),
}


def _svg_text(x, y, w, h, family, size, color, align, text, op, spacing=0):
    col, ca = svg_color(color)
    fam, weight = FONT_CSS[family]
    anchor = {"START": "start", "CENTER": "middle", "END": "end"}[align]
    tx = {"START": x, "CENTER": x + w / 2, "END": x + w}[align]
    ls = ' letter-spacing="%s"' % fmt(spacing * size) if spacing else ""
    return ('<text x="%s" y="%s" font-family="%s" font-weight="%d" font-size="%s" fill="%s" '
            'opacity="%.3f" text-anchor="%s" dominant-baseline="central"%s>%s</text>'
            % (fmt(tx), fmt(y + h / 2), fam, weight, fmt(size), col, op * ca, anchor, ls, escape(text)))


class Text(Node):
    """PartText with a Template. params: list of Dyn producing strings."""

    def __init__(self, x, y, w, h, family, size, template, params=(), color=WHITE, align="CENTER",
                 alpha=255, amb_alpha=None, upper=False, spacing=0, launch=None):
        self.box = (x, y, w, h)
        self.family, self.size, self.template, self.params = family, size, template, list(params)
        self.color, self.align, self.alpha, self.amb_alpha = color, align, alpha, amb_alpha
        self.upper, self.spacing, self.launch = upper, spacing, launch

    def xml(self):
        x, y, w, h = self.box
        static_alpha = 255 if callable(self.alpha) else self.alpha
        out = ['<PartText x="%s" y="%s" width="%s" height="%s" alpha="%d">' % (ifmt(x), ifmt(y), ifmt(w), ifmt(h), static_alpha)]
        if callable(self.alpha):
            out.append('<Transform target="alpha" value=%s/>' % a(self.alpha.expr))
        out.append(ambient_variant(self.amb_alpha))
        if self.launch:
            out.append('<Launch target=%s/>' % a(self.launch))
        ls = ' letterSpacing="%s"' % fmt(self.spacing) if self.spacing else ""
        out.append('<Text align="%s"><Font family="%s" size="%s" color="%s"%s>' % (self.align, self.family, fmt(self.size), self.color, ls))
        if self.params:
            tmpl = "<Template>%s%s</Template>" % (escape(self.template), "".join(
                '<Parameter expression=%s/>' % a(p.expr) for p in self.params))
        else:
            tmpl = escape(self.template.replace("%%", "%"))
        out.append("<Upper>%s</Upper>" % tmpl if (self.upper and self.params) else tmpl)
        out.append("</Font></Text></PartText>")
        return "\n".join(o for o in out if o)

    def svg(self, st):
        op = eff_alpha(self, st)
        if op <= 0.003:
            return ""
        text = self.template
        for p in self.params:
            text = text.replace("%s", str(p(st)), 1)
        if self.upper:
            text = text.upper()
        x, y, w, h = self.box
        return _svg_text(x, y, w, h, self.family, self.size, self.color, self.align, text, op, self.spacing)


class Clock(Node):
    """DigitalClock with one TimeText; follows the watch's 12/24 h setting."""

    def __init__(self, x, y, w, h, fmt_, family, size, color=WHITE, align="CENTER", amb_alpha=None, spacing=0):
        self.box, self.fmt, self.family, self.size = (x, y, w, h), fmt_, family, size
        self.color, self.align, self.amb_alpha, self.spacing = color, align, amb_alpha, spacing

    def xml(self):
        x, y, w, h = self.box
        return "\n".join(o for o in [
            '<DigitalClock x="%s" y="%s" width="%s" height="%s">' % (ifmt(x), ifmt(y), ifmt(w), ifmt(h)),
            ambient_variant(self.amb_alpha),
            '<TimeText format="%s" hourFormat="SYNC_TO_DEVICE" align="%s" x="0" y="0" width="%s" height="%s">'
            % (self.fmt, self.align, ifmt(w), ifmt(h)),
            '<Font family="%s" size="%s" color="%s"/>' % (self.family, fmt(self.size), self.color),
            "</TimeText></DigitalClock>"] if o)

    def svg(self, st):
        op = eff_alpha(self, st)
        hh = "%02d" % (st["h24"] if st["is24"] else st["h12"])
        mm = "%02d" % st["m"]
        text = {"hh": hh, "mm": mm, "hh:mm": hh + ":" + mm}[self.fmt]
        x, y, w, h = self.box
        return _svg_text(x, y, w, h, self.family, self.size, self.color, self.align, text, op, self.spacing)


class Raw(Node):
    """Literal XML with a matching preview function (used for complication slots)."""

    def __init__(self, xml, svg_fn):
        self._xml, self._svg = xml, svg_fn

    def xml(self):
        return self._xml

    def svg(self, st):
        return self._svg(st)


# ---------- shared building blocks ----------

def ring_xy(r, deg):
    t = math.radians(deg)
    return C + r * math.sin(t), C - r * math.cos(t)


def state(t=42.0, ambient=False, h24=10, m=8, steps=6240, goal=10000, battery=72, hr=72,
          is24=True, accel=(0, 0)):
    """t = seconds into the minute (may exceed 60; rolls the minute)."""
    extra, s = divmod(t, 60)
    m2 = m + int(extra)
    h2 = (h24 + m2 // 60) % 24
    m2 %= 60
    return {
        "s": int(s), "sms": s, "m": m2, "h24": h2, "h12": (h2 % 12) or 12, "is24": is24,
        "ambient": ambient, "steps": steps, "goal": goal, "step_pct": int(steps * 100 / goal),
        "battery": battery, "hr": hr, "dow": "Mon", "day": 30, "mon": "Nov", "ax": accel[0], "ay": accel[1],
    }


def complication_slot(slot_id, name, x, y, w, h, types, default_system, default_type,
                      primary=None, primary_type=None, body_xml="", preview_fn=None, amb_alpha=None):
    pol = '<DefaultProviderPolicy defaultSystemProvider="%s" defaultSystemProviderType="%s"%s/>' % (
        default_system, default_type,
        ' primaryProvider="%s" primaryProviderType="%s"' % (primary, primary_type) if primary else "")
    xml = "\n".join(o for o in [
        '<ComplicationSlot slotId="%d" name="%s" displayName="%s" x="%s" y="%s" width="%s" height="%s" '
        'supportedTypes="%s" isCustomizable="TRUE">' % (slot_id, name, name, ifmt(x), ifmt(y), ifmt(w), ifmt(h), " ".join(types)),
        pol,
        '<BoundingBox x="0" y="0" width="%s" height="%s"/>' % (fmt(w), fmt(h)),
        body_xml,
        ambient_variant(amb_alpha),
        "</ComplicationSlot>"] if o)
    return Raw(xml, preview_fn or (lambda st: ""))


def watchface_xml(scene_nodes, clock_type="DIGITAL", slots=()):
    body = "\n".join(n.xml() for n in scene_nodes)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!-- Generated by tools/build_faces.py. Edit the generator, not this file. -->\n'
            '<WatchFace width="%d" height="%d" clipShape="CIRCLE">\n'
            '<Metadata key="CLOCK_TYPE" value="%s"/>\n'
            '<Metadata key="PREVIEW_TIME" value="10:08:42"/>\n'
            '<Scene backgroundColor="#FF000000">\n%s\n</Scene>\n</WatchFace>\n' % (W, H, clock_type, body))


def svg_doc(scene_nodes, st, font_css=""):
    body = "".join(n.svg(st) for n in scene_nodes)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
            '<style>%s</style><defs><clipPath id="c"><circle cx="%s" cy="%s" r="%s"/></clipPath></defs>'
            '<rect width="%d" height="%d" fill="#000"/><g clip-path="url(#c)">%s</g></svg>'
            % (W, H, W, H, font_css, fmt(C), fmt(C), fmt(C), W, H, body))
