"""Tiny scene model that emits Watch Face Format (v2) XML and an SVG preview from one source.

Every dynamic value is a Dyn: the WFF expression that ships in watchface.xml plus a Python
function that evaluates the same thing for the preview renderer. Previews approximate the
on-watch renderer; they are not pixel-exact.

Ambient rules used throughout:
  * static-alpha node + amb=N  -> <Variant mode="AMBIENT" target="alpha" value="N"/> (replaces alpha)
  * Dyn-alpha node   + amb=N   -> wrapped in a Group carrying that Variant (multiplies)
"""
import base64
import math
from xml.sax.saxutils import escape, quoteattr

W = H = 450
C = W / 2


# ---------------------------------------------------------------- values

class Dyn:
    def __init__(self, expr, fn=None):
        self.expr = expr
        self.fn = fn or (lambda st: 0)

    def __call__(self, st):
        return self.fn(st)


def val(v, st):
    return v(st) if callable(v) else v


def q(v):
    return quoteattr(str(v))


def fmt(n):
    return ("%.2f" % n).rstrip("0").rstrip(".")


_names = {}


def auto_name(prefix):
    _names[prefix] = _names.get(prefix, 0) + 1
    return "%s_%d" % (prefix, _names[prefix])


def ifmt(n):
    """Part/group geometry must be integers in WFF."""
    return "%d" % round(n)


def svg_color(c, st):
    """'#AARRGGBB' | '#RRGGBB' | '[CONFIGURATION.x.0]' -> ('#rrggbb', alpha 0..1)."""
    if c.startswith("[CONFIGURATION."):
        c = st["colors"][c[len("[CONFIGURATION."):].split(".")[0]]
    if len(c) == 9:
        return "#" + c[3:], int(c[1:3], 16) / 255
    return c, 1.0


def ring_xy(r, deg, cx=C, cy=C):
    t = math.radians(deg)
    return cx + r * math.sin(t), cy - r * math.cos(t)


def ease_in_out(t):
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- ambient transition (WFF v4)

AMB_DUR = 0.4


def variant(target, value, off=0.0):
    """Ambient Variant with a v4 transition: layers power down in a staggered sequence."""
    return ('<Variant mode="AMBIENT" target="%s" value="%s" duration="%s" startOffset="%s" interpolation="EASE_IN_OUT"/>'
            % (target, value if isinstance(value, str) else fmt(value), fmt(AMB_DUR), fmt(off)))


def amb_k(st, off):
    """Preview: 0 = interactive, 1 = fully ambient, for a layer starting at `off`."""
    p = st.get("amb_p", 1.0 if st["ambient"] else 0.0)
    return ease_in_out(max(0.0, min(1.0, (p - off) / AMB_DUR)))


def stagger(node, off):
    """Set the power-down start offset on a node and everything inside it."""
    node.amb_off = off
    for c in getattr(node, "children", []) or []:
        stagger(c, off)
    for attr in ("t", "f"):
        for c in getattr(node, attr, []) or []:
            stagger(c, off)
    for _, ch in getattr(node, "options", []) or []:
        for c in ch:
            stagger(c, off)
    for nodes in (getattr(node, "bodies", {}) or {}).values():
        for c in nodes:
            stagger(c, off)
    return node


# ---------------------------------------------------------------- base

class Node:
    alpha = 255
    amb = None          # ambient alpha
    amb_off = 0.0       # power-down start offset (0..1)
    name = None

    def _alpha_xml(self):
        out = []
        if callable(self.alpha):
            out.append('<Transform target="alpha" value=%s/>' % q(self.alpha.expr))
        if self.amb is not None and not callable(self.alpha):
            out.append(variant("alpha", "%d" % self.amb, self.amb_off))
        return out

    def _static_alpha(self):
        return 255 if callable(self.alpha) else self.alpha

    def _wrap(self, inner):
        """Dyn alpha + ambient => wrap in a group carrying the Variant."""
        if callable(self.alpha) and self.amb is not None:
            return ('<Group name="%s" x="0" y="0" width="%d" height="%d">%s\n%s\n</Group>'
                    % (auto_name("amb"), W, H, variant("alpha", "%d" % self.amb, self.amb_off), inner))
        return inner

    def opacity(self, st):
        a = val(self.alpha, st) / 255
        if self.amb is not None:
            k = amb_k(st, self.amb_off)
            target = (a * self.amb / 255) if callable(self.alpha) else self.amb / 255
            a = a + (target - a) * k
        return max(0.0, min(1.0, a))


