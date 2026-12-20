#!/usr/bin/env python3
"""Figure 1 v4 (core architecture): v3 with a compact detection-only box.

Usage: fig1_A_two_tier_v4_build.py OUT.svg [--tag]   (needs fontTools and Liberation Sans)
--tag adds data-k attributes that only the layout check reads.

Grid (SVG units; 1440 units = the figure width, 7.2 in):
  outer margin M on all four sides; a label/input column of width I;
  four stage columns of equal width C separated by equal gaps G;
  G is just wide enough for the widest arrow label.
Type: one family (Helvetica; Arial and Liberation Sans share its metrics),
four styles: titles (bold 22), body (regular 20), arrow labels (italic 20, grey),
result numbers (bold 34). 20 units = 7.2 pt at 7.2 in and 7.0 pt at 7.0 in.
PDF and PNG were rendered with rsvg-convert, where Helvetica resolves to
TeX Gyre Heros (a Helvetica clone).
"""
import sys
from pathlib import Path

import math


def _metrics():
    """Advance widths in Helvetica metrics, read from Liberation Sans (metric-compatible)."""
    from fontTools.ttLib import TTFont
    roots = ['/usr/share/fonts/truetype/liberation', '/usr/share/fonts/liberation',
             str(Path.home() / 'Library/Fonts'), '/Library/Fonts']
    out = {}
    for style, name in (('regular', 'Regular'), ('bold', 'Bold'), ('italic', 'Italic')):
        for r in roots:
            f = Path(r) / f'LiberationSans-{name}.ttf'
            if f.exists():
                t = TTFont(str(f))
                out[style] = (t.getBestCmap(), t['hmtx'].metrics, t['head'].unitsPerEm)
                break
        else:
            raise SystemExit(f'LiberationSans-{name}.ttf not found: install Liberation Sans to rebuild exactly')
    return out


_M = _metrics()


def text_width(s, size, style='regular'):
    cmap, hmtx, upm = _M[style]
    return sum(hmtx[cmap[ord(ch)]][0] for ch in s) * size / upm

OUT = Path(sys.argv[1])
TAG = '--tag' in sys.argv[2:]

# ------------------------------------------------------------------ grid
W = 1440
M, I, G = 14, 108, 77                  # outer margin, label/input column, gap between columns
C = (W - 2 * M - I - 4 * G) // 4       # stage column width = 249
P, R, L, LV = 12, 14, 2, 3             # inner padding, corner radius, line weight, Validate border (1.5x)
HH = 48                                # header band height
V = 20                                 # vertical gap between rows
X0 = [M + I + G + k * (C + G) for k in range(4)]          # stage column left edges
SEG, MEA, VAL, STA = [(x, x + C) for x in X0]
GAPS = [(x - G, x) for x in X0]                           # the gap in front of each stage
assert X0[3] + C + M == W

# type
T_S, B_S, A_S, N_S = 22, 20, 20, 34
ASC = lambda s: 0.73 * s               # ink top above the baseline
DSC = lambda s: 0.21 * s               # descender below the baseline
LT, LB, LN = ASC(T_S) + DSC(T_S), ASC(B_S) + DSC(B_S), ASC(N_S)   # line boxes
LCAP = ASC(B_S)                        # caps line, no descenders

# palette (all from fig1_A_two_tier.svg)
TEAL, PURP, AMB, SLATE, NAVY = '#1F7A70', '#5A4BA0', '#A85A12', '#334155', '#1E3A5F'
INK, DARK, G7, G6, G5, G4, G3 = '#111827', '#1F2937', '#374151', '#4B5563', '#6B7280', '#8A939E', '#9CA3AF'
G2, BORDER, SEP, SEP2, BG = '#CBD5E1', '#E2E8F0', '#E5E7EB', '#EEF0F3', '#F3F4F6'
T_TEAL, T_PURP, T_AMB, T_SLATE = '#E8F4F2', '#EFEDF9', '#FBF1E6', '#ECEFF4'
AMB_DIV, REP_SUB, BODY = '#EBD7BF', '#D1D5DB', '#8B95A1'
BEAN_D = ('M14 0 C5 0 0 9 0 20 C0 32 6 40 15 40 C21 40 24 36 22 31 C20 27 18 24 18 20 '
          'C18 16 20 13 22 9 C24 4 20 0 14 0 Z')

