#!/usr/bin/env python3
"""Draw the figures of "Evidence-Gated Automated Reporting of Renal CT" (version of 20 December 2026) from the
frozen result files: Figs. 2-7, fig9_ablations (Fig. 8 in the paper) and Figs. S1-S3. Fig. 1 is drawn by
fig1_public_build.py.

Usage:
    python make_figures_public.py [--sources DIR] [--fonts DIR] [--out DIR] [--only fig2 fig5 ...]

Defaults (this script sits in KIdney_Research/figures/):
    --sources       ../paper/manuscript/sources      (its results/ and private/ folders)
    --out           this folder
    --fonts         optional folder of TeX Gyre Heros .ttf files; without it the script uses TeX Gyre Heros if
                    matplotlib knows it, else Helvetica, Arial or DejaVu Sans

Each figure is written as .svg, .pdf and .png (400 dpi). The private input (the stage-8 measurement pairs,
per-case outputs that are not released) is only read. A few numbers that exist only in executed notebook outputs are typed in
below, each with the notebook cell it was printed by. Needs numpy, pandas, matplotlib and pyarrow.
"""
import argparse, pathlib, re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.transforms as mtrans
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, FancyBboxPatch, Rectangle, Circle, FancyArrowPatch

HERE = pathlib.Path(__file__).resolve().parent

# ----------------------------------------------------------------------------------------------- style (as Fig. 1)
TEAL, PURP, AMB, SLATE, NAVY = "#1F7A70", "#5A4BA0", "#A85A12", "#334155", "#1E3A5F"
INK, G7, G6, G5, G4, G3, G2 = "#111827", "#374151", "#4B5563", "#6B7280", "#8A939E", "#9CA3AF", "#CBD5E1"
T_TEAL, T_AMB, T_SLATE = "#E8F4F2", "#FBF1E6", "#ECEFF4"
FOUND, DENIED, SILENT, FALSE = NAVY, "#D55E00", "#D1D5DB", "#7A1F5C"
OURS = TEAL
SYSTEMS = ["Ours", "NV-Reason-CT", "MedGemma 1.5", "Merlin", "Hulu-Med-14B", "Hulu-Med-32B"]
MODEL_KEY = {"ours": "Ours", "nv_reason_ct": "NV-Reason-CT", "medgemma": "MedGemma 1.5", "merlin": "Merlin",
             "hulu14": "Hulu-Med-14B", "hulu32": "Hulu-Med-32B"}
SEG = {"Ours": TEAL, "nnU-Net": SLATE, "TotalSegmentator": G4}
DS = {"merlin": NAVY}


def set_style(font_dir=None):
    if font_dir:
        for f in sorted(list(pathlib.Path(font_dir).glob("*.ttf")) + list(pathlib.Path(font_dir).glob("*.otf"))):
            font_manager.fontManager.addfont(str(f))
    names = {f.name for f in font_manager.fontManager.ttflist}
    family = next((n for n in ("TeX Gyre Heros", "Helvetica", "Arial") if n in names), "DejaVu Sans")
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": [family, "DejaVu Sans"],
        "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "legend.fontsize": 8,
        "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.linewidth": 0.6,
        "xtick.direction": "out", "ytick.direction": "out", "xtick.major.size": 3, "ytick.major.size": 3,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": False, "legend.frameon": False, "figure.dpi": 200, "savefig.dpi": 400, "savefig.bbox": "tight",
        "axes.titleweight": "normal", "axes.titlelocation": "left", "lines.linewidth": 1.5, "patch.linewidth": 0.6,
        "pdf.fonttype": 42, "ps.fonttype": 42})
    return family


def panel_letter(ax, letter, dx=-0.18, dy=1.02):
    ax.text(dx, dy, letter, transform=ax.transAxes, fontweight="bold", fontsize=10, va="bottom", ha="left")


def wilson(k, n, z=1.959964):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(c - h, 0.0), min(c + h, 1.0)


def rng2(s):
    return tuple(float(x) for x in str(s).split("–"))


def minus(x, fmt="{:+.1f}"):
    return fmt.format(x).replace("-", "−")


def save(fig, out, stem):
    path = out / f"{stem}.pdf"
    fig.savefig(path)
    chk = globals().get("check_figure")
    if chk:
        chk(fig, str(path), final_width_in=7.2, min_pt=7)
    plt.close(fig)
    print("wrote", stem)


# ----------------------------------------------------------------------------------------------- schematic helpers
def canvas(W, H):
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    return fig, ax


def rbox(ax, x, y, w, h, fc="white", ec=G2, lw=0.8, r=0.06, ls="-", z=1):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw, ls=ls, zorder=z)
    ax.add_patch(p)
    return p


def card(ax, x, y, w, h, title, color, hh=0.25, size=9, r=0.07, z=2, tag=None):
    body = rbox(ax, x, y, w, h, fc="white", ec="none", r=r, z=z)
    hdr = Rectangle((x, y + h - hh), w, hh, fc=color, ec="none", zorder=z + 0.1)
    ax.add_patch(hdr); hdr.set_clip_path(body)
    rbox(ax, x, y, w, h, fc="none", ec=G2, lw=0.8, r=r, z=z + 0.2)
    yc = y + h - hh / 2
    ax.text(x + 0.10, yc, title, ha="left", va="center", fontsize=size, fontweight="bold", color="white", zorder=z + 0.4)
    if tag:
        ax.text(x + w - 0.09, yc, tag, ha="right", va="center", fontsize=7, color="white", zorder=z + 0.4)


def arrow(ax, x0, y0, x1, y1, color=G6, lw=1.0, z=3, ms=7):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=ms, color=color, lw=lw,
                                 zorder=z, shrinkA=0, shrinkB=0))


def icon_detect(ax, x, y, r=0.055, color=G5, z=5):
    ax.add_patch(Circle((x, y), r, fc="white", ec=color, lw=0.9, zorder=z))
    ax.add_patch(Circle((x, y), r * 0.38, fc=color, ec="none", zorder=z + 0.1))


def num_badge(ax, x, y, n, color, r=0.07, z=5, size=7):
    ax.add_patch(Circle((x, y), r, fc=color, ec="none", zorder=z))
    ax.text(x, y - 0.004, str(n), ha="center", va="center", fontsize=size, fontweight="bold", color="white", zorder=z + 0.1)


def text_width(fig, ax, s, size=7, weight="normal"):
    t = ax.text(0, 0, s, fontsize=size, fontweight=weight)
    w = t.get_window_extent(renderer=fig.canvas.get_renderer()).width / fig.dpi
    t.remove()
    return w


def advance(fig, ax, s, size=7, weight="normal"):
    return text_width(fig, ax, "x" + s + "x", size, weight) - text_width(fig, ax, "xx", size, weight)