class Transform:
    """An animated attribute: target in {angle, x, y, alpha}, value Dyn, optional Animation."""

    def __init__(self, target, value, duration=None, interpolation="LINEAR", direction=None):
        self.target, self.value = target, value
        self.duration, self.interpolation, self.direction = duration, interpolation, direction

    def xml(self):
        if self.duration is None:
            return '<Transform target="%s" value=%s/>' % (self.target, q(self.value.expr))
        extra = ' angleDirection="%s"' % self.direction if self.direction else ""
        return ('<Transform target="%s" value=%s><Animation duration="%s" interpolation="%s"%s/></Transform>'
                % (self.target, q(self.value.expr), fmt(self.duration), self.interpolation, extra))


# ---------------------------------------------------------------- containers

class Group(Node):
    def __init__(self, children, name=None, x=0, y=0, w=W, h=H, alpha=255, amb=None, angle=None,
                 gyro=None, launch=None, pivot=(0.5, 0.5)):
        self.children, self.name = children, name
        self.x, self.y, self.w, self.h = x, y, w, h
        self.alpha, self.amb, self.angle, self.gyro, self.launch, self.pivot = alpha, amb, angle, gyro, launch, pivot

    def xml(self):
        nm = ' name=%s' % q(self.name or auto_name("g"))
        out = ['<Group%s x="%s" y="%s" width="%s" height="%s" pivotX="%s" pivotY="%s" alpha="%d">'
               % (nm, ifmt(self.x), ifmt(self.y), ifmt(self.w), ifmt(self.h), fmt(self.pivot[0]), fmt(self.pivot[1]),
                  self._static_alpha())]
        if self.angle:
            out.append(self.angle.xml())
        out += self._alpha_xml()
        if self.gyro:
            out.append('<Gyro x=%s y=%s/>' % (q(self.gyro[0].expr), q(self.gyro[1].expr)))
        if self.launch:
            out.append('<Launch target=%s/>' % q(self.launch))
        out += [c.xml() for c in self.children]
        out.append("</Group>")
        return self._wrap("\n".join(out))

    def svg(self, st):
        op = self.opacity(st)
        if op <= 0.002:
            return ""
        tx, ty = self.x, self.y
        if self.gyro:
            g = 1 - amb_k(st, 0)
            tx += self.gyro[0](st) * g
            ty += self.gyro[1](st) * g
        rot = ""
        if self.angle:
            px, py = self.w * self.pivot[0], self.h * self.pivot[1]
            rot = " rotate(%.3f %s %s)" % (self.angle.value(st), fmt(px), fmt(py))
        inner = "".join(c.svg(st) for c in self.children)
        return '<g transform="translate(%s %s)%s" opacity="%.3f">%s</g>' % (fmt(tx), fmt(ty), rot, op, inner)


class BoolConfig(Node):
    """<BooleanConfiguration> picking between two child lists."""

    def __init__(self, cid, when_true, when_false=()):
        self.cid, self.t, self.f = cid, when_true, when_false

    def xml(self):
        def opt(v, ch):
            return '<BooleanOption id="%s">\n%s\n</BooleanOption>' % (v, Group(list(ch)).xml())
        return '<BooleanConfiguration id="%s">\n%s\n%s\n</BooleanConfiguration>' % (
            self.cid, opt("TRUE", self.t), opt("FALSE", self.f))

    def svg(self, st):
        ch = self.t if st["bools"].get(self.cid, True) else self.f
        return "".join(c.svg(st) for c in ch)


class ListConfig(Node):
    def __init__(self, cid, options):   # options: list of (id, children)
        self.cid, self.options = cid, options

    def xml(self):
        out = ['<ListConfiguration id="%s">' % self.cid]
        for oid, ch in self.options:
            out.append('<ListOption id="%s">\n%s\n</ListOption>' % (oid, Group(list(ch)).xml()))
        out.append("</ListConfiguration>")
        return "\n".join(out)

    def svg(self, st):
        sel = st["lists"].get(self.cid, self.options[0][0])
        for oid, ch in self.options:
            if oid == sel:
                return "".join(c.svg(st) for c in ch)
        return ""


# ---------------------------------------------------------------- drawing

class Shape:
    """Shapes live inside a Draw; coordinates are relative to the Draw box."""