parts = []


def add(s, k=None):
    if TAG and k:
        i = s.index(' ')
        s = s[:i] + f' data-k="{k}"' + s[i:]
    parts.append(s)


def r1(v):
    return f'{v:.1f}'.rstrip('0').rstrip('.')


def fits(s, size, style, room, what):
    if text_width:
        w = text_width(s, size, style)
        assert w <= room + 1e-6, f'{what}: "{s}" is {w:.1f} wide, room {room:.1f}'


def text(x, y, s, style, fill, anchor='start'):
    cls = {'t': 't', 'b': 'b', 'a': 'a', 'n': 'n'}[style]
    a = '' if anchor == 'start' else f' text-anchor="{anchor}"'
    add(f'<text class="{cls}" x="{r1(x)}" y="{r1(y)}" fill="{fill}"{a}>{s}</text>')


def rect(x, y, w, h, fill, stroke=None, sw=L, dash=None, rx=R, k='frame'):
    st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    ds = f' stroke-dasharray="{dash}"' if dash else ''
    add(f'<rect x="{r1(x)}" y="{r1(y)}" width="{r1(w)}" height="{r1(h)}" rx="{rx}" fill="{fill}"{st}{ds}/>', k)


def line(x1, y1, x2, y2, stroke, sw, extra='', k='line'):
    add(f'<line x1="{r1(x1)}" y1="{r1(y1)}" x2="{r1(x2)}" y2="{r1(y2)}" stroke="{stroke}" '
        f'stroke-width="{sw}"{extra}/>', k)


def arrow(x1, y1, x2, y2):
    line(x1, y1, x2, y2, G7, 2.6, ' marker-end="url(#ah)"')


def bean(cx, cy, h, fill, mirror=False, opacity=None, stroke=None, sw=0.0, rot=0):
    s = h / 40
    sx = -s if mirror else s
    a = f'fill="{fill}"'
    if opacity is not None:
        a += f' fill-opacity="{opacity}"'
    if stroke:
        a += f' stroke="{stroke}" stroke-width="{sw / s:.3f}" stroke-linejoin="round"'
    add(f'<path transform="translate({r1(cx)},{r1(cy)}) rotate({rot}) scale({sx:.4f},{s:.4f}) '
        f'translate(-14,-20)" d="{BEAN_D}" {a}/>')


def stack(blocks, top, bottom):
    """Lay blocks out from top to bottom; spare height goes into the flexible gaps.
    blocks: ('gap', h, flexible) | ('blk', h, draw(y_top)). Returns natural height."""
    nat = sum(b[1] for b in blocks)
    flex = [b for b in blocks if b[0] == 'gap' and b[2]]
    extra = (bottom - top) - nat
    assert extra >= -1e-6, f'content {nat:.1f} taller than room {bottom - top:.1f}'
    add_each = extra / len(flex) if flex else 0
    y = top
    for b in blocks:
        if b[0] == 'gap':
            y += b[1] + (add_each if b[2] else 0)
        else:
            b[2](y)
            y += b[1]
    return nat


def tline(s, x, style, fill, anchor='start'):
    """Block for one text line; the block top is the ink top."""
    size = {'t': T_S, 'b': B_S}[style]
    h = (LT if style == 't' else LB)
    return ('blk', h, lambda y: text(x, y + ASC(size), s, style, fill, anchor))


def capline(s, x, fill):
    return ('blk', LCAP, lambda y: text(x, y + ASC(B_S), s, 'b', fill))


def gap(h, flex=False):
    return ('gap', h, flex)