def rich(fig, ax, x, y, segs, size=7, z=6):
    """One line of text from (text, style) pieces; style: color, weight, hl (fill), hlec (edge), ul (underline)."""
    for s, st in segs:
        w = advance(fig, ax, s, size, st.get("weight", "normal"))
        pad = 0.028 if st.get("hl") else 0.0
        x += pad
        if st.get("hl"):
            rbox(ax, x - 0.012, y - 0.052, w + 0.024, 0.104, fc=st["hl"], ec=st.get("hlec", "none"), lw=0.6, r=0.02, z=z - 0.5)
        if st.get("ul"):
            ax.plot([x, x + w], [y - 0.055, y - 0.055], color=st["ul"], lw=1.1, solid_capstyle="butt", zorder=z - 0.4)
        ax.text(x, y, s, ha="left", va="center", fontsize=size, fontweight=st.get("weight", "normal"),
                color=st.get("color", INK), zorder=z)
        x += w + pad
    return x


# ----------------------------------------------------------------------------------------------- Fig. 2
def fig2(out, **_):
    """Study design: schematic from the Data section and Table S3; no data plotted."""
    L_TEAL, L_AMB = "#8CC2BA", "#E3B98F"
    W, H = 7.0, 3.78
    fig, ax = canvas(W, H)

    def T(x, y, s, size=7, w="normal", c=INK, **kw):
        return ax.text(x, y, s, fontsize=size, fontweight=w, color=c, va=kw.pop("va", "center"), ha=kw.pop("ha", "left"), **kw)

    T(0.0, 3.32, "DATA", 8, c=G5); T(0.0, 1.90, "USED\nFOR", 8, c=G5, linespacing=1.2)
    T(0.0, 0.69, "FROZEN\n(2026)", 8, c=G5, linespacing=1.2)
    cards = [(0.78, 1.18, "KiTS23", TEAL, "public", ["489 contrast CT", "kidney + lesion masks", "USA, 2010–2022"]),
             (2.02, 1.18, "AMOS22", TEAL, "public", ["300 CT", "15-organ masks", "China, 2018–2021"]),
             (3.26, 3.74, "Merlin", AMB, "public", ["12,421 CT with reports", "finding labels mined from the report text", "USA (Stanford), 2012–2018"])]
    for x, w, name, col, tag, lines in cards:
        card(ax, x, 2.88, w, 0.88, name, col, hh=0.25, size=9, tag=tag)
        T(x + 0.1, 3.35, lines[0], 8, "bold", INK); T(x + 0.1, 3.18, lines[1], 7, c=G7); T(x + 0.1, 3.02, lines[2], 7, c=G5)
        arrow(ax, x + w / 2, 2.86, x + w / 2, 2.69, color=G4, lw=0.9, ms=6)

    def split_bar(x, y, w, parts, col, light, h=0.27):
        tot = sum(n for _, n in parts); xx = x
        for i, (lab, n) in enumerate(parts):
            ww = w * n / tot
            fc, ec, tc = (col, col, "white") if i == 0 else (light, light, INK) if i == 1 else ("white", col, col)
            ax.add_patch(Rectangle((xx, y), ww, h, fc=fc, ec=ec, lw=0.9, zorder=4))
            T(xx + ww / 2, y + h / 2, lab, 7, "bold" if i != 1 else "normal", tc, ha="center", zorder=5, linespacing=1.0)
            xx += ww

    def bullets(x, y0, items, col, dy=0.16):
        for i, s in enumerate(items):
            yy = y0 - i * dy
            if not s.startswith(" "):
                ax.add_patch(Rectangle((x, yy - 0.03), 0.06, 0.06, fc=col, ec="none", zorder=4))
            T(x + 0.12, yy, s.strip(), 7, c=INK)

    rbox(ax, 0.78, 1.12, 2.42, 1.54, fc=T_TEAL, ec=G2, lw=0.8, r=0.07, z=1)
    T(0.90, 2.51, "Segmenter: one split of 789 cases", 8, "bold", TEAL)
    split_bar(0.90, 2.12, 2.18, [("training 553", 553), ("val.\n118", 118), ("test\n118", 118)], TEAL, L_TEAL)
    T(0.90, 1.99, "KiTS23 343 / 73 / 73  ·  AMOS22 210 / 45 / 45", 7, c=G6)
    bullets(0.92, 1.78, ["nnU-Net trained on the same split", "test: Dice against human masks,",
                         " with nnU-Net and TotalSegmentator", "test: kidney size, 231 kidneys"], TEAL)
    rbox(ax, 3.26, 1.12, 3.74, 1.54, fc=T_AMB, ec=G2, lw=0.8, r=0.07, z=1)
    T(3.38, 2.51, "Rules fitted on one split, run once", 8, "bold", AMB)
    split_bar(3.38, 2.12, 3.50, [("training 7,466", 7466), ("val.\n2,451", 2451), ("test\n2,504", 2504)], AMB, L_AMB)
    T(3.38, 1.99, "patient-level split, as released", 7, c=G6)
    bullets(3.40, 1.80, ["train: rules fitted; lesion rules", " designed on 81 scans, set aside", "test: each rule run once; blinded reads",
                         "test: 476-scan set, six systems", "test: reader study, 180 sections"], AMB, dy=0.142)
    pills = [("26 Sep", "segmenter", "cohort run"), ("Oct", "engine 8.3.4", "cyst read,\ncohort run"),
             ("21 Oct", "evaluation\nset (476)", "generator\nruns"), ("23 Oct", "claims 9.2", "report\ncomparison"),
             ("21 Nov", "parser v5", "comparison,\nreader study"),
             ("5 Dec", "ablation\nplan", "ablations"), ("9 Dec", "amendment\nA1b", "A1b")]
    n = len(pills); gap = 0.11; pw = (W - 0.78 - gap * (n - 1)) / n
    ax.plot([0.78, W - 0.02], [0.69, 0.69], color=G3, lw=0.9, zorder=0)
    for i, (date, comp, after) in enumerate(pills):
        x = 0.78 + i * (pw + gap)
        rbox(ax, x, 0.46, pw, 0.46, fc="white", ec=G3, lw=0.8, r=0.08, z=2)
        T(x + pw / 2, 0.81, date, 8, "bold", INK, ha="center")
        T(x + pw / 2, 0.59, comp, 7, c=G7, ha="center", linespacing=1.05)
        T(x + pw / 2, 0.36, after, 7, c=G5, ha="center", va="top", linespacing=1.05)
        if i < n - 1:
            arrow(ax, x + pw + 0.012, 0.69, x + pw + gap - 0.012, 0.69, color=G4, lw=0.8, ms=5)
    T(0.0, 0.30, "then:", 7, c=G5)
    save(fig, out, "fig2_design")