class Circle(Shape):
    def __init__(self, cx, cy, d, fill=None, stroke=None, sw=1.5):
        self.cx, self.cy, self.d, self.fill, self.stroke, self.sw = cx, cy, d, fill, stroke, sw

    def xml(self):
        inner = ""
        if self.stroke:
            inner += '<Stroke color="%s" thickness="%s"/>' % (self.stroke, fmt(self.sw))
        if self.fill:
            inner += '<Fill color="%s"/>' % self.fill
        return '<Ellipse x="%s" y="%s" width="%s" height="%s">%s</Ellipse>' % (
            fmt(self.cx - self.d / 2), fmt(self.cy - self.d / 2), fmt(self.d), fmt(self.d), inner)

    def svg(self, st):
        s = ""
        if self.fill:
            c, a = svg_color(self.fill, st)
            s += '<circle cx="%s" cy="%s" r="%s" fill="%s" fill-opacity="%.3f"/>' % (
                fmt(self.cx), fmt(self.cy), fmt(self.d / 2), c, a)
        if self.stroke:
            c, a = svg_color(self.stroke, st)
            s += '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-opacity="%.3f" stroke-width="%s"/>' % (
                fmt(self.cx), fmt(self.cy), fmt(self.d / 2 - self.sw / 2), c, a, fmt(self.sw))
        return s


class RRect(Shape):
    def __init__(self, x, y, w, h, r, fill=None, stroke=None, sw=2):
        self.x, self.y, self.w, self.h, self.r, self.fill, self.stroke, self.sw = x, y, w, h, r, fill, stroke, sw

    def xml(self):
        inner = ""
        if self.stroke:
            inner += '<Stroke color="%s" thickness="%s"/>' % (self.stroke, fmt(self.sw))
        if self.fill:
            inner += '<Fill color="%s"/>' % self.fill
        return ('<RoundRectangle x="%s" y="%s" width="%s" height="%s" cornerRadiusX="%s" cornerRadiusY="%s">%s</RoundRectangle>'
                % (fmt(self.x), fmt(self.y), fmt(self.w), fmt(self.h), fmt(self.r), fmt(self.r), inner))

    def svg(self, st):
        s = ""
        if self.fill:
            c, a = svg_color(self.fill, st)
            s += '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" fill-opacity="%.3f"/>' % (
                fmt(self.x), fmt(self.y), fmt(self.w), fmt(self.h), fmt(self.r), c, a)
        if self.stroke:
            c, a = svg_color(self.stroke, st)
            h = self.sw / 2
            s += ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="none" stroke="%s" '
                  'stroke-opacity="%.3f" stroke-width="%s"/>' % (fmt(self.x + h), fmt(self.y + h), fmt(self.w - 2 * h),
                                                                 fmt(self.h - 2 * h), fmt(max(0, self.r - h)), c, a, fmt(self.sw)))
        return s


class Line(Shape):
    def __init__(self, x1, y1, x2, y2, color, sw, cap="ROUND"):
        self.p, self.color, self.sw, self.cap = (x1, y1, x2, y2), color, sw, cap

    def xml(self):
        x1, y1, x2, y2 = self.p
        return '<Line startX="%s" startY="%s" endX="%s" endY="%s"><Stroke color="%s" thickness="%s" cap="%s"/></Line>' % (
            fmt(x1), fmt(y1), fmt(x2), fmt(y2), self.color, fmt(self.sw), self.cap)

    def svg(self, st):
        x1, y1, x2, y2 = self.p
        c, a = svg_color(self.color, st)
        return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-opacity="%.3f" stroke-width="%s" '
                'stroke-linecap="%s"/>' % (fmt(x1), fmt(y1), fmt(x2), fmt(y2), c, a, fmt(self.sw), self.cap.lower()))