# ------------------------------------------------------------------ head
TOP = M
CONTENT_TOP = TOP + HH + P
# natural content heights decide the card height (all cards the same size)
NAT = 332.0                         # tallest stack (Measure, 330.2); every card gets this room
HC = HH + P + NAT + P               # card height
BOT = TOP + HC
TT = BOT + V                        # tiles
TH = math.ceil(P + LN + 12 + LB + 5 + LB + P)
DT = TT + TH + V                    # detection-only box
DH = math.ceil(P + LB + 3 + LB + 6 + LB + 4 + 1 + 3 + LB + 3 + LT + P)
BT = DT + DH + V                    # frozen band
BH = P + 34 + P
H = BT + BH + M

head = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {r1(H)}" width="7.2in" height="{7.2 * H / W:.3f}in">
  <title>Figure 1. Core architecture: what each stage does, what passes between stages, and what each stage achieved</title>
  <defs>
    <style>
      text {{ font-family: Helvetica, Arial, "Liberation Sans", sans-serif; }}
      .t {{ font-size: {T_S}px; font-weight: 700; }}
      .b {{ font-size: {B_S}px; font-weight: 400; }}
      .a {{ font-size: {A_S}px; font-weight: 400; font-style: italic; }}
      .n {{ font-size: {N_S}px; font-weight: 700; }}
    </style>
    <marker id="ah" viewBox="0 0 10 10" refX="8.6" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="{G7}"/>
    </marker>
    <symbol id="bean" viewBox="0 0 28 40">
      <path d="{BEAN_D}"/>
    </symbol>
    <g id="ct">
      <path d="M0,64 L84,64 L112,30 L28,30 Z" fill="#9CA3AF"/>
      <path d="M0,54 L84,54 L112,20 L28,20 Z" fill="#6B7280"/>
      <path d="M0,44 L84,44 L112,10 L28,10 Z" fill="#1F2937"/>
      <path transform="matrix(1,0,-0.8235,1,28,10)" d="M42,4.5 C62,4.5 75,9 75,17 C75,24 68,29.5 56,29.5 L28,29.5 C16,29.5 9,24 9,17 C9,9 22,4.5 42,4.5 Z" fill="#8B95A1"/>
      <use xlink:href="#bean" x="35" y="21" width="8" height="11" fill="#F3F4F6"/>
      <use xlink:href="#bean" x="-77" y="21" width="8" height="11" fill="#F3F4F6" transform="scale(-1,1)"/>
      <rect x="47.6" y="26.5" width="8.6" height="5.6" rx="2" fill="#FFFFFF"/>
      <circle cx="51.9" cy="34.6" r="2.1" fill="none" stroke="#FFFFFF" stroke-width="1.5"/>
    </g>
  </defs>