# ----------------------------------------------------------------------------------------------- Fig. 3
def fig3(out, res, **_):
    """The verifier: schematic on the synthetic report of Box 1 (no patient data) and ablation A1b."""
    s = pd.read_csv(res / "ablations/A1b_summary_opus.csv"); s.index = s.measure.str.strip()
    f = pd.read_csv(res / "ablations/A1b_followup.csv"); f.index = f.measure.str.strip()
    cc, fc_ = s.loc["changed rewrites blocked (sensitivity)"], s.loc["faithful rewrites blocked (false alarm)"]
    cf, ff = f.loc["full verifier: changed rewrites issued"], f.loc["full verifier: faithful rewrites rejected"]
    bars = {"changed": [(int(cc.k), int(cc.n)), (int(cf.n - cf.k), int(cf.n))],
            "faithful": [(int(fc_.k), int(fc_.n)), (int(ff.k), int(ff.n))]}
    W, H = 7.0, 2.85
    fig, ax = canvas(W, H)
    HL = dict(hl=T_AMB, hlec=AMB); UL = dict(ul=PURP); SEC = dict(weight="bold", color=SLATE)
    X0 = 0.15
    card(ax, X0, 0.08, 1.22, 2.58, "Claims", AMB, hh=0.25)
    yy = [2.22]

    def cap(t):
        ax.text(X0 + 0.1, yy[0], t, fontsize=7, color=G5, va="center"); yy[0] -= 0.16

    def kv(k, v):
        rich(fig, ax, X0 + 0.1, yy[0], [(k, {}), (v, HL)]); yy[0] -= 0.16
    cap("RIGHT KIDNEY"); kv("length", "11.2 cm"); kv("volume", "182 mL"); kv("cysts", "3.4, 1.2 cm"); yy[0] -= 0.05
    cap("LEFT KIDNEY"); kv("length", "11.2 cm"); kv("volume", "182 mL"); kv("cyst", "1.0 cm"); yy[0] -= 0.05
    cap("NOT STATED")
    ax.text(X0 + 0.1, yy[0] + 0.06, "hydronephrosis, calculi:\nwithheld · mass: not\nassessed", fontsize=7, color=INK, va="top", linespacing=1.25)
    RX = 1.49
    card(ax, RX, 0.08, 2.48, 2.58, "Report (template)", SLATE, hh=0.25)
    lines = [[("EXAMINATION ", SEC), ("CT abdomen, contrast-enhanced", {})],
             [("FINDINGS · KIDNEYS", SEC)],
             [("Right kidney measures", {}), ("11.2", HL), ("cm in length, with", {})],
             [("a volume of", {}), ("182", HL), ("mL. There are 2 ", {}), ("cysts", UL), (" in the", {})],
             [("right kidney, measuring", {}), ("3.4", HL), ("cm and", {}), ("1.2", HL), ("cm.", {})],
             [("Left kidney measures", {}), ("11.2", HL), ("cm in length, with", {})],
             [("a volume of", {}), ("182", HL), ("mL. There is a", {}), ("1.0", HL), ("cm ", {}), ("cyst", UL)],
             [("in the left kidney.", {})],
             [("IMPRESSION ", SEC), ("1. Kidney length: right", {}), ("11.2", HL), ("cm, …", {})],
             [("NOTE ", SEC), ("… Not assessed: ", {}), ("hydronephrosis", UL), (",", {})],
             [("renal calculi", UL), (", ", {}), ("solid renal masses", UL), (", …", {})]]
    for i, segs in enumerate(lines):
        rich(fig, ax, RX + 0.1, 2.22 - i * 0.183, segs)
    arrow(ax, X0 + 1.235, 1.37, RX - 0.015, 1.37, color=G4, lw=0.9, ms=6)
    VX = RX + 2.48 + 0.14
    arrow(ax, RX + 2.495, 1.37, VX - 0.02, 1.37, color=G4, lw=0.9, ms=6)
    ax.text(VX, 2.52, "Verifier", fontsize=9, fontweight="bold", color=SLATE, va="center")
    for i, (n_, c, l1, l2) in enumerate([(1, AMB, "numbers", "= claims"), (2, PURP, "parser reads", "= claims"), (3, SLATE, "layout", "complete")]):
        y0 = 2.20 - i * 0.40
        num_badge(ax, VX + 0.08, y0, n_, c, r=0.075)
        ax.text(VX + 0.21, y0 + 0.07, l1, fontsize=8, color=INK, va="center"); ax.text(VX + 0.21, y0 - 0.08, l2, fontsize=8, color=INK, va="center")
    arrow(ax, VX + 0.43, 1.16, VX + 0.43, 0.98, color=G6, lw=1.0, ms=7)
    rbox(ax, VX, 0.62, 0.86, 0.33, fc=SLATE, ec="none", r=0.06, z=3)
    ax.text(VX + 0.43, 0.785, "Issued", fontsize=9, fontweight="bold", color="white", ha="center", va="center", zorder=4)
    ax.text(VX, 0.40, "any check fails:\nnot issued", fontsize=7, color=G5, va="center", linespacing=1.2)
    ax.text(0.0, H - 0.02, "a", fontsize=10, fontweight="bold", va="top", ha="left")
    axb = fig.add_axes([5.62 / W, 0.95 / H, 1.30 / W, 1.25 / H])
    for gi, (key, lab) in enumerate([("changed", "Meaning\nchanged (12)"), ("faithful", "Faithful\n(464)")]):
        for bi, c in enumerate((G4, SLATE)):
            k, n = bars[key][bi]; p = k / n; lo, hi = wilson(k, n); x = gi + (bi - 0.5) * 0.36
            axb.bar(x, p, width=0.32, color=c, zorder=2)
            if p == 0:
                axb.plot([x - 0.16, x + 0.16], [0, 0], color=c, lw=2.2, solid_capstyle="butt", zorder=3)
            axb.plot([x, x], [lo, hi], color=INK, lw=0.7, zorder=4)
            axb.text(x, hi + 0.03, f"{k}/{n}", ha="center", va="bottom", fontsize=7)
    axb.set_xticks([0, 1]); axb.set_xticklabels(["Meaning\nchanged (12)", "Faithful\n(464)"]); axb.tick_params(axis="x", length=0)
    axb.set_xlim(-0.5, 1.5); axb.set_ylim(0, 1.18); axb.set_yticks([0, 0.5, 1]); axb.set_ylabel("Share of rewrites rejected")
    axb.set_title("Checks 1–2 missed all\n12 meaning changes", loc="left")
    axb.legend(handles=[Patch(color=G4, label="content checks 1–2"), Patch(color=SLATE, label="all three checks")], loc="upper left",
               bbox_to_anchor=(-0.05, -0.36), ncol=1, handlelength=0.9, handletextpad=0.3, borderaxespad=0, labelspacing=0.3)
    panel_letter(axb, "b", dx=-0.5)
    save(fig, out, "fig3_verifier")