class Arc(Shape):
    """Stroked arc. start/end in degrees clockwise from 12 o'clock; either may be a Dyn."""

    def __init__(self, cx, cy, r, start, end, color, sw, cap="ROUND", dots=None):
        self.cx, self.cy, self.r, self.start, self.end, self.color, self.sw, self.cap = cx, cy, r, start, end, color, sw, cap
        self.dots = dots   # n: draw as n evenly spaced dots around the full circle (dash pattern)

    def _dash(self):
        gap = 2 * math.pi * self.r / self.dots
        return 0.01, gap - 0.01

    def xml(self):
        s0 = 0 if callable(self.start) else self.start
        e0 = 0 if callable(self.end) else self.end
        tr = ""
        if callable(self.start):
            tr += '<Transform target="startAngle" value=%s/>' % q(self.start.expr)
        if callable(self.end):
            tr += '<Transform target="endAngle" value=%s/>' % q(self.end.expr)
        dash = ' dashIntervals="%s %s"' % tuple(fmt(v) for v in self._dash()) if self.dots else ""
        return ('<Arc centerX="%s" centerY="%s" width="%s" height="%s" startAngle="%s" endAngle="%s">'
                '<Stroke color="%s" thickness="%s" cap="%s"%s/>%s</Arc>'
                % (fmt(self.cx), fmt(self.cy), fmt(2 * self.r), fmt(2 * self.r), fmt(s0), fmt(e0),
                   self.color, fmt(self.sw), self.cap, dash, tr))

    def svg(self, st):
        s, e = val(self.start, st), val(self.end, st)
        if e < s:
            s, e = e, s
        if e - s <= 0.05:
            return ""
        c, a = svg_color(self.color, st)
        if self.dots:
            # Explicit dots so preview and watch agree on placement.
            step = 360.0 / self.dots
            out = ""
            k = math.ceil(s / step - 1e-6)
            while k * step <= e + 1e-6:
                x, y = ring_xy(self.r, k * step, self.cx, self.cy)
                out += '<circle cx="%s" cy="%s" r="%s" fill="%s" fill-opacity="%.3f"/>' % (fmt(x), fmt(y), fmt(self.sw / 2), c, a)
                k += 1
            return out
        if e - s >= 359.9:
            return '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-opacity="%.3f" stroke-width="%s"/>' % (
                fmt(self.cx), fmt(self.cy), fmt(self.r), c, a, fmt(self.sw))
        x1, y1 = ring_xy(self.r, s, self.cx, self.cy)
        x2, y2 = ring_xy(self.r, e, self.cx, self.cy)
        large = 1 if e - s > 180 else 0
        return ('<path d="M %s %s A %s %s 0 %d 1 %s %s" fill="none" stroke="%s" stroke-opacity="%.3f" '
                'stroke-width="%s" stroke-linecap="%s"/>' % (fmt(x1), fmt(y1), fmt(self.r), fmt(self.r), large,
                                                            fmt(x2), fmt(y2), c, a, fmt(self.sw), self.cap.lower()))


class Draw(Node):
    """PartDraw holding shapes. angle: Transform rotating the part about its pivot."""

    def __init__(self, shapes, x=0, y=0, w=W, h=H, alpha=255, amb=None, angle=None, scale_amb=None,
                 pivot=(0.5, 0.5), launch=None):
        self.shapes, self.x, self.y, self.w, self.h = shapes, x, y, w, h
        self.alpha, self.amb, self.angle, self.scale_amb, self.pivot, self.launch = alpha, amb, angle, scale_amb, pivot, launch

    def xml(self):
        out = ['<PartDraw x="%s" y="%s" width="%s" height="%s" pivotX="%s" pivotY="%s" alpha="%d">'
               % (ifmt(self.x), ifmt(self.y), ifmt(self.w), ifmt(self.h), fmt(self.pivot[0]), fmt(self.pivot[1]),
                  self._static_alpha())]
        if self.angle:
            out.append(self.angle.xml())
        out += self._alpha_xml()
        if self.scale_amb:
            out.append(variant("scaleX", self.scale_amb, self.amb_off))
            out.append(variant("scaleY", self.scale_amb, self.amb_off))
        if self.launch:
            out.append('<Launch target=%s/>' % q(self.launch))
        out += [s.xml() for s in self.shapes]
        out.append("</PartDraw>")
        return self._wrap("\n".join(out))

    def svg(self, st):
        op = self.opacity(st)
        if op <= 0.002:
            return ""
        tr = "translate(%s %s)" % (fmt(self.x), fmt(self.y))
        px, py = self.w * self.pivot[0], self.h * self.pivot[1]
        if self.angle:
            tr += " rotate(%.3f %s %s)" % (self.angle.value(st), fmt(px), fmt(py))
        if self.scale_amb and amb_k(st, self.amb_off) > 0:
            k = 1 + (self.scale_amb - 1) * amb_k(st, self.amb_off)
            tr += " translate(%s %s) scale(%s) translate(%s %s)" % (fmt(px), fmt(py), fmt(k), fmt(-px), fmt(-py))
        return '<g transform="%s" opacity="%.3f">%s</g>' % (tr, op, "".join(s.svg(st) for s in self.shapes))


