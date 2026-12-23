"""Tiny SVG builder for the MedGraph architecture diagrams (standard library only).

Visual language, shared by every diagram:
  - white background, neutral greys, one sans-serif family
  - solid box        = a running component or process
  - box with a band  = a data store (files, tables, in-memory graph)
  - rounded pill     = a person
  - dashed outline   = a boundary (system, process, network, trust)
  - teal             = inferred facts only, matching the web app
"""

from __future__ import annotations

from html import escape

INK = "#171717"
MUTED = "#525252"
FAINT = "#737373"
LINE = "#d4d4d4"
SOFT = "#e5e5e5"
MIST = "#f7f7f7"
TEAL = "#0f766e"
TEAL_BG = "#f0fdfa"
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"


def text_width(text: str, size: float, mono: bool = False) -> float:
    """Rough width estimate, good enough to size label backgrounds."""
    return len(text) * size * (0.6 if mono else 0.53)


class Svg:
    def __init__(self, width: int, height: int, title: str, desc: str):
        self.w, self.h = width, height
        self.title, self.desc = title, desc
        self.parts: list[str] = []

    # primitives -----------------------------------------------------------
    def raw(self, s: str) -> None:
        self.parts.append(s)

    def text(self, x, y, s, size=13, fill=INK, weight=400, anchor="start", mono=False, italic=False):
        fam = MONO if mono else FONT
        style = ' font-style="italic"' if italic else ""
        self.raw(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{style}>{escape(s)}</text>'
        )

    def lines(self, x, y, rows, size=12, fill=MUTED, gap=None, anchor="start", mono=False, weight=400):
        gap = gap or size * 1.45
        for i, row in enumerate(rows):
            self.text(x, y + i * gap, row, size=size, fill=fill, anchor=anchor, mono=mono, weight=weight)

    def rect(self, x, y, w, h, fill="#ffffff", stroke=LINE, rx=10, dash=False, sw=1.2):
        d = ' stroke-dasharray="6 5"' if dash else ""
        self.raw(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )

    # shapes ---------------------------------------------------------------
    def box(self, x, y, w, h, title, sub=(), tag=None, kind="component", accent=False):
        """A labelled component. kind: component | store | person | external."""
        stroke = TEAL if accent else (INK if kind == "person" else LINE)
        fill = TEAL_BG if accent else ("#ffffff" if kind != "external" else MIST)
        rx = h / 2 if kind == "person" else 10
        self.rect(x, y, w, h, fill=fill, stroke=stroke, rx=rx, sw=1.4 if accent else 1.2)
        if kind == "store":
            self.raw(f'<line x1="{x}" y1="{y + 10}" x2="{x + w}" y2="{y + 10}" stroke="{LINE}" stroke-width="1.2"/>')
        top = y + (28 if kind != "store" else 34)
        if tag:
            self.text(x + 16, top - 2, tag.upper(), size=9.5, fill=TEAL if accent else FAINT, weight=600)
            top += 16
        if kind == "person":
            self.text(x + w / 2, y + h / 2 + (-4 if sub else 5), title, size=14, weight=600, anchor="middle")
            self.lines(x + w / 2, y + h / 2 + 14, list(sub), size=11.5, anchor="middle")
            return
        self.text(x + 16, top, title, size=14, weight=600, fill=TEAL if accent else INK)
        self.lines(x + 16, top + 19, list(sub), size=11.5)

    def boundary(self, x, y, w, h, label, sub=None):
        self.rect(x, y, w, h, fill="none", stroke="#a3a3a3", rx=16, dash=True)
        self.text(x + 18, y + 24, label, size=12, fill=MUTED, weight=600)
        if sub:
            self.text(x + 18 + text_width(label, 12) + 14, y + 24, sub, size=11, fill=FAINT)

    def arrow(self, pts, label=None, at=0.5, dash=False, accent=False, lx=0, ly=0, both=False, size=11):
        color = TEAL if accent else "#737373"
        d = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py) in enumerate(pts))
        dd = ' stroke-dasharray="5 4"' if dash else ""
        mid = "teal" if accent else "grey"
        start = f' marker-start="url(#{mid}-start)"' if both else ""
        self.raw(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.3"{dd} marker-end="url(#{mid})"{start}/>')
        if label:
            # place label at fraction `at` along the polyline
            segs = list(zip(pts, pts[1:]))
            lens = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in segs]
            target, acc = sum(lens) * at, 0.0
            for (a, b), ln in zip(segs, lens):
                if acc + ln >= target and ln:
                    t = (target - acc) / ln
                    cx, cy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                    break
                acc += ln
            self.label(cx + lx, cy + ly, label, size=size)

    def label(self, cx, cy, label, size=11, fill=MUTED):
        rows = label.split("\n")
        w = max(text_width(r, size) for r in rows) + 12
        h = len(rows) * size * 1.35 + 6
        self.rect(cx - w / 2, cy - h / 2, w, h, fill="#ffffff", stroke="none", rx=4)
        for i, r in enumerate(rows):
            self.text(cx, cy - h / 2 + 3 + size * 1.05 + i * size * 1.35, r, size=size, fill=fill, anchor="middle")

    def note(self, x, y, rows, size=11.5):
        self.lines(x, y, rows, size=size, fill=FAINT)

    # output ---------------------------------------------------------------
    def render(self) -> str:
        defs = []
        for name, color in (("grey", "#737373"), ("teal", TEAL)):
            defs.append(
                f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
            )
            defs.append(
                f'<marker id="{name}-start" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
            )
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
            f'height="{self.h}" role="img" aria-labelledby="t d">\n'
            f'<title id="t">{escape(self.title)}</title>\n<desc id="d">{escape(self.desc)}</desc>\n'
            f'<defs>{"".join(defs)}</defs>\n'
            f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>\n'
        )
        return head + "\n".join(self.parts) + "\n</svg>\n"

    def heading(self, title: str, sub: str) -> None:
        self.text(40, 46, title, size=20, weight=650)
        self.text(40, 70, sub, size=12.5, fill=MUTED)