# ----------------------------------------------------------------------------------------------- Fig. 4
def fig4(out, res, **_):
    """Segmentation on the 118 test cases and what it does to printed lengths (A2)."""
    d = pd.read_csv(res / "ablations/A2_test_dice.csv").replace({"segmenter": {"ours": "Ours"}})
    les = pd.read_csv(res / "stage13/nnunet_vs_ours_test.csv")[["case", "lesion_ml"]]
    k = pd.read_csv(res / "ablations/A2_test_kidneys.csv").replace({"seg": {"ours": "Ours", "nnunet": "nnU-Net", "ts": "TotalSegmentator"}})

    def cm(s):
        try:
            return float(str(s).split()[0])
        except Exception:
            return np.nan
    k["a"], k["b"] = k.length_gt.map(cm), k.length_seg.map(cm)
    both = k[k.stated_gt & k.stated_seg & k.a.notna() & k.b.notna()]
    off = both.assign(off=(both.b - both.a).abs() > 0.5 + 1e-9).groupby("seg").off.agg(["sum", "count"])
    order = ["Ours", "nnU-Net", "TotalSegmentator"]; MK = {"Ours": "o", "nnU-Net": "s", "TotalSegmentator": "^"}
    fig = plt.figure(figsize=(6.9, 2.6))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.35, 1.2, 0.95], wspace=0.5, left=0.08, right=0.93, top=0.79, bottom=0.17)
    axa, axb, axc = (fig.add_subplot(gs[0, i]) for i in range(3))
    FLOOR = 0.80; rng = np.random.default_rng(5)
    for gi, src in enumerate(["KiTS23", "AMOS22"]):
        for si, seg in enumerate(order):
            x0 = gi * 3.8 + si * 1.05
            v = d[(d.src == src) & (d.segmenter == seg)].dice.to_numpy(); lo = v < FLOOR
            jit = rng.uniform(-0.2, 0.2, len(v))
            axa.scatter(x0 + jit[~lo], v[~lo], s=6, marker=MK[seg], color=SEG[seg], alpha=0.6, linewidths=0, zorder=2)
            if lo.any():
                axa.scatter(x0 + jit[lo], np.full(lo.sum(), FLOOR + 0.004), s=13, marker="v", facecolors="none",
                            edgecolors=SEG[seg], linewidths=0.8, zorder=3)
            med = np.median(v)
            axa.plot([x0 - 0.34, x0 + 0.34], [med, med], color=INK, lw=1.6, zorder=4)
            axa.text(x0, 1.004, f"{med:.3f}", ha="center", va="bottom", fontsize=7, color=INK)
    axa.set_xticks([1.05, 3.8 + 1.05])
    axa.set_xticklabels([f"KiTS23 ({len(d[d.src == 'KiTS23']) // 3} cases)", f"AMOS22 ({len(d[d.src == 'AMOS22']) // 3} cases)"])
    axa.tick_params(axis="x", length=0); axa.set_ylim(FLOOR - 0.004, 1.022); axa.set_xlim(-0.55, 3.8 + 2.65)
    axa.set_ylabel("Dice against the human mask"); axa.set_title("nnU-Net is better on every case", loc="left")
    m = d[d.src == "KiTS23"].merge(les, on="case")
    for seg in order:
        mm = m[m.segmenter == seg]
        axb.scatter(mm.lesion_ml, mm.vol_ratio, s=10, color=SEG[seg], alpha=0.8, linewidths=0, marker=MK[seg], zorder=2)
    axb.axhline(1.0, color=G3, lw=0.8, zorder=1)
    axb.set_xscale("log"); axb.set_xticks([1, 10, 100, 1000]); axb.set_xticklabels(["1", "10", "100", "1k"])
    axb.set_ylim(np.floor(m.vol_ratio.min() * 10) / 10 - 0.02, np.ceil(m.vol_ratio.max() * 10) / 10 + 0.02)
    axb.set_xlabel("Tumour and cyst volume (mL), KiTS23"); axb.set_ylabel("Predicted / reference volume")
    axb.set_title("TotalSegmentator drops the tumour", loc="left")
    yy = np.arange(len(order))[::-1]
    for yi, seg in zip(yy, order):
        r = off.loc[seg]; p = r["sum"] / r["count"]
        axc.barh(yi, 100 * p, height=0.55, color=SEG[seg])
        axc.text(100 * p + 0.3, yi, f"{100 * p:.1f}%  ({int(r['sum'])}/{int(r['count'])})", va="center", fontsize=7)
    axc.set_yticks(yy); axc.set_yticklabels(["Ours", "nnU-Net", "TotalSeg."])
    axc.set_xlim(0, 12); axc.set_xlabel("Printed lengths off by > 5 mm (%)"); axc.set_ylim(-0.6, 2.6)
    axc.set_title("Same length error\nfor ours and nnU-Net", loc="left")
    fig.legend(handles=[Line2D([], [], ls="", marker=MK[s], color=SEG[s], markersize=5, label=s) for s in order],
               loc="upper left", bbox_to_anchor=(0.08, 0.995), ncol=3, frameon=False, handletextpad=0.25, columnspacing=1.4)
    for ax, l in zip((axa, axb, axc), "abc"):
        panel_letter(ax, l)
    save(fig, out, "fig4_segmentation")