def dot(cx, cy, d, color="#FFFFFFFF", alpha=255, amb=None, scale_amb=None):
    """A single dot as its own PartDraw (integer box, fractional ellipse offset)."""
    x, y = math.floor(cx - d / 2), math.floor(cy - d / 2)
    box = math.ceil(d) + 1
    return Draw([Circle(cx - x, cy - y, d, fill=color)], x, y, box, box, alpha=alpha, amb=amb, scale_amb=scale_amb)


class Image(Node):
    """PartImage of a generated PNG (static detail: tick tracks, dot textures)."""

    def __init__(self, resource, png_path, x=0, y=0, w=W, h=H, alpha=255, amb=None, angle=None):
        self.resource, self.png, self.x, self.y, self.w, self.h = resource, png_path, x, y, w, h
        self.alpha, self.amb, self.angle = alpha, amb, angle

    def xml(self):
        out = ['<PartImage x="%s" y="%s" width="%s" height="%s" pivotX="0.5" pivotY="0.5" alpha="%d">'
               % (ifmt(self.x), ifmt(self.y), ifmt(self.w), ifmt(self.h), self._static_alpha())]
        if self.angle:
            out.append(self.angle.xml())
        out += self._alpha_xml()
        out.append('<Image resource="%s"/>' % self.resource)
        out.append("</PartImage>")
        return self._wrap("\n".join(out))

    def svg(self, st):
        op = self.opacity(st)
        if op <= 0.002:
            return ""
        with open(self.png, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        rot = ""
        if self.angle:
            rot = ' transform="rotate(%.3f %s %s)"' % (self.angle.value(st), fmt(self.x + self.w / 2), fmt(self.y + self.h / 2))
        return '<image x="%s" y="%s" width="%s" height="%s" opacity="%.3f" href="data:image/png;base64,%s"%s/>' % (
            fmt(self.x), fmt(self.y), fmt(self.w), fmt(self.h), op, b64, rot)


# ---------------------------------------------------------------- text

FONT_CSS = {
    "geistpixel_circle": ("Geist Pixel Circle", 400),
    "geist_medium": ("Geist", 500), "geist_semibold": ("Geist", 600),
    "geistmono_medium": ("Geist Mono", 500), "geistmono_regular": ("Geist Mono", 400),
    "geistmono_semibold": ("Geist Mono", 600),
}


def svg_text(x, y, w, h, family, size, color, align, text, op, st, spacing=0):
    if op <= 0.002 or text == "":
        return ""
    col, ca = svg_color(color, st)
    fam, weight = FONT_CSS[family]
    anchor = {"START": "start", "CENTER": "middle", "END": "end"}[align]
    tx = {"START": x, "CENTER": x + w / 2, "END": x + w}[align]
    ls = ' letter-spacing="%s"' % fmt(spacing) if spacing else ""
    return ('<text x="%s" y="%s" font-family="%s" font-weight="%d" font-size="%s" fill="%s" opacity="%.3f" '
            'text-anchor="%s" dominant-baseline="central"%s>%s</text>'
            % (fmt(tx), fmt(y + h / 2), fam, weight, fmt(size), col, op * ca, anchor, ls, escape(text)))


class Txt:
    """Text content: a template with Dyn params (or static text)."""

    def __init__(self, template, params=(), upper=False):
        self.template, self.params, self.upper = template, list(params), upper

    def xml(self):
        if not self.params:
            return escape(self.template)
        t = "<Template>%s%s</Template>" % (escape(self.template), "".join(
            '<Parameter expression=%s/>' % q(p.expr) for p in self.params))
        return "<Upper>%s</Upper>" % t if self.upper else t

    def render(self, st):
        s = self.template
        for p in self.params:
            s = s.replace("%s", str(p(st)), 1)
        return s.upper() if self.upper else s


class Text(Node):
    """PartText. angle: optional Transform (e.g. counter-rotation inside a spinning ring)."""

    def __init__(self, x, y, w, h, family, size, txt, color="#FFFFFFFF", align="CENTER", alpha=255, amb=None,
                 spacing=0, launch=None, angle=None):
        self.box = (x, y, w, h)
        self.family, self.size, self.txt, self.color, self.align = family, size, txt, color, align
        self.alpha, self.amb, self.spacing, self.launch, self.angle = alpha, amb, spacing, launch, angle

    def xml(self):
        x, y, w, h = self.box
        out = ['<PartText x="%s" y="%s" width="%s" height="%s" pivotX="0.5" pivotY="0.5" alpha="%d">'
               % (ifmt(x), ifmt(y), ifmt(w), ifmt(h), self._static_alpha())]
        if self.angle:
            out.append(self.angle.xml())
        out += self._alpha_xml()
        if self.launch:
            out.append('<Launch target=%s/>' % q(self.launch))
        ls = ' letterSpacing="%s"' % fmt(self.spacing) if self.spacing else ""
        out.append('<Text align="%s"><Font family="%s" size="%s" color="%s"%s>%s</Font></Text>'
                   % (self.align, self.family, fmt(self.size), self.color, ls, self.txt.xml()))
        out.append("</PartText>")
        return self._wrap("\n".join(out))

    def svg(self, st):
        x, y, w, h = self.box
        s = svg_text(x, y, w, h, self.family, self.size, self.color, self.align, self.txt.render(st),
                     self.opacity(st), st, self.spacing * self.size)
        if self.angle and s:
            s = '<g transform="rotate(%.3f %s %s)">%s</g>' % (self.angle.value(st), fmt(x + w / 2), fmt(y + h / 2), s)
        return s


class ArcText(Node):
    """PartText with TextCircular on a circle of radius r around (cx, cy) (canvas coordinates).
    Text runs between start and end (degrees from 12 o'clock). direction CLOCKWISE reads along the
    top; COUNTER_CLOCKWISE (start > end) keeps text upright along the bottom."""

    def __init__(self, cx, cy, r, start, end, family, size, txt, color="#FFFFFFFF", direction="CLOCKWISE",
                 align="CENTER", alpha=255, amb=None, spacing=0):
        self.cx, self.cy, self.r, self.start, self.end = cx, cy, r, start, end
        self.family, self.size, self.txt, self.color, self.direction = family, size, txt, color, direction
        self.align, self.alpha, self.amb, self.spacing = align, alpha, amb, spacing

    def xml(self):
        out = ['<PartText x="0" y="0" width="%d" height="%d" alpha="%d">' % (W, H, self._static_alpha())]
        out += self._alpha_xml()
        ls = ' letterSpacing="%s"' % fmt(self.spacing) if self.spacing else ""
        out.append('<TextCircular centerX="%s" centerY="%s" width="%s" height="%s" startAngle="%s" endAngle="%s" '
                   'direction="%s" align="%s"><Font family="%s" size="%s" color="%s"%s>%s</Font></TextCircular>'
                   % (fmt(self.cx), fmt(self.cy), fmt(2 * self.r), fmt(2 * self.r), fmt(self.start), fmt(self.end),
                      self.direction, self.align, self.family, fmt(self.size), self.color, ls, self.txt.xml()))
        out.append("</PartText>")
        return self._wrap("\n".join(out))

    def svg(self, st):
        op = self.opacity(st)
        text = self.txt.render(st)
        if op <= 0.002 or not text:
            return ""
        col, ca = svg_color(self.color, st)
        fam, weight = FONT_CSS[self.family]
        # Baseline radius: centre the glyph band on r.
        cw = self.direction == "CLOCKWISE"
        rr = self.r - (self.size * 0.35 if cw else -self.size * 0.35)
        a0, a1 = self.start, self.end
        x1, y1 = ring_xy(rr, a0, self.cx, self.cy)
        x2, y2 = ring_xy(rr, a1, self.cx, self.cy)
        large = 1 if abs(a1 - a0) > 180 else 0
        sweep = 1 if cw else 0
        pid = "p%d" % (abs(hash((self.cx, self.cy, self.r, a0, a1, text))) % 10 ** 9)
        anchor, off = {"START": ("start", "0%"), "CENTER": ("middle", "50%"), "END": ("end", "100%")}[self.align]
        ls = ' letter-spacing="%s"' % fmt(self.spacing * self.size) if self.spacing else ""
        return ('<path id="%s" d="M %s %s A %s %s 0 %d %d %s %s" fill="none"/>'
                '<text font-family="%s" font-weight="%d" font-size="%s" fill="%s" opacity="%.3f"%s>'
                '<textPath href="#%s" startOffset="%s" text-anchor="%s">%s</textPath></text>'
                % (pid, fmt(x1), fmt(y1), fmt(rr), fmt(rr), large, sweep, fmt(x2), fmt(y2),
                   fam, weight, fmt(self.size), col, op * ca, ls, pid, off, anchor, escape(text)))


class Clock(Node):
    """DigitalClock with one TimeText; follows the watch's 12/24 h setting."""

    def __init__(self, x, y, w, h, fmt_, family, size, color="#FFFFFFFF", align="CENTER", amb=None):
        self.box, self.fmt, self.family, self.size, self.color, self.align, self.amb = (x, y, w, h), fmt_, family, size, color, align, amb

    def xml(self):
        x, y, w, h = self.box
        v = variant("alpha", "%d" % self.amb, self.amb_off) if self.amb is not None else ""
        return ('<DigitalClock x="%s" y="%s" width="%s" height="%s">%s'
                '<TimeText format="%s" hourFormat="SYNC_TO_DEVICE" align="%s" x="0" y="0" width="%s" height="%s">'
                '<Font family="%s" size="%s" color="%s"/></TimeText></DigitalClock>'
                % (ifmt(x), ifmt(y), ifmt(w), ifmt(h), v, self.fmt, self.align, ifmt(w), ifmt(h),
                   self.family, fmt(self.size), self.color))

    def svg(self, st):
        hh = "%02d" % (st["h24"] if st["is24"] else st["h12"])
        mm = "%02d" % st["m"]
        text = {"hh": hh, "mm": mm, "ss": "%02d" % st["s"], "hh:mm": hh + ":" + mm}[self.fmt]
        x, y, w, h = self.box
        return svg_text(x, y, w, h, self.family, self.size, self.color, self.align, text, self.opacity(st), st)


class Raw(Node):
    def __init__(self, xml, svg_fn=lambda st: ""):
        self._xml, self._svg = xml, svg_fn

    def xml(self):
        return self._xml

    def svg(self, st):
        return self._svg(st)


# ---------------------------------------------------------------- complications

class Slot(Node):
    """ComplicationSlot. bodies: {type: [nodes in slot coordinates]}; preview: fn(st) -> svg (slot coords)."""

    def __init__(self, slot_id, name, x, y, w, h, bodies, default_system, default_type, primary=None,
                 primary_type=None, bounding="BOX", arc=None, amb=None, preview=None):
        self.slot_id, self.name, self.box = slot_id, name, (x, y, w, h)
        self.bodies, self.default_system, self.default_type = bodies, default_system, default_type
        self.primary, self.primary_type, self.bounding, self.arc, self.amb = primary, primary_type, bounding, arc, amb
        self.preview = preview

    def xml(self):
        x, y, w, h = self.box
        types = [t for t in self.bodies] + ["EMPTY"]
        out = ['<ComplicationSlot slotId="%d" name="%s" displayName="%s" x="%s" y="%s" width="%s" height="%s" '
               'supportedTypes="%s" isCustomizable="TRUE">' % (self.slot_id, self.name, self.name, ifmt(x), ifmt(y),
                                                                ifmt(w), ifmt(h), " ".join(types))]
        out.append('<DefaultProviderPolicy defaultSystemProvider="%s" defaultSystemProviderType="%s"%s/>' % (
            self.default_system, self.default_type,
            ' primaryProvider="%s" primaryProviderType="%s"' % (self.primary, self.primary_type) if self.primary else ""))
        if self.bounding == "ARC":
            # The band runs inward from the ellipse by `thickness` and clips the content, so centre it on r.
            cx, cy, r, s, e, th = self.arc
            out.append('<BoundingArc centerX="%s" centerY="%s" width="%s" height="%s" thickness="%s" startAngle="%s" '
                       'endAngle="%s"/>' % (fmt(cx), fmt(cy), fmt(2 * r + th), fmt(2 * r + th), fmt(th), fmt(s), fmt(e)))
        elif self.bounding == "OVAL":
            out.append('<BoundingOval x="0" y="0" width="%s" height="%s"/>' % (ifmt(w), ifmt(h)))
        else:
            out.append('<BoundingRoundBox x="0" y="0" width="%s" height="%s" cornerRadius="%s"/>' % (
                ifmt(w), ifmt(h), fmt(min(w, h) / 2)))
        for t, nodes in self.bodies.items():
            out.append('<Complication type="%s">\n%s\n</Complication>' % (t, "\n".join(n.xml() for n in nodes)))
        if self.amb is not None:
            out.append(variant("alpha", "%d" % self.amb, self.amb_off))
        out.append("</ComplicationSlot>")
        return "\n".join(out)

    def svg(self, st):
        if not self.preview:
            return ""
        op = 1 + ((self.amb / 255) - 1) * amb_k(st, self.amb_off) if self.amb is not None else 1
        if op <= 0.002:
            return ""
        x, y, _, _ = self.box
        return '<g transform="translate(%s %s)" opacity="%.3f">%s</g>' % (fmt(x), fmt(y), op, self.preview(st))


# ---------------------------------------------------------------- documents

def state(t=42.0, ambient=False, h24=10, m=8, steps=6240, goal=10000, battery=72, hr=72, is24=True,
          accel=(0, 0), accent="#FFD71921", moon=9.5, day=30, month=11, dow=2, days_in_month=30,
          bools=None, lists=None):
    """t = seconds into the minute (may exceed 60, which rolls the minute). dow: 1=Sun..7=Sat."""
    extra, s = divmod(t, 60)
    m2 = m + int(extra)
    h2 = (h24 + m2 // 60) % 24
    m2 %= 60
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return {
        "t": t, "s": int(s), "sms": s, "m": m2, "h24": h2, "h12": (h2 % 12) or 12, "h11": h2 % 12, "is24": is24,
        "ambient": ambient, "steps": steps, "goal": goal, "step_pct": int(steps * 100 / goal),
        "battery": battery, "hr": hr, "dow": dow, "dow_s": names[dow - 1], "day": day, "month": month,
        "mon_s": months[month - 1], "dim": days_in_month, "moon": moon, "ax": accel[0], "ay": accel[1],
        "colors": {"accent": accent}, "bools": bools or {}, "lists": lists or {},
        "amb_p": 1.0 if ambient else 0.0,
    }


def user_configs(configs, flavors=()):
    items = list(configs)
    if flavors:
        fl = []
        for fid, name, values in flavors:
            fl.append('<Flavor id="%s" displayName="%s">\n%s\n</Flavor>' % (fid, name, "\n".join(
                '<Configuration id="%s" optionId="%s"/>' % kv for kv in values)))
        items.append('<Flavors defaultValue="%s">\n%s\n</Flavors>' % (flavors[0][0], "\n".join(fl)))
    if not items:
        return ""
    return "<UserConfigurations>\n%s\n</UserConfigurations>\n" % "\n".join(items)


def color_config(cid, label, options, default="0"):
    """options: list of (id, string_name, '#RRGGBB')."""
    opts = "\n".join('<ColorOption id="%s" displayName="%s" colors="%s"/>' % (i, n, c) for i, n, c in options)
    return '<ColorConfiguration id="%s" displayName="%s" defaultValue="%s">\n%s\n</ColorConfiguration>' % (
        cid, label, default, opts)


def bool_config(cid, label, default=True):
    return '<BooleanConfiguration id="%s" displayName="%s" defaultValue="%s"/>' % (cid, label, "TRUE" if default else "FALSE")


def list_config(cid, label, options, default="0"):
    opts = "\n".join('<ListOption id="%s" displayName="%s"/>' % (i, n) for i, n in options)
    return '<ListConfiguration id="%s" displayName="%s" defaultValue="%s">\n%s\n</ListConfiguration>' % (
        cid, label, default, opts)


def watchface_xml(nodes, configs=(), clock_type="DIGITAL", flavors=()):
    body = "\n".join(n.xml() for n in nodes)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!-- Generated by tools/build_faces.py. Edit the generator, not this file. -->\n'
            '<WatchFace width="%d" height="%d" clipShape="CIRCLE">\n'
            '<Metadata key="CLOCK_TYPE" value="%s"/>\n'
            '<Metadata key="PREVIEW_TIME" value="10:08:42"/>\n%s'
            '<Scene backgroundColor="#FF000000">\n%s\n</Scene>\n</WatchFace>\n'
            % (W, H, clock_type, user_configs(configs, flavors), body))


def svg_doc(nodes, st, font_css=""):
    body = "".join(n.svg(st) for n in nodes)
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%d" height="%d" '
            'viewBox="0 0 %d %d"><style>%s</style><defs><clipPath id="clip"><circle cx="%s" cy="%s" r="%s"/></clipPath>'
            '</defs><rect width="%d" height="%d" fill="#000"/><g clip-path="url(#clip)">%s</g></svg>'
            % (W, H, W, H, font_css, fmt(C), fmt(C), fmt(C), W, H, body))