'''
add(f'<rect x="0" y="0" width="{W}" height="{r1(H)}" fill="#FFFFFF"/>')

# ------------------------------------------------------------------ stage cards
def card(x0, x1, colour, num, name, gate=False):
    rect(x0, TOP, C, HC, '#FFFFFF')
    add(f'<path d="M{x0},{TOP + R} Q{x0},{TOP} {x0 + R},{TOP} H{x1 - R} Q{x1},{TOP} {x1},{TOP + R} '
        f'V{TOP + HH} H{x0} Z" fill="{colour}"/>', 'frame')
    cx = x0 + P + 14
    add(f'<circle cx="{cx}" cy="{TOP + HH / 2}" r="14" fill="#FFFFFF"/>')
    text(cx, TOP + HH / 2 + 8, str(num), 't', colour, 'middle')
    text(x0 + P + 28 + 10, TOP + HH / 2 + 8, name, 't', '#FFFFFF')
    # border on top of the band: light grey for all, Validate 1.5x in its own colour
    add(f'<rect x="{x0}" y="{TOP}" width="{C}" height="{r1(HC)}" rx="{R}" fill="none" '
        f'stroke="{AMB if gate else BORDER}" stroke-width="{LV if gate else L}"/>')


card(*SEG, TEAL, 1, 'Segment')
card(*MEA, PURP, 2, 'Measure')
card(*VAL, AMB, 3, 'Validate', gate=True)
card(*STA, SLATE, 4, 'State')
IN_TOP, IN_BOT = CONTENT_TOP, BOT - P
ROOM = C - 2 * P

# ---- 1 Segment
x0, x1 = SEG
cx = (x0 + x1) / 2
ICON_H = 80.0


def slice_icon(y):
    """v2's vector axial slice (body, vertebra, aorta, kidneys with the mask in teal), scaled."""
    s = ICON_H / 90
    add(f'<g id="slice" transform="translate({r1(cx)},{r1(y)}) scale({s:.4f}) translate(-330,-136)">', 'icon')
    add(f'<rect x="270" y="136" width="120" height="90" rx="{R / s:.2f}" fill="{DARK}"/>')
    add(f'<path d="M330,146 C358,146 384,158 384,180 C384,200 370,218 350,218 L310,218 '
        f'C290,218 276,200 276,180 C276,158 302,146 330,146 Z" fill="{BODY}"/>')
    add(f'<circle cx="341" cy="184" r="4" fill="{SEP}"/>')
    add(f'<circle cx="330" cy="196" r="7" fill="#FFFFFF"/>')
    add(f'<circle cx="330" cy="207.5" r="3.4" fill="none" stroke="#FFFFFF" stroke-width="2"/>')
    add(f'<line x1="330" y1="211" x2="330" y2="215.5" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round"/>')
    for mirror, kx, rot in ((False, 303, -28), (True, 357, 28)):
        bean(kx, 196, 25, SEP, mirror, rot=rot)
        bean(kx, 196, 25, TEAL, mirror, opacity=0.82, stroke=TEAL, sw=1.6, rot=rot)
    add('</g>')


def sep_line(xa, xb, colour=SEP):
    return ('blk', 0, lambda y: line(xa, y, xb, y, colour, 1.5))


def beans(y):
    add(f'<use xlink:href="#bean" x="{r1(cx - 28)}" y="{r1(y)}" width="20" height="28" fill="{TEAL}"/>', 'icon')
    add(f'<use xlink:href="#bean" x="{r1(-(cx + 28))}" y="{r1(y)}" width="20" height="28" fill="{TEAL}" '
        f'transform="scale(-1,1)"/>', 'icon')


for s, st in (('Kidney U-Net', 't'), ('3-D · MONAI', 'b'), ('KiTS23 + AMOS22', 'b'), ('RAS · 1.5 mm', 'b'),
              ('HU −200 to 300', 'b'), ('Kidney masks', 't'), ('lesions included', 'b')):
    fits(s, T_S if st == 't' else B_S, 'bold' if st == 't' else 'regular', ROOM, 'Segment')
seg_nat = stack([
    ('blk', ICON_H, slice_icon), gap(12, True),
    tline('Kidney U-Net', cx, 't', INK, 'middle'), gap(5),
    tline('3-D · MONAI', cx, 'b', DARK, 'middle'), gap(5),
    tline('KiTS23 + AMOS22', cx, 'b', DARK, 'middle'), gap(12, True),
    sep_line(x0 + P, x1 - P), gap(12, True),
    tline('RAS · 1.5 mm', cx, 'b', G6, 'middle'), gap(5),
    tline('HU −200 to 300', cx, 'b', G6, 'middle'), gap(12, True),
    sep_line(x0 + P, x1 - P), gap(12, True),
    ('blk', 28, beans), gap(8, True),
    tline('Kidney masks', cx, 't', INK, 'middle'), gap(5),
    tline('lesions included', cx, 'b', G6, 'middle'),
], IN_TOP, IN_BOT)

# ---- 2 Measure
x0, x1 = MEA
mx = (x0 + x1) / 2
blocks = [tline('no learned parameters', mx, 'b', G6, 'middle'), gap(14, True)]
items = [('Kidney size', 'length, volume'), ('Contrast phase', 'from kidney HU'),
         ('Focal lesions', 'cyst candidates'), ('Renal sinus', 'fluid fraction'),
         ('Dense foci', 'stone candidates')]


def bullet(y):
    add(f'<rect x="{x0 + P}" y="{r1(y + ASC(T_S) - 10)}" width="10" height="10" rx="2" fill="{PURP}"/>', 'icon')


for i, (a, b) in enumerate(items):
    fits(a, T_S, 'bold', ROOM - 20, 'Measure'); fits(b, B_S, 'regular', ROOM - 20, 'Measure')
    blocks += [('blk', 0, bullet), tline(a, x0 + P + 20, 't', INK), gap(4), tline(b, x0 + P + 20, 'b', G6)]
    if i < len(items) - 1:
        blocks += [gap(10, True), sep_line(x0 + P, x1 - P, SEP2), gap(10, True)]
mea_nat = stack(blocks, IN_TOP, IN_BOT)

# ---- 3 Validate: in the report (solid) vs detection only (dashed, lighter)
x0, x1 = VAL
vx = (x0 + x1) / 2
RW = C - 2 * P                      # row width
IN_ROW = 54
DET_ROW = 36
rows_y = {}


def in_row(name, sub, key):
    def draw(y):
        rows_y[key] = (y, y + IN_ROW)
        rect(x0 + P, y, RW, IN_ROW, '#FFFFFF', NAVY, L)
        icx, icy = x0 + P + 8 + 10, y + IN_ROW / 2
        add(f'<circle cx="{r1(icx)}" cy="{r1(icy)}" r="10" fill="{NAVY}"/>', 'icon')
        add(f'<path d="M{r1(icx - 4.4)},{r1(icy)} L{r1(icx - 1.2)},{r1(icy + 3.6)} L{r1(icx + 4.8)},{r1(icy - 3.6)}" '
            f'fill="none" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
        tx = icx + 10 + 8
        fits(sub, B_S, 'regular', x0 + P + RW - 8 - tx, 'Validate row')
        text(tx, y + (IN_ROW - LT - 3 - LB) / 2 + ASC(T_S), name, 't', INK)
        text(tx, y + (IN_ROW - LT - 3 - LB) / 2 + LT + 3 + ASC(B_S), sub, 'b', G6)
    return ('blk', IN_ROW, draw)


def det_row(name):
    def draw(y):
        rect(x0 + P, y, RW, DET_ROW, '#FFFFFF', G3, L, '6 5')
        icx, icy = x0 + P + 8 + 10, y + DET_ROW / 2
        add(f'<circle cx="{r1(icx)}" cy="{r1(icy)}" r="9" fill="#FFFFFF" stroke="{G4}" stroke-width="2"/>', 'icon')
        add(f'<circle cx="{r1(icx)}" cy="{r1(icy)}" r="3.5" fill="{G4}"/>')
        text(icx + 10 + 8, y + (DET_ROW - LT) / 2 + ASC(T_S), name, 't', G6)
    return ('blk', DET_ROW, draw)


fits('its evidence met the bar', B_S, 'regular', ROOM, 'Validate subtitle')
val_nat = stack([
    tline('a finding is stated when', vx, 'b', G6, 'middle'), gap(3),
    tline('its evidence met the bar', vx, 'b', G6, 'middle'), gap(14, True),
    capline('IN THE REPORT', x0 + P, G5), gap(8),
    in_row('Kidney size', 'length, volume', 1), gap(6),
    in_row('Renal cysts', '≥ 1 cm, contrast CT', 2), gap(14, True),
    capline('DETECTION ONLY', x0 + P, G5), gap(8),
    det_row('Renal stones'), gap(6),
    det_row('Hydronephrosis'),
], IN_TOP, IN_BOT)
YA = (rows_y[1][0] + rows_y[2][1]) / 2          # arrows run at the centre of the in-report block

# ---- 4 State
x0, x1 = STA
sx = (x0 + x1) / 2
fits('numbers from the claims', B_S, 'regular', ROOM, 'State')
vrows = ('numbers = claims', 'parser = claims', 'layout complete')
vw = 22 + 8 + max(text_width(s, B_S) for s in vrows) if text_width else 190
VR = 24


def down_arrow(y):
    arrow(sx, y, sx, y + 20)


def verifier_rows(y):
    gx = sx - vw / 2
    for i, s in enumerate(vrows):
        cy = y + VR / 2 + i * (VR + 4)
        add(f'<circle cx="{r1(gx + 11)}" cy="{r1(cy)}" r="11" fill="{SLATE}"/>')
        text(gx + 11, cy + 7, str(i + 1), 't', '#FFFFFF', 'middle')
        text(gx + 30, cy + 7, s, 'b', DARK)


RH = P + LT + 5 + LB + P


def report_box(y):
    rect(x0 + P, y, RW, RH, DARK)
    text(sx, y + P + ASC(T_S), 'Kidney report', 't', '#FFFFFF', 'middle')
    text(sx, y + P + LT + 5 + ASC(B_S), 'findings · impression', 'b', REP_SUB, 'middle')


sta_nat = stack([
    tline('Template', sx, 't', INK, 'middle'), gap(4),
    tline('fixed sentences,', sx, 'b', DARK, 'middle'), gap(3),
    tline('numbers from the claims', sx, 'b', DARK, 'middle'), gap(8, True),
    ('blk', 22, down_arrow), gap(8, True),
    tline('Verifier', sx, 't', INK, 'middle'), gap(6),
    ('blk', 3 * VR + 2 * 4, verifier_rows), gap(8, True),
    ('blk', 22, down_arrow), gap(8, True),
    ('blk', RH, report_box),
], IN_TOP, IN_BOT)

# ------------------------------------------------------------------ input column and stage arrows
text(M, TOP + HH / 2 + 8, 'WHAT IT', 'b', G5)
text(M, TOP + HH / 2 + 8 + 24, 'DOES', 'b', G5)
ICX = M + I / 2
ct_s = 0.9
add(f'<use xlink:href="#ct" transform="translate({r1(ICX - 56 * ct_s)},{r1(YA - 37 * ct_s)}) scale({ct_s})"/>', 'icon')
ct_bottom = YA + 27 * ct_s
text(ICX, ct_bottom + 12 + ASC(B_S), 'CT volume', 'b', DARK, 'middle')
text(ICX, ct_bottom + 12 + LB + 5 + ASC(B_S), 'any phase', 'b', G6, 'middle')

LABELS = ('raw CT', 'masks', 'findings', 'claims')
for (ga, gb), lab in zip(GAPS, LABELS):
    fits(lab, A_S, 'italic', G - 6, 'arrow label')
    arrow(ga + 6, YA, gb - 8, YA)
    text((ga + gb) / 2, YA - 11, lab, 'a', G5, 'middle')

# ------------------------------------------------------------------ results row
text(M, TT + P + LN, 'WHAT IT', 'b', G5)
text(M, TT + P + LN + 24, 'ACHIEVED', 'b', G5)


def tile(x0, fill, blocks_):
    rect(x0, TT, C, TH, fill, BORDER, L)
    for (bx, num, colour, l1, l2) in blocks_:
        text(bx, TT + P + LN, num, 'n', colour, 'middle')
        text(bx, TT + P + LN + 12 + ASC(B_S), l1, 'b', G7, 'middle')
        text(bx, TT + P + LN + 12 + LB + 5 + ASC(B_S), l2, 'b', G7, 'middle')


tile(SEG[0], T_TEAL, [((SEG[0] + SEG[1]) / 2, '0.928', TEAL, 'median Dice', '118 test scans')])
tile(MEA[0], T_PURP, [((MEA[0] + MEA[1]) / 2, '12,421', PURP, 'scans measured', '0 failures')])
# Validate tile: two results side by side; the divider sits where both numbers have equal room
wl = text_width('≥0.977', N_S, 'bold') if text_width else 110
wr = text_width('0.947', N_S, 'bold') if text_width else 90
spare = ROOM - wl - wr
assert spare >= 20, f'Validate tile too narrow: spare {spare:.1f}'
dv = VAL[0] + P + wl + spare / 2
tile(VAL[0], T_AMB, [(VAL[0] + P + spare / 4 + wl / 2, '≥0.977', AMB, 'size ICC', 'vs masks'),
                     (dv + spare / 4 + wr / 2, '0.947', AMB, 'cyst', 'precision')])
line(dv, TT + P, dv, TT + TH - P, AMB_DIV, 1.5)
tile(STA[0], T_SLATE, [((STA[0] + STA[1]) / 2, '12,421', SLATE, 'reports issued', '0 verifier failures')])

# ------------------------------------------------------------------ detection-only results, under the Validate tile
rect(VAL[0], DT, C, DH, '#FFFFFF', G3, L, '6 5')
bx = VAL[0] + P
t1 = DT + P + ASC(B_S)
text(bx, t1, 'Detection only,', 'b', G5)                       # title wraps: 278 units wide, the box holds 225
text(bx, t1 + LB + 3, 'not in the report', 'b', G5)
fy = t1 + LB + 3 + DSC(B_S) + 6 + ASC(B_S)                     # finding names
cols = (('PPV', '0.754'), ('sensitivity', '0.806'), ('AUC', '0.759'))
cw = [max(text_width(m, B_S), text_width(v, T_S, 'bold')) for m, v in cols]
cw[2] = max(cw[2], text_width('Hydro.', B_S))
cg = (ROOM - sum(cw)) / 2
assert cg >= 10, f'detection grid too tight: {cg:.1f}'
cx_ = [bx, bx + cw[0] + cg, bx + cw[0] + cg + cw[1] + cg]
text(cx_[0], fy, 'Renal stones', 'b', G6)
text(cx_[2], fy, 'Hydro.', 'b', G6)
ry = fy + DSC(B_S) + 4                                          # rule under each group name
line(cx_[0], ry, cx_[1] + cw[1], ry, G2, 1)
line(cx_[2], ry, cx_[2] + cw[2], ry, G2, 1)
my = ry + 1 + 3 + ASC(B_S)                                      # metric names
vy = my + DSC(B_S) + 3 + ASC(T_S)                               # the three scores, on one line
for x, (m, v) in zip(cx_, cols):
    text(x, my, m, 'b', G5)
    text(x, vy, v, 't', G6)

# ------------------------------------------------------------------ frozen components: one full-width band
rect(M, BT, W - 2 * M, BH, BG, BORDER, L)
cy = BT + BH / 2
add('<g id="lock">', 'icon')
lx = M + P
add(f'<path d="M{lx + 4},{r1(cy + 1)} V{r1(cy - 6)} A5,5 0 0 1 {lx + 14},{r1(cy - 6)} V{r1(cy + 1)}" '
    f'fill="none" stroke="{G7}" stroke-width="2.4"/>')
add(f'<rect x="{lx}" y="{r1(cy - 2)}" width="18" height="15" rx="3" fill="{G7}"/>')
add(f'<circle cx="{lx + 9}" cy="{r1(cy + 4)}" r="2" fill="{BG}"/>')
add('</g>')
fl_x = lx + 18 + 10
text(fl_x, cy + 8, 'Frozen before evaluation', 't', G7)
tags = ('segmenter 9de3f1c3', 'engine 8.3.4', 'stone inventory 9c.1', 'claims 9.2', 'template 10.2', 'parser v5')
cw = [(text_width(t, B_S) if text_width else 8 * len(t)) + 2 * P for t in tags]
start = fl_x + (text_width('Frozen before evaluation', T_S, 'bold') if text_width else 260)
end = W - M - P
g_c = (end - start - sum(cw)) / len(tags)
assert g_c > 16, f'chips too crowded: {g_c:.1f}'
x = start + g_c
for t, w in zip(tags, cw):
    rect(x, cy - 17, w, 34, '#FFFFFF', G2, L)
    text(x + w / 2, cy + 7, t, 'b', DARK, 'middle')
    x += w + g_c

OUT.write_text(head + '\n'.join('  ' + p for p in parts) + '\n</svg>\n', encoding='utf-8')
print(f'{OUT} written; C={C} G={G} M={M}; card {HC:.1f} tall; natural stacks: Seg {seg_nat:.1f} '
      f'Mea {mea_nat:.1f} Val {val_nat:.1f} Sta {sta_nat:.1f} (room {IN_BOT - IN_TOP:.1f}); '
      f'arrows at y={YA:.1f}; canvas {W}x{H:.1f}; chip gap {g_c:.1f}')