# ----------------------------------------------------------------------------------------------- Fig. 5
def fig5(out, res, **_):
    """Detected but not stated: hydronephrosis, stones, masses."""
    sd = pd.read_csv(res / "compare/stone_detector_vs_baselines.csv").set_index("model")
    s3 = pd.read_csv(res / "ablations/A3_stones.csv"); h3 = pd.read_csv(res / "ablations/A3_hydro.csv")
    st_m = s3[(s3.dataset == "Merlin test, contrast") & (s3.level == "kidney") & s3.frozen].iloc[0]
    hy_m = h3[(h3.dataset == "Merlin test (contrast + native)") & (h3.level == "scan") & h3.frozen].iloc[0]
    # AUCs of the sinus fluid fraction, printed by notebook 09_claims (cell 8: train 0.751, 0.721-0.782; test 0.780,
    # 0.733-0.827); control labels across the cohort by notebook 01 (cell 35): 0.483 to 0.540.
    auc = [("Merlin train", 0.751, 0.721, 0.782, NAVY, False), ("Merlin test", 0.780, 0.733, 0.827, NAVY, True)]
    ctrl = (0.483, 0.540)
    read = (0.0, *wilson(0, 40))      # blinded read: 0 of 40 "present" scans on the claimed side (notebook 09_claims, 09.7)
    pres = [("Rule, Merlin test", hy_m.ppv, *rng2(hy_m.ppv_ci), NAVY), ("Blinded read", *read, INK)]
    W, H = 7.0, 4.5
    fig, ax = canvas(W, H)

    def axes_at(x, y, w, h):
        return fig.add_axes([x / W, y / H, w / W, h / H])
    for x, s in ((0.0, "FINDING"), (5.78, "DECISION")):
        ax.text(x, H - 0.1, s, fontsize=8, color=G5, ha="left", va="top")
    rows = {"hydro": (2.66, 1.58), "stone": (0.80, 1.70), "mass": (0.06, 0.50)}

    def finding(key, title, lines, icon=True):
        y, h = rows[key]
        rbox(ax, 0.0, y, 1.27, h, fc="white", ec=G4, lw=0.9, ls=(0, (3, 2)), r=0.07, z=2)
        ty = y + h - 0.2 if key != "mass" else y + h / 2
        if icon:
            icon_detect(ax, 0.15, ty, r=0.055, color=G5)
        ax.text(0.27 if icon else 0.1, ty, title, fontsize=9, fontweight="bold", color=INK, va="center")
        yy = ty - 0.27
        for capt, val in lines:
            ax.text(0.1, yy, capt, fontsize=7, color=G5, va="center"); yy -= 0.15
            ax.text(0.1, yy, val, fontsize=7, color=INK, va="top", linespacing=1.2); yy -= 0.17 + 0.13 * (val.count("\n") + 1)
    finding("hydro", "Hydronephrosis", [("MEASURED", "sinus fluid fraction"), ("REFERENCE", "Merlin label;\nblinded read")])
    finding("stone", "Renal stones", [("MEASURED", "dense foci,\npeak ≥ 400 HU"), ("REFERENCE", "report text,\nkidney level")])
    finding("mass", "Renal masses", [], icon=False)

    def decision(key, head, lines):
        y, h = rows[key]
        if key == "mass":
            by, bh = y, h
        else:
            bh = 0.30 + 0.145 * len(lines); by = y + h - bh
        rbox(ax, 5.78, by, 1.2, bh, fc=T_SLATE, ec=G3, lw=0.8, r=0.07, z=2)
        ax.text(5.88, by + bh - (0.16 if lines else bh / 2), head, fontsize=9, fontweight="bold", color=INK, va="center")
        for i, l in enumerate(lines):
            ax.text(5.88, by + bh - 0.36 - 0.145 * i, l, fontsize=7, color=G7, va="center")
    decision("hydro", "Not stated", ["“present” PPV 0.56 on", "the test split; read 0/40", "on the claimed side"])
    decision("stone", "Not stated", ["PPV 0.754 on the test", "split, below the bar"])
    decision("mass", "Not assessed", [])
    a1 = axes_at(2.02, 3.02, 1.55, 0.78)
    a1.axvspan(*ctrl, color=G2, alpha=0.7, lw=0, zorder=0)
    a1.text(ctrl[1] + 0.006, 1.72, "control labels", ha="left", va="center", fontsize=7, color=G6)
    for i, (lab, v, lo, hi, c, filled) in enumerate(auc):
        a1.plot([lo, hi], [1 - i, 1 - i], color=c, lw=1.1); a1.plot(v, 1 - i, "o", ms=4.6, color=c, mfc=c if filled else "white", mew=1.1, zorder=3)
    a1.set_yticks([1, 0]); a1.set_yticklabels([a[0] for a in auc]); a1.tick_params(axis="y", length=0)
    a1.set_xlim(0.45, 0.86); a1.set_xticks([0.5, 0.6, 0.7, 0.8]); a1.set_ylim(-0.5, 2.0)
    a1.set_xlabel("AUC of the sinus fluid fraction"); a1.set_title("Separates hydronephrosis,\nnot the control labels", loc="left")
    b1 = axes_at(4.38, 3.02, 1.22, 0.78)
    for i, (lab, v, lo, hi, c) in enumerate(pres):
        b1.plot([lo, hi], [1 - i, 1 - i], color=c, lw=1.1); b1.plot(v, 1 - i, "o", ms=4.6, color=c, zorder=3)
    b1.axvline(0.80, color=G5, lw=0.9, ls=(0, (4, 2)), zorder=1); b1.text(0.80, 1.72, "bar 0.80", ha="center", va="center", fontsize=7, color=G6)
    b1.set_yticks([1, 0]); b1.set_yticklabels([p[0] for p in pres]); b1.tick_params(axis="y", length=0)
    b1.set_xlim(-0.02, 1.02); b1.set_ylim(-0.5, 2.0); b1.set_xticks([0, 0.5, 1])
    b1.set_xlabel("Precision of “present”"); b1.set_title("“Present” calls fall\nshort of the bar", loc="left")
    a2 = axes_at(2.02, 1.12, 1.55, 1.06)
    for key, c, mk, mfc in [("ours: stone detector (not stated)", OURS, "D", "white"), ("nv_reason_ct", G6, "o", None),
                            ("medgemma", G4, "o", None), ("hulu32", G4, "o", None), ("merlin", G4, "o", None)]:
        r = sd.loc[key]; (xl, xh), (yl, yh) = rng2(r.recall_ci), rng2(r.precision_ci)
        a2.plot([xl, xh], [r.precision] * 2, color=c, lw=0.8, alpha=0.8); a2.plot([r.recall] * 2, [yl, yh], color=c, lw=0.8, alpha=0.8)
        a2.plot(r.recall, r.precision, mk, ms=5 if mk == "D" else 4.2, color=c, mfc=mfc or c, mew=1.2, zorder=3)
    for lab, (x, y, ha) in {"Ours: detector\n(not stated)": (0.79, 0.58, "center"), "NV-Reason-CT": (0.27, 0.865, "left"),
                            "MedGemma 1.5": (0.085, 1.045, "left"), "Hulu-Med-32B": (0.085, 0.27, "left"), "Merlin": (0.06, 0.06, "left")}.items():
        a2.text(x, y, lab, fontsize=7, ha=ha, va="center", color=OURS if lab.startswith("Ours") else G7,
                fontweight="bold" if lab.startswith("Ours") else "normal")
    a2.set_xlim(-0.03, 1.0); a2.set_ylim(-0.04, 1.12); a2.set_xticks([0, 0.5, 1]); a2.set_yticks([0, 0.5, 1])
    a2.set_xlabel("Recall, stone-labelled scans"); a2.set_ylabel("Precision")
    a2.set_title("The unstated detector finds\nfar more stones (476 scans)", loc="left")
    b2 = axes_at(4.38, 1.30, 1.22, 0.70)
    for yy, r, c in ((0, st_m, NAVY),):
        for val, ci_, filled, dy in ((r.ppv, r.ppv_ci, True, 0.13), (r.sens, r.sens_ci, False, -0.13)):
            lo, hi = rng2(ci_)
            b2.plot([lo, hi], [yy + dy] * 2, color=c, lw=1.0)
            b2.plot(val, yy + dy, "o", ms=4.4, color=c, mfc=c if filled else "white", mew=1.0, zorder=3)
    b2.axvline(0.80, color=G5, lw=0.9, ls=(0, (4, 2)), zorder=1); b2.text(0.80, 0.62, "bar 0.80", ha="center", va="center", fontsize=7, color=G6)
    b2.set_yticks([0]); b2.set_yticklabels(["Merlin test"]); b2.tick_params(axis="y", length=0)
    b2.set_xlim(-0.02, 1.02); b2.set_ylim(-0.45, 0.8); b2.set_xticks([0, 0.5, 1])
    b2.set_xlabel("Kidney-level PPV (filled)\nor sensitivity (open)"); b2.set_title("Kidney-level PPV misses\nthe bar on Merlin", loc="left")
    rbox(ax, 1.40, rows["mass"][0], 4.25, rows["mass"][1], fc="white", ec=G3, lw=0.8, ls=(0, (3, 2)), r=0.07, z=2)
    ax.text(1.40 + 4.25 / 2, rows["mass"][0] + rows["mass"][1] / 2, "No detector for solid renal masses was validated.",
            ha="center", va="center", fontsize=8, color=G6)
    for a, l in zip((a1, b1, a2, b2), "abcd"):
        panel_letter(a, l, dx=-0.08 if a is a2 else -0.42, dy=1.08)
    save(fig, out, "fig5_unstated")


# ----------------------------------------------------------------------------------------------- Fig. 6
def fig6(out, res, **_):
    """Kidney statements of six systems on the 476 Merlin evaluation scans."""
    a = pd.read_csv(res / "compare/accuracy.csv"); a["system"] = a.model.map(MODEL_KEY)
    s = pd.read_csv(res / "compare/stone_detector_vs_baselines.csv"); det = s[s.model.str.contains("detector")].iloc[0]
    findings = [("cyst", "Cysts"), ("hydronephrosis", "Hydronephrosis"), ("stone", "Stones"), ("mass", "Masses")]
    npos = a.groupby("finding").n_label_pos.first(); rows = SYSTEMS + ["Stone detector"]
    fig, axes = plt.subplots(1, 4, figsize=(6.95, 2.6), sharey=True, gridspec_kw=dict(wspace=0.24))
    fig.subplots_adjust(left=0.145, right=0.99, top=0.75, bottom=0.17)
    ypos = {r: i for i, r in enumerate(rows[::-1])}
    for ax, (f, title) in zip(axes, findings):
        sub = a[a.finding == f].set_index("system")
        for name in SYSTEMS:
            r = sub.loc[name]; y = ypos[name]; left = 0
            for val, col in ((r.recall, FOUND), (r.denied, DENIED), (r.silent, SILENT)):
                ax.barh(y, val, left=left, height=0.68, color=col, linewidth=0); left += val
            if name == "Ours":
                ax.barh(y, 1, height=0.68, fill=False, edgecolor=OURS, linewidth=1.5)
        if f == "stone":
            y = ypos["Stone detector"]; left = 0
            for val, col in ((det.recall, FOUND), (det.denied, DENIED), (det.silent, SILENT)):
                ax.barh(y, val, left=left, height=0.68, color=col, linewidth=0, hatch="////", edgecolor="white"); left += val
        else:
            ax.text(0.5, ypos["Stone detector"], "–", ha="center", va="center", color=G4, fontsize=7)
        ax.set_title(f"{title} ({npos[f]} positive)", loc="left", fontsize=8)
        ax.set_xlim(0, 1); ax.set_xticks([0, 0.5, 1]); ax.set_xticklabels(["0", "0.5", "1"])
        ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    axes[0].set_yticks([ypos[r] for r in rows])
    axes[0].set_yticklabels(["Ours (report)", *SYSTEMS[1:], "Ours: stone detector\n(not stated)"])
    for lab in axes[0].get_yticklabels():
        if lab.get_text().startswith("Ours"):
            lab.set_color(OURS); lab.set_fontweight("bold")
    fig.supxlabel("Share of label-positive scans (weighted to the 2,339-scan test pool)", fontsize=8, y=0.015)
    fig.legend(handles=[Patch(color=FOUND, label="Found (stated present)"), Patch(color=DENIED, label="Denied (stated absent)"),
                        Patch(color=SILENT, label="Silent (not stated)")],
               loc="upper left", bbox_to_anchor=(0.145, 0.995), ncol=3, frameon=False, handlelength=1.1, columnspacing=1.6)
    for ax, l in zip(axes, "abcd"):
        panel_letter(ax, l, dx=-0.1, dy=1.06)
    save(fig, out, "fig6_statements")


# ----------------------------------------------------------------------------------------------- Fig. 7
def fig7(out, res, **_):
    """Blinded review of 180 kidney sections by a radiologist and two LLM raters."""
    r = pd.read_csv(res / "stage14/review_summary_radiologist.csv"); r["system"] = r.system.map(MODEL_KEY); r = r.set_index("system")
    t = pd.read_csv(res / "stage14/three_raters_per_system.csv", header=[0, 1], index_col=0); t.index = t.index.map(lambda s: MODEL_KEY.get(s, s))

    def ci(s):
        m = re.match(r"([\d.]+) \(([\d.]+)–([\d.]+)\)", s); return tuple(float(x) for x in m.groups())
    fig, (axa, axb, axc) = plt.subplots(1, 3, figsize=(6.95, 2.5), sharey=True, gridspec_kw=dict(width_ratios=[1.2, 1.0, 1.0], wspace=0.16))
    fig.subplots_adjust(left=0.13, right=0.985, top=0.70, bottom=0.17)
    y = {s: i for i, s in enumerate(SYSTEMS[::-1])}
    kinds = [("false / report", FALSE, "False"), ("denied / report", DENIED, "Denied"), ("side / report", G6, "Wrong side"), ("size / report", G3, "Wrong size")]
    mkr = (("llm_opus", "D"), ("llm_sol", "o"))
    for s in SYSTEMS:
        left = 0
        for col, colr, _ in kinds:
            v = r.loc[s, col]; axa.barh(y[s], v, left=left, height=0.62, color=colr, linewidth=0); left += v
        marks = [t.loc[s, ("commission", rt)] for rt, _ in mkr]
        for (rt, mk), v in zip(mkr, marks):
            axa.plot(v, y[s], mk, ms=3.2, mfc="white", mec=INK, mew=0.7, zorder=4)
        axa.text(max([left, *marks]) + 0.08, y[s], f"{t.loc[s, ('commission', 'radiologist')]:.2f}", va="center", fontsize=7, color=INK)
    axa.set_xlim(0, 2.85); axa.set_xlabel("Commission errors per section"); axa.set_title("Ours: no false, denied or side error", loc="left")
    for s in SYSTEMS:
        v = r.loc[s, "missed / report"]; axb.barh(y[s], v, height=0.62, color=SILENT, linewidth=0)
        marks = [t.loc[s, ("missed", rt)] for rt, _ in mkr]
        for (rt, mk), m_ in zip(mkr, marks):
            axb.plot(m_, y[s], mk, ms=3.2, mfc="white", mec=INK, mew=0.7, zorder=4)
        axb.text(max([v, *marks]) + 0.08, y[s], f"{v:.2f}", va="center", fontsize=7)
    axb.set_xlim(0, 3.3); axb.set_xlabel("Missed findings per section"); axb.set_title("Ours errs by silence", loc="left")
    for s in SYSTEMS:
        p, lo, hi = ci(r.loc[s, "acceptable"]); col = OURS if s == "Ours" else G5
        axc.plot([lo, hi], [y[s], y[s]], color=col, lw=1.2, solid_capstyle="butt"); axc.plot(p, y[s], "s", ms=4.2, color=col, zorder=3)
        for rt, mk in mkr:
            axc.plot(t.loc[s, ("acceptable", rt)], y[s], mk, ms=3.2, mfc="white", mec=INK, mew=0.7, zorder=4)
    axc.set_xlim(0, 0.75); axc.set_xticks([0, 0.25, 0.5, 0.75]); axc.set_xlabel("Share judged acceptable")
    axc.set_title("Ours ties for most acceptable", loc="left")
    axa.set_yticks([y[s] for s in SYSTEMS]); axa.set_yticklabels(SYSTEMS)
    for lab in axa.get_yticklabels():
        if lab.get_text() == "Ours":
            lab.set_color(OURS); lab.set_fontweight("bold")
    for ax in (axa, axb, axc):
        ax.tick_params(axis="y", length=0)
    fig.legend(handles=[Patch(color=c, label=l) for _, c, l in kinds] + [
        Line2D([], [], ls="", marker="s", color=G5, ms=4, label="Radiologist (95% CI)"),
        Line2D([], [], ls="", marker="D", mfc="white", mec=INK, ms=3.5, label="Claude Opus 5.5"),
        Line2D([], [], ls="", marker="o", mfc="white", mec=INK, ms=3.5, label="Sol 6.2")],
        loc="upper left", bbox_to_anchor=(0.13, 0.995), ncol=4, frameon=False, handlelength=1.0, columnspacing=1.2, handletextpad=0.4)
    for ax, l in zip((axa, axb, axc), "abc"):
        panel_letter(ax, l, dx=-0.08, dy=1.04)
    save(fig, out, "fig7_reader_study")


# ----------------------------------------------------------------------------------------------- Fig. 9
def fig9(out, res, **_):
    """Ablation A3: lower thresholds for stones and hydronephrosis."""
    def cis(col):
        return np.array([rng2(c) for c in col])
    s3 = pd.read_csv(res / "ablations/A3_stones.csv"); h3 = pd.read_csv(res / "ablations/A3_hydro.csv")
    S = {"merlin": s3[(s3.dataset == "Merlin test, contrast") & (s3.level == "kidney")]}
    Hh = {"merlin": h3[(h3.dataset == "Merlin test (contrast + native)") & (h3.level == "scan")]}
    fig = plt.figure(figsize=(6.95, 2.85))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.0], wspace=0.10, left=0.075, right=0.985, top=0.70, bottom=0.17)
    axa = fig.add_subplot(gs[0, 0]); axb = fig.add_subplot(gs[0, 1], sharey=axa)

    def curves(ax, D, xcol, frozen):
        for k, d in D.items():
            x = d[xcol].to_numpy(); c = DS[k]; ppv, sens = d.ppv.to_numpy(), d.sens.to_numpy(); pci = cis(d.ppv_ci)
            ax.errorbar(x, ppv, yerr=[ppv - pci[:, 0], pci[:, 1] - ppv], fmt="-o", color=c, ms=3.4, lw=1.2, elinewidth=0.6, capsize=0, zorder=3)
            ax.plot(x, sens, "--o", color=c, ms=3.4, mfc="white", mew=0.9, lw=1.0, zorder=2)
        ax.axhline(0.80, color=G5, lw=0.9, ls=(0, (4, 2)), zorder=1); ax.axvline(frozen, color=G4, lw=0.8, ls=":", zorder=1)
        ax.set_ylim(-0.03, 1.03)
    curves(axa, S, "peak_hu", 400)
    axa.set_xlim(260, 1040); axa.set_xticks([300, 400, 500, 600, 800, 1000]); axa.set_ylabel("PPV or sensitivity")
    axa.text(408, 0.06, "frozen\n400 HU", fontsize=7, color=G6, ha="left", va="bottom")
    axa.set_xlabel("Peak threshold (HU)"); axa.set_title("Stones: on Merlin, PPV reaches\n0.80 only from 500 HU", loc="left")
    curves(axb, Hh, "t_present", 0.423386)
    axb.set_xlim(0.235, 0.655); axb.set_xticks([0.25, 0.35, 0.45, 0.55, 0.65]); axb.tick_params(axis="y", labelleft=False)
    axb.text(0.429, 1.0, "frozen\n0.423", fontsize=7, color=G6, ha="left", va="top")
    axb.set_xlabel("Fluid-fraction threshold for “present”"); axb.set_title("Hydronephrosis: no threshold\nreaches the bar", loc="left")
    fig.legend(handles=[Line2D([], [], color=NAVY, marker="o", ms=4, lw=1.2, label="Merlin test split"),
                        Line2D([], [], color=G6, marker="o", ms=4, lw=1.2, label="PPV (95% CI)"),
                        Line2D([], [], color=G6, marker="o", ms=4, mfc="white", lw=1.0, ls="--", label="Sensitivity"),
                        Line2D([], [], color=G5, lw=0.9, ls=(0, (4, 2)), label="Bar, PPV 0.80")],
               loc="upper left", bbox_to_anchor=(0.075, 0.995), ncol=4, frameon=False, handlelength=1.8, columnspacing=1.1, handletextpad=0.4)
    for ax, l in zip((axa, axb), "ab"):
        panel_letter(ax, l)
    save(fig, out, "fig9_ablations")


# ----------------------------------------------------------------------------------------------- Figs. S1-S4
def figS1(out, res, **_):
    tl = pd.read_csv(res / "segmenter/ckpt_01_training_log.csv")
    v = tl.dropna(subset=["val_dice"]); best = v.loc[v.val_dice.idxmax()]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.9, 2.25), gridspec_kw=dict(wspace=0.4))
    fig.subplots_adjust(left=0.085, right=0.985, top=0.84, bottom=0.2)
    a1.plot(tl.epoch, tl.loss, color=TEAL, lw=1.2)
    a1.set_xlabel("Epoch"); a1.set_ylabel("Training loss (Dice + CE)"); a1.set_xlim(0, 122); a1.set_ylim(0, 1.0)
    a1.set_title("Training loss falls steadily", loc="left")
    a2.plot(v.epoch, v.val_dice, "-o", color=TEAL, ms=3, lw=1.1)
    a2.plot(best.epoch, best.val_dice, "o", ms=6, mfc="none", mec=INK, mew=1.0)
    a2.annotate(f"best {best.val_dice:.3f}, epoch {int(best.epoch)}", (best.epoch, best.val_dice), xytext=(-8, -22), textcoords="offset points",
                ha="right", fontsize=7, arrowprops=dict(arrowstyle="-", color=G5, lw=0.6))
    a2.set_xlabel("Epoch"); a2.set_ylabel("Validation Dice (118 cases)"); a2.set_xlim(0, 125); a2.set_ylim(0.15, 1.0)
    a2.set_title("Validation Dice peaks at the last check", loc="left")
    for ax, l in zip((a1, a2), "ab"):
        panel_letter(ax, l, dx=-0.2)
    save(fig, out, "figS1_training")


def figS2(out, priv, **_):
    pp = pd.read_parquet(priv / "stage8/measurement_agreement_pairs.parquet")
    pp = pp[pp.reliable & pp.length_mm_pred.notna() & pp.length_mm_gt.notna() & pp.volume_ml_pred.notna() & pp.volume_ml_gt.notna()]
    fig, axs = plt.subplots(1, 2, figsize=(6.9, 2.6), gridspec_kw=dict(wspace=0.42))
    fig.subplots_adjust(left=0.085, right=0.95, top=0.74, bottom=0.18)
    dsc = {"kits23": ("KiTS23", NAVY, "o"), "amos22": ("AMOS22", AMB, "^")}
    for ax, m, unit, title in ((axs[0], "length_mm", "mm", "Length: bias +0.2 mm"), (axs[1], "volume_ml", "mL", "Volume: AMOS22 runs larger")):
        a, b = pp[f"{m}_pred"], pp[f"{m}_gt"]; mean, diff = (a + b) / 2, a - b
        for src, (lab, c, mk) in dsc.items():
            sel = pp.src == src
            ax.scatter(mean[sel], diff[sel], s=9, color=c, marker=mk, alpha=0.7, linewidths=0, zorder=2)
        bi, s_ = diff.mean(), diff.std(ddof=1)
        tr = mtrans.blended_transform_factory(ax.transAxes, ax.transData)
        for yv, ls, c in ((bi, "-", INK), (bi - 1.96 * s_, "--", G6), (bi + 1.96 * s_, "--", G6)):
            ax.axhline(yv, color=INK, lw=0.8, ls=ls, zorder=3)
            ax.text(1.02, yv, minus(yv), transform=tr, ha="left", va="center", fontsize=7, color=c, clip_on=False)
        ax.axhline(0, color=G3, lw=0.6, zorder=1)
        ax.set_xlabel(f"Mean of the two ({unit})"); ax.set_ylabel(f"Ours − human mask ({unit})"); ax.set_title(title, loc="left")
        ax.margins(0.04)
    fig.legend(handles=[Line2D([], [], ls="", marker=mk, color=c, ms=4.6, label=f"{lab} ({(pp.src == s).sum()} kidneys)") for s, (lab, c, mk) in dsc.items()],
               loc="upper left", bbox_to_anchor=(0.085, 0.995), ncol=2, frameon=False, handletextpad=0.2, columnspacing=1.4)
    for ax, l in zip(axs, "ab"):
        panel_letter(ax, l)
    save(fig, out, "figS2_size_agreement")


def figS3(out, **_):
    # Kidney-level sensitivity by the stone size given in the report (frozen rule 9c.1, 400 HU), as printed by
    # notebook 09c (cell 18, Merlin test contrast kidneys).
    bins = ["≤3 mm", "3–5 mm", "5–10 mm", ">10 mm", "no size"]
    sz = {"Merlin test": ([37, 39, 46, 6, 105], [59, 40, 48, 6, 136], NAVY)}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.9, 2.6), gridspec_kw=dict(wspace=0.3, width_ratios=[1.25, 1]))
    fig.subplots_adjust(left=0.085, right=0.985, top=0.74, bottom=0.18)
    x = np.arange(len(bins))
    for j, (lab, (k, n, c)) in enumerate(sz.items()):
        dx = 0.0
        for i in range(len(bins)):
            lo, hi = wilson(k[i], n[i])
            a1.plot([x[i] + dx] * 2, [lo, hi], color=c, lw=1.0); a1.plot(x[i] + dx, k[i] / n[i], "o", ms=4.4, color=c, zorder=3)
        a2.bar(x + dx, n, width=0.5, color=c)
    a1.set_xticks(x); a1.set_xticklabels(bins); a1.set_ylim(-0.03, 1.05); a1.set_ylabel("Sensitivity (95% CI)")
    a1.set_xlim(-0.5, len(bins) - 0.5); a1.set_xlabel("Stone size given in the report")
    a1.set_title("Sensitivity is lowest for stones of 3 mm or less", loc="left")
    a2.set_xticks(x); a2.set_xticklabels(bins); a2.set_ylabel("Stone-positive kidneys"); a2.set_xlabel("Stone size given in the report")
    a2.set_title("Many reports give no stone size", loc="left")
    fig.legend(handles=[Line2D([], [], ls="", marker="s", color=c, ms=5, label=f"{lab} ({sum(n)} stone-positive kidneys)") for lab, (k, n, c) in sz.items()],
               loc="upper left", bbox_to_anchor=(0.085, 0.995), ncol=2, frameon=False, handletextpad=0.2, columnspacing=1.4)
    for ax, l in zip((a1, a2), "ab"):
        panel_letter(ax, l)
    save(fig, out, "figS3_stones_by_size")


FIGURES = {"fig2": fig2, "fig3": fig3, "fig4": fig4, "fig5": fig5, "fig6": fig6, "fig7": fig7, "fig9": fig9,
           "figS1": figS1, "figS2": figS2, "figS3": figS3}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", type=pathlib.Path, default=HERE.parent / "paper/manuscript/sources")
    ap.add_argument("--fonts", type=pathlib.Path, default=None)
    ap.add_argument("--out", type=pathlib.Path, default=HERE)
    ap.add_argument("--only", nargs="*", choices=sorted(FIGURES), default=None)
    a = ap.parse_args()
    print("font:", set_style(a.fonts))
    res, priv = a.sources / "results", a.sources / "private"
    kw = dict(res=res, priv=priv)
    a.out.mkdir(parents=True, exist_ok=True)
    for name in a.only or FIGURES:
        FIGURES[name](a.out, **kw)


if __name__ == "__main__":
    main()
