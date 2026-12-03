# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Owner's grading proposal for the civil engineer's review (one sheet, GP-1).

Compares the civil set's grading (yards raised to the pad, property-line retaining walls) with the owner's
proposal: fill under the house only, the courtyard as an upper terrace held by a low wall on the house's east
wall line, the rear and west yards left at natural grade. Plan plus two sections; existing grades from the
topographic survey; quantities are approximate.

Writes renders/civil/grading-proposal.png and .pdf.

    uv run scripts/grading_proposal.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402
import zoning_set as Z  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
from matplotlib.patches import Polygon as MPoly, Rectangle  # noqa: E402

OUT = S.RENDERS / "civil"
W_IN, H_IN, INK, RED = P.W_IN, P.H_IN, P.INK, P.RED
DATE = "November 30, 2026"
FFE = P.CIVIL_FFE                               # per the civil set (C-3)
TERRACE = 1435.0                                # courtyard terrace, about 6" under the floor
EWALL, BENCH = 8.0, (8.0, 28.0)                 # the civil set's east-line retaining wall (8" thick, inside the line)
                                                # and a built-in 18" bench against it (x offsets from the line)


CUT_C = (S.CARPORT[0] + S.CARPORT[2]) / 2       # GP-2 sections: C north-south through the driveway, carport and
CUT_D = 200.0                                    # courtyard; D east-west across the front yard and entry court;
CUT_E = (S.CARPORT[1] + S.CARPORT[3]) / 2        # E east-west through the carport and the house


def east_tw(y):
    """Top of the east-line wall (C-3): about 1438.5 beside the courtyard, 1437.5 at the rear corner."""
    return 1438.5 if y <= S.S else 1438.5 - (y - S.S) / (LD - S.S)
FRONT = 1435.0                                  # front yard at the house wall, as the civil set (C-3): 6-9% to the street
EARTH, FILL, PROP = "#9a7b4f", "#ecdfbd", "#1f6f43"
HALO = [pe.withStroke(linewidth=3.5, foreground="white")]
L0, L1, LD = S.LOT_X0, S.LOT_X0 + S.LOT_W, S.LOT_D
CY0 = S.CARPORT[3] + 3                          # the courtyard: behind the carport and its fence,
COURT = (L0, CY0, S.E, LD)                      # east of the house, to the rear line
WALL_X = S.E                                    # the low wall, on the house's east wall line
STEP_Y = (S.S, S.S + 36)                        # three steps down beside it, against the house at its corner (3' wide):
                                                # clear of the corner downspout and the gravel strip
BASE = 1433.1                                   # rear yard at the wall's base: raised, evened out to natural
RAMP = 360.0                                    # over 30' west of the wall


def sheet():
    fig = plt.figure(figsize=(W_IN, H_IN))
    fig.add_artist(Rectangle((0.5 / W_IN, 0.5 / H_IN), (W_IN - 1) / W_IN, (H_IN - 1) / H_IN,
                             transform=fig.transFigure, fill=False, lw=2, ec=INK))
    tb = 32.8 / W_IN
    fig.add_artist(plt.Line2D([tb, tb], [0.5 / H_IN, 23.5 / H_IN], transform=fig.transFigure, lw=1.5, color=INK))
    t = lambda y, s, **k: fig.text(tb + 0.12 / W_IN, y / H_IN, s, va="top", **k)   # noqa: E731
    t(23.3, "ACOSTA RESIDENCE", fontsize=16, weight="bold")
    t(22.85, "220 Laurel Dr\nAltadena, CA 91001\nAPN 5832-003-027", fontsize=10)
    t(21.6, "OWNER'S PROPOSAL\nfor the civil engineer's\nreview. Not a grading\nplan; grades, walls,\nfill and drainage per\ncivil.", fontsize=10,
      color=RED, weight="bold")
    t(19.2, f"Date: {DATE}", fontsize=9)
    t(6.2, "© 2026 Richard Acosta.\nAll rights reserved.", fontsize=8.5)
    t(3.4, "GRADING\nPROPOSAL", fontsize=13, weight="bold")
    t(1.9, "GP-1", fontsize=40, weight="bold")
    return fig


def label(ax, x, y, s, size=9, color=INK, **k):
    """Plan or section text with a white halo, so it reads over lines and hatching."""
    k.setdefault("ha", "center"); k.setdefault("va", "center")
    return ax.text(x, y, s, fontsize=size, color=color, path_effects=HALO, zorder=8, **k)


def spot(ax, x, y, z, dx=10, dy=10, **k):
    if z != z:                                  # outside the survey's shots
        return
    ax.plot([x], [y], marker="+", color=EARTH, ms=8, mew=1.5, zorder=7)
    label(ax, x + dx, y + dy, f"EG {z:.1f}", size=8, color="#6b5230", weight="bold", **{"ha": "left", **k})


def contours(ax, x0, y0, x1, y1):
    """Existing 1' contours, light and thin, labelled every 2'."""
    import numpy as np
    P.survey()
    xs, ys, zs, interp = P._SURF["grid"]
    gx, gy = np.meshgrid(np.arange(max(x0, xs.min()), min(x1, xs.max()), 12.0),
                         np.arange(max(y0, ys.min()), min(y1, ys.max()), 12.0))
    gz = interp(gx, gy)
    lv = list(range(int(np.floor(zs.min())), int(np.ceil(zs.max())) + 1))
    cs = ax.contour(gx, gy, gz, levels=lv, colors="#c8b089", linewidths=0.6, linestyles="--", zorder=1)
    for txt in ax.clabel(cs, levels=[v for v in lv if v % 2 == 0], fmt=lambda v: f"{v:.0f}", fontsize=6.5,
                         inline=True, colors="#a08458"):
        txt.set_path_effects(HALO)


def plan(fig):
    _, z, _ = P.survey()
    x0, y0, x1, y1 = L0 - 60, -50, L1 + 110, LD + 70
    ax = P.scaled_axes(fig, 0.9, 9.0, x0, y0, x1, y1, scale=3 / 16)
    contours(ax, x0, y0, x1, y1)
    ax.add_patch(Rectangle((L0, 0), S.LOT_W, LD, fill=False, ec=INK, lw=1.6, ls="-.", zorder=2))
    label(ax, (L0 + L1) / 2, -30, "FRONT LOT LINE  (LAUREL DRIVE BEYOND; THE PARKWAY GRADED SMOOTH TO THE STREET EDGE, "
          "PER PUBLIC WORKS' PARKWAY SHEET)", size=8)
    # courtyard terrace, house pad, carport
    ax.add_patch(Rectangle((COURT[0], COURT[1]), COURT[2] - COURT[0], COURT[3] - COURT[1],
                           fc=PROP, ec="none", alpha=0.13, zorder=2))
    label(ax, (COURT[0] + COURT[2]) / 2 + 20, (COURT[1] + S.S) / 2 + 8, f"COURTYARD\nTERRACE\nlevel ≈ {TERRACE:.1f}",
          size=10, color=PROP, weight="bold")
    label(ax, (COURT[0] + COURT[2]) / 2 + 20, (COURT[1] + S.S) / 2 - 34, "cut = fill (≈ 7 CY)", size=8, color=PROP)
    ax.add_patch(Rectangle((L0, COURT[1]), EWALL, LD - COURT[1], fc="#666", ec=INK, lw=0.8, zorder=5))
    ax.add_patch(Rectangle((L0 + BENCH[0], COURT[1] + 12), BENCH[1] - BENCH[0], LD - COURT[1] - 18, fc=PROP, ec=PROP,
                           lw=0.8, alpha=0.75, zorder=5))
    label(ax, L0 + BENCH[1] + 12, (COURT[1] + LD) / 2 - 40, "EAST-LINE WALL AS C-3 (≈ 3.5' TO 2.5'),\nA BUILT-IN 18\" BENCH AGAINST IT",
          size=7.5, color=PROP, weight="bold", rotation=90)
    label(ax, (S.E + S.W) / 2, S.N - 70, "FRONT YARD AS C-3: ≈ 1435.0 AT THE HOUSE (AND AT THE ENTRY COURT'S SEAT WALL),\n"
          "FALLING UP TO 7.5% TO THE STREET, NEVER MORE THAN ≈ 6\" BELOW THE EXISTING GROUND  ·  ≈ 40-60 CY\n"
          "EASING DOWN TO THE WEST FENCE LINE (≈ 1432.1) OVER THE LAST 40' OF THE FACADE", size=8, color=PROP,
          weight="bold")
    label(ax, (S.CARPORT[0] + L0) / 2, 150, "BIN STRIP: GRADED WITH\nTHE DRIVEWAY AND CARPORT", size=6.5, color=PROP,
          rotation=90)
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc=FILL, ec=INK, lw=1.8, zorder=3))
    label(ax, (S.E + S.W) / 2, (S.N + S.S) / 2 + 22, "HOUSE PAD", size=14, weight="bold")
    label(ax, (S.E + S.W) / 2, (S.N + S.S) / 2 - 18, f"engineered fill  ·  FFE {FFE:.2f}  ·  ≈ 215 CY",
          size=10)
    cx0, cy0, cx1, cy1 = S.CARPORT
    ax.add_patch(Rectangle((cx0, cy0), cx1 - cx0, cy1 - cy0, fill=False, ec="#777", lw=1.0, ls="--", zorder=3))
    label(ax, (cx0 + cx1) / 2, (cy0 + cy1) / 2, "CARPORT AND\nDRIVEWAY\n≈ 25-30 CY FILL\n(needed in\neither plan)", size=8,
          color="#555", weight="bold")
    # the low wall and its steps
    ax.plot([WALL_X, WALL_X], [S.S, LD], color=PROP, lw=5, solid_capstyle="butt", zorder=6)
    for k in range(4):
        ax.plot([WALL_X + k * 11, WALL_X + k * 11], [STEP_Y[0], STEP_Y[1]], color=PROP, lw=1.0, zorder=6)
    ax.plot([WALL_X, WALL_X + 33], [STEP_Y[0]] * 2, color=PROP, lw=1.0, zorder=6)
    ax.plot([WALL_X, WALL_X + 33], [STEP_Y[1]] * 2, color=PROP, lw=1.0, zorder=6)
    label(ax, WALL_X + 38, (STEP_Y[0] + STEP_Y[1]) / 2, "3 STEPS DOWN (no handrail)", size=7.5, color=PROP, ha="left")
    ax.add_patch(Rectangle((WALL_X, S.S), RAMP, LD - S.S, fc=FILL, ec="none", alpha=0.8, zorder=2))
    label(ax, WALL_X + RAMP / 2, (STEP_Y[1] + LD) / 2 - 6, f"rear yard raised to ≈ {BASE:.1f} at the wall,\n"
          "a steady ≈ 7% for 30', then ≈ 4% to the west line", size=7, color=PROP)
    label(ax, WALL_X + 10, LD - 16, "LOW WALL ≈ 2' (≤ 30\": no guard)", size=8.5, color=PROP, weight="bold", ha="left")
    # yards at natural grade, drainage as C-3
    label(ax, (S.E + S.W) / 2 + 60, (S.S + LD) / 2 + 6, "REAR YARD  ·  FINE-GRADED SMOOTH (≈ 7 CY FILL, 3 CY CUT)", size=10,
          color=PROP, weight="bold")
    wx = (S.W + L1) / 2
    label(ax, wx, (S.N + S.S) / 2 + 30, "WEST\nYARD", size=9.5, color=PROP, weight="bold")
    label(ax, wx, (S.N + S.S) / 2 - 40, "fine-graded\nsmooth, ≈ 10%\nto the rear;\n5% away from\nthe house to\na center swale", size=7,
          color=PROP)
    ax.plot([wx + 8, wx + 8], [S.N + 20, S.S - 6], color=PROP, lw=1.0, ls=(0, (6, 3)), zorder=6)   # the swale
    ax.annotate("", (wx + 8, S.S + 30), (wx + 8, S.S - 10), arrowprops=dict(arrowstyle="-|>", color=PROP, lw=1.2), zorder=6)
    ax.plot([S.W, S.W + 20], [S.N, S.N], color=INK, lw=1.4, zorder=6)                                # fence and gate
    ax.plot([S.W + 68, L1], [S.N, S.N], color=INK, lw=1.4, zorder=6)
    ax.add_patch(Rectangle((S.W + 20, S.N - 10), 48, 20, fc=PROP, ec="none", alpha=0.35, zorder=5))
    label(ax, S.W + 44, S.N - 22, "FENCE AND 4' GATE ON A LEVEL LINE ≈ 1432.1;\nfront yard rising 2.5% from it to the street", size=6.5, color=PROP, ha="left")
    for (xa, ya), (xb, yb) in ((((S.E + S.W) / 2 - 160, S.S + 12), ((S.E + S.W) / 2 - 160, S.S + 70)),):
        ax.annotate("", (xb, yb), (xa, ya), arrowprops=dict(arrowstyle="-|>", color=PROP, lw=1.4), zorder=6)
    label(ax, (S.E + S.W) / 2 - 150, S.S + 40, "drains to the rear\ndrain line (C-3)", size=7, color=PROP, ha="left")
    # what goes away
    for (xa, ya), (xb, yb) in (((L1, S.N - 30), (L1, LD)), ((S.E, LD), (L1, LD))):
        ax.plot([xa, xb], [ya, yb], color=RED, lw=3.5, ls=(0, (5, 3)), zorder=6)
    label(ax, L1 + 16, (S.N + S.S) / 2, "C-4 PROPERTY-LINE WALL (UP TO ≈ 6')\nNOT NEEDED", size=8.5, color=RED,
          weight="bold", rotation=90, ha="left")
    label(ax, (S.E + L1) / 2, LD + 22, "C-4 PROPERTY-LINE WALL  ·  NOT NEEDED", size=8.5, color=RED, weight="bold")
    # existing grades
    for x, y, d in ((S.E, S.N, (-12, -16, "right")), (S.W, S.N, (-12, -16, "right")), (S.W, S.S, (10, 12, "left")),
                    (S.E, S.S, (-12, 12, "right")), (L1, 0, (-12, 12, "right")), (WALL_X, LD, (10, -14, "left"))):
        spot(ax, x, y, z(x, y), dx=d[0], dy=d[1], ha=d[2])
    # section cuts
    sa = S.W - 48
    ax.plot([sa, sa], [-20, LD + 40], color=INK, lw=1.2, ls=(0, (14, 4, 2, 4)), zorder=7)
    label(ax, sa, LD + 50, "A", size=14, weight="bold")
    sb = S.S + 60
    ax.plot([L0 - 40, L1 + 40], [sb, sb], color=INK, lw=1.2, ls=(0, (14, 4, 2, 4)), zorder=7)
    label(ax, L0 - 48, sb, "B", size=14, weight="bold")
    for name, (xa, ya, xb, yb), (lx, ly) in (("C", (CUT_C, -40, CUT_C, LD + 30), (CUT_C, LD + 50)),
                                             ("D", (L0 - 40, CUT_D, L1 + 40, CUT_D), (L0 - 48, CUT_D)),
                                             ("E", (L0 - 40, CUT_E, L1 + 40, CUT_E), (L0 - 48, CUT_E))):
        ax.plot([xa, xb], [ya, yb], color="#555", lw=1.0, ls=(0, (10, 4, 2, 4)), zorder=7)
        label(ax, lx, ly, name, size=12, weight="bold", color="#555")
    label(ax, L1 + 60, CUT_D, "C, D, E:\nsee GP-2", size=7, color="#555")
    ax.text(x0, y1, "PLAN   3/16\" = 1'-0\"   (street at the bottom; light dashed lines are the existing 1' contours "
            "from the survey; EG = existing grade)", fontsize=9, weight="bold", va="top")
    return z


def rear_fit(z):
    """Straight-line trend (z = m x + b) of the natural rear yard west of the 30' ramp, from the survey."""
    import numpy as np
    xs, ys = np.arange(WALL_X + RAMP, L1 - 6, 12.0), np.arange(S.S + 6, LD - 6, 12.0)
    pts = [(x, z(x, y)) for x in xs for y in ys]
    pts = [(x, v) for x, v in pts if v == v]
    return tuple(np.polyfit([p[0] for p in pts], [p[1] for p in pts], 1))


def section(fig, z, left, bottom, a0, a1, at, axis, title, house=None, terrace=None, scale=1 / 8, vex=2.0):
    """A section along y (axis 'y', at x=at) or along x (axis 'x', at y=at): existing grade, the proposal and
    the civil set's raised yards. Vertical exaggeration vex."""
    import numpy as np
    lo, hi = 1426.0, 1439.0
    w, h = (a1 - a0) / 12 * scale, (hi - lo) * scale * vex
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(a0, a1); ax.set_ylim(lo, hi); ax.axis("off")
    zz = (lambda v: z(at, v)) if axis == "y" else (lambda v: z(v, at))
    s = np.arange(a0, a1 + 1, 6.0)
    eg = np.array([zz(v) for v in s])
    lot0, lot1 = (0.0, LD) if axis == "y" else (L0, L1)
    ax.plot(s, eg, color=EARTH, lw=1.2, ls="--")
    # the civil set: side and rear yards raised to about 1435.0, a wall at the lot line
    r0 = S.S if axis == "y" else lot0
    raised = np.where((s >= r0) & (s <= lot1), np.maximum(eg, 1435.0), eg)
    ax.plot(s, raised, color=RED, lw=1.8, ls=(0, (5, 3)))
    ze = zz(lot1)
    ax.plot([lot1, lot1], [ze - 1.0, 1435.0], color=RED, lw=3.5)
    label(ax, lot1 - 4, 1435.9, f"C-4 WALL ≈ {1435.0 - ze:.1f}'", size=8, color=RED, weight="bold", ha="right")
    prop = eg.copy()
    if terrace:
        t0, t1 = terrace
        m = (s >= t0) & (s <= t1)
        prop[m] = TERRACE                                               # level (cut and fill balance),
        tw = east_tw(at)                                                  # the east-line wall (as C-3), holding
        prop[(s >= t0) & (s < t0 + BENCH[1])] = np.nan                    # the neighbour's higher yard, with a
        ax.add_patch(Rectangle((t0, TERRACE - 1.0), EWALL, tw - TERRACE + 1.0, fc="#666", ec=INK, lw=0.8))   # bench
        ax.add_patch(Rectangle((t0 + BENCH[0], TERRACE), BENCH[1] - BENCH[0], 1.5, fc="#999", ec=INK, lw=0.8))
        ax.plot([t0 - 30, t0], [tw, tw], color=EARTH, lw=1.2, ls="--")
        label(ax, t0 + BENCH[1] + 6, TERRACE + 3.0, f"EAST-LINE WALL ≈ {tw - TERRACE:.1f}' (AS C-3)\n+ 18\" BENCH",
              size=7.5, color=PROP, weight="bold", ha="left")
        m_, b_ = rear_fit(z)                                              # the rear yard, fine-graded smooth:
        z30 = m_ * (t1 + RAMP) + b_                                       # from the wall's base down to the
        ry = (s > t1) & (s <= lot1)                                       # trend of the natural grade over 30',
        prop[ry] = np.where(s[ry] < t1 + RAMP,                           # then straight along that trend
                            BASE + (z30 - BASE) * (s[ry] - t1) / RAMP, m_ * s[ry] + b_)
        zw = BASE
        ax.plot([t1, t1], [zw - 0.8, TERRACE], color=PROP, lw=3.5)
        label(ax, t1 + 6, TERRACE + 0.9, f"LOW WALL ≈ {TERRACE - zw:.1f}'", size=8, color=PROP, weight="bold",
              ha="left")
        label(ax, (t0 + t1) / 2, TERRACE + 0.9, "COURTYARD TERRACE", size=8, color=PROP)
        label(ax, (t1 + lot1) / 2 + 60, 1432.6, "REAR YARD: FINE-GRADED SMOOTH", size=8, color=PROP)
    if house:
        h0, h1 = house
        m = (s >= h0) & (s <= h1)
        ax.fill_between(s[m], eg[m], FFE - 0.67, color=FILL, ec="none")
        ax.add_patch(Rectangle((h0, FFE - 0.67), h1 - h0, 0.67, fc="#bbb", ec=INK, lw=0.8))      # slab and base
        for e in (h0, h1):                                                # perimeter footing / stem wall
            ze_ = zz(e)
            ax.add_patch(Rectangle((e - (8 if e == h0 else 0), ze_ - 1.2), 8, FFE - ze_ + 1.2, fc="#999", ec=INK, lw=0.8))
        label(ax, (h0 + h1) / 2, FFE + 1.0, f"HOUSE   FFE {FFE:.2f}", size=9, weight="bold")
        label(ax, (h0 + h1) / 2, (FFE + min(eg[m])) / 2 - 0.3, "ENGINEERED FILL", size=8)
        label(ax, h1 + 14, zz(h1) + 2.6, "stem wall holds\nthe pad", size=7, ha="left")
        prop[m] = np.nan
        fm = s < h0                                                      # front: as the civil set, about 1435.0
        civ_front = np.maximum(eg[fm], FRONT - 0.075 * (h0 - s[fm]) / 12)  # the civil set's front yard
        import site_grade as G                                             # the proposal's, as the 3D model: eased
        prop[fm] = [G.fg(at, v) for v in s[fm]]                            # down toward the west fence line here
        label(ax, h0 - 70, FFE + 1.5, "FRONT YARD EASED DOWN\nTOWARD THE WEST FENCE\nLINE AT THIS END", size=7,
              color=PROP)
        label(ax, (h1 + lot1) / 2 + 20, zz((h1 + lot1) / 2) - 1.1, "REAR YARD AT\nNATURAL GRADE", size=7, color=PROP)
    ax.plot(s, prop, color=PROP, lw=2.2)
    if house:                                                             # the civil set's front yard
        ax.plot(s[fm], civ_front, color=RED, lw=1.8, ls=(0, (5, 3)))
    for lv in range(int(lo) + 1, int(hi) + 1, 2):
        ax.plot([a0, a0 + 8], [lv, lv], color=INK, lw=0.6)
        ax.text(a0 - 4, lv, f"{lv}", fontsize=7, ha="right", va="center")
    for v in (lot0, lot1):
        ax.plot([v, v], [lo + 0.3, lo + 1.6], color=INK, lw=0.9)
        ax.text(v, lo + 0.1, "LOT LINE", fontsize=7, ha="center", va="top")
    ax.text(a0, hi + 0.2, title, fontsize=9.5, weight="bold", va="bottom")
    return ax


def table(fig):
    X0, XB, XC = 25.0, 27.6, 29.9
    rows = [("", "Civil set (C-3/C-4)", "Proposal"),
            ("Under the house", "≈ 215 CY", "≈ 215 CY (same pad)"),
            ("Carport, driveway", "(in the 306 below)", "≈ 25-30 CY"),
            ("Front yard", "≈ 2' up at the house", "as C-3, eased at west end"),
            ("Side and rear yards", "raised to ≈ 1435", "none (natural grade)"),
            ("Courtyard", "raised to ≈ 1435", "level; cut = fill"),
            ("Fill outside the house", "≈ 306 CY", "≈ 75-100 CY"),
            ("Total fill", "≈ 521 CY", "≈ 290-315 CY"),
            ("Imported", "≈ 500 CY", "≈ 275-300 CY"),
            ("Property-line walls", "≈ 180 LF, to ≈ 6'", "none"),
            ("Other walls", "east-line wall ≈ 3.5'", "same + bench; ≈ 2' wall"),
            ("Floor level", "1435.50", "1435.50 (same)"),
            ("Drainage", "drain line, sump", "same")]
    y = 23.1
    fig.text(X0 / W_IN, y / H_IN, "COMPARISON (approximate)", fontsize=11, weight="bold", va="top")
    y -= 0.5
    for i, (a, b, c) in enumerate(rows):
        kw = dict(fontsize=8.5, va="top", weight="bold" if i == 0 else "normal")
        fig.text(X0 / W_IN, y / H_IN, a, **kw)
        fig.text(XB / W_IN, y / H_IN, b, color=RED if i else INK, **kw)
        fig.text(XC / W_IN, y / H_IN, c, color=PROP if i else INK, **kw)
        y -= 0.3
    notes = ("NOTES\n\n"
             "1. Keeps the civil set's floor level, front yard\n"
             "   (see note 2), driveway and drainage; changes only\n"
             "   the side and rear yards and the courtyard.\n\n"
             "2. Fill under the house, the carport and driveway\n"
             "   (for a step-free entry; the bin strip graded with\n"
             "   them) and the front yard as the civil set, except:\n"
             "   it starts at the entry court's seat wall in front of\n"
             "   the court, cuts no deeper than about 6\" below the\n"
             "   existing ground near the street, and eases down\n"
             "   to the west fence line over the last 40' of the\n"
             "   facade (≈ 2.5-3' of foundation at that corner).\n"
             "   The rear and west yards stay near natural grade:\n"
             "   no retaining walls along the west or rear lines.\n\n"
             "3. The courtyard (the lot's high corner) becomes a\n"
             "   level terrace at about 1435.0, falling 1-2% to a\n"
             "   drain away from the house. Its high strip along the\n"
             "   east line fills its low spot by the house, so it\n"
             "   balances. Along the east line, the civil set's\n"
             "   retaining wall (≈ 3.5', 2.5' at the rear corner; it\n"
             "   holds the neighbour's higher yard) gets a built-in\n"
             "   18\" bench against it. A low wall on the house's\n"
             "   east wall line, house corner to rear fence, holds\n"
             "   the terrace, about\n"
             "   2' exposed: the rear yard at its base is raised\n"
             "   about 1', so the drop stays under 30\" (no guard).\n"
             "   3 steps down (no handrail), about 3'-6\" off the\n"
             "   house wall, clear of the corner downspout.\n"
             "   The rear yard is fine-graded to a smooth slope\n"
             "   west (about 7% for 30', then about 4%). The west\n"
             "   side yard's fence and gate sit on a level line\n"
             "   (about 1432.1) that the front yard rises from at\n"
             "   2.5%; behind it, a steady 10% to the rear, 5%\n"
             "   away from the house to a center swale.\n\n"
             "4. The house's perimeter footings deepen into stem\n"
             "   walls that hold the pad, deepest at the rear west\n"
             "   corner (≈ 5-6' exposed; finish it, e.g. stucco).\n"
             "   Foundation design per the structural engineer.\n\n"
             "5. Finished grade falls away from the house: 5% for\n"
             "   10', or 2% swales where the lot line is close\n"
             "   (CRC R401.3); 6\" min. clearance to the stucco.\n\n"
             "6. Expect a grading permit in either plan: the fill\n"
             "   outside the house (front yard, carport and\n"
             "   driveway) is over 50 CY. Fill under the house\n"
             "   needs compaction testing and a report.\n\n"
             "7. Existing grades from the topographic survey,\n"
             "   approximate. Exact grades, wall heights and\n"
             "   quantities per civil.")
    fig.text(X0 / W_IN, (y - 0.4) / H_IN, notes, fontsize=8.5, va="top", linespacing=1.25)
    ly = 4.6
    fig.text(X0 / W_IN, (ly + 0.4) / H_IN, "SECTION LINES", fontsize=9, weight="bold")
    for c, ls, lab in ((EARTH, "--", "existing grade"), (RED, (0, (5, 3)), "civil set: raised yards, lot-line walls"),
                       (PROP, "-", "proposal: natural grade, terrace, low wall")):
        fig.add_artist(plt.Line2D([X0 / W_IN, (X0 + 0.9) / W_IN], [ly / H_IN] * 2, color=c, ls=ls, lw=2.2,
                                  transform=fig.transFigure))
        fig.text((X0 + 1.1) / W_IN, ly / H_IN, lab, fontsize=8.5, va="center")
        ly -= 0.35


def civ(x, y, z):
    """The civil set's finished grade, approximately (C-3/C-4), for comparison: the same as the proposal at
    the front, driveway, carport and courtyard; the side and rear yards raised to about 1435.0."""
    import site_grade as G
    if S.E < x < S.W and S.N < y < S.S:
        return FFE
    if 0 <= y < S.N and x >= S.W - G.EASE:                            # his front yard at the west end: 1435.0 at
        e = z(x, y)                                                   # the house all the way to the corner
        return max(e if e == e else 1433.0, FRONT - 0.075 * (S.N - y) / 12)
    if (x >= S.W and S.N <= y <= LD) or (x >= S.E and S.S <= y <= LD):  # raised side and rear yards
        e = z(x, y)
        return max(e if e == e else 1430.0, 1435.0)
    return G.fg(x, y)


def section2(fig, z, left, bottom, axis, at, a0, a1, title, notes=(), scale=1 / 8, vex=2.0, lo=1426.0, hi=1440.0):
    """A GP-2 section along y (axis 'y', at x) or along x (axis 'x', at y): existing grade, the civil set (where it
    differs) and the proposal, with the house pad, carport slab and walls it crosses."""
    import numpy as np
    import site_grade as G
    w, h = (a1 - a0) / 12 * scale, (hi - lo) * scale * vex
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(a0, a1); ax.set_ylim(lo, hi); ax.axis("off")
    pt = (lambda v: (at, v)) if axis == "y" else (lambda v: (v, at))
    s = np.arange(a0, a1 + 1, 4.0)
    eg = np.array([z(*pt(v)) for v in s])
    pr = np.array([G.fg(*pt(v)) for v in s])
    cv = np.array([civ(*pt(v), z) for v in s])
    inh = np.array([S.E < pt(v)[0] < S.W and S.N < pt(v)[1] < S.S for v in s])
    ax.plot(s, eg, color=EARTH, lw=1.2, ls="--")
    if inh.any():                                                     # the house: slab on its pad, stem walls
        h0, h1 = s[inh].min(), s[inh].max()
        ax.fill_between(s[inh], eg[inh], FFE - 0.67, color=FILL, ec="none")
        ax.add_patch(Rectangle((h0, FFE - 0.67), h1 - h0, 0.67, fc="#bbb", ec=INK, lw=0.8))
        for e_ in (h0, h1):
            ze = G.fg(*pt(e_ - 6 if e_ == h0 else e_ + 6))
            ax.add_patch(Rectangle((e_ - (8 if e_ == h0 else 0), ze - 1.2), 8, FFE - ze + 1.2, fc="#999", ec=INK, lw=0.8))
        label(ax, (h0 + h1) / 2, FFE + 1.0, f"HOUSE  FFE {FFE:.2f}", size=8.5, weight="bold")
    pr[inh] = np.nan; cv[inh] = np.nan
    lo_, hi_ = (S.EDGE_OF_PAVEMENT, LD) if axis == "y" else (L0, L1)   # only within the lot (and the parkway)
    out = (s < lo_) | (s > hi_)
    pr[out] = np.nan; cv[out] = np.nan
    if axis == "x" and 0 <= at <= 516:                                # the existing east-line wall (to remain):
        near = eg[(s >= L0 - 12) & (s <= L0 + 60)]                    # it holds the neighbour's higher yard
        top = np.nanmax(near) if np.isfinite(near).any() else G.fg(L0 + 12, at) + 2.0
        base = G.fg(L0 + 12, at)
        ax.add_patch(Rectangle((L0 - 8, base - 1.0), 8, top - base + 1.0, fc="#777", ec=INK, lw=0.8))
        label(ax, L0 + 6, top + 0.9, f"EXISTING EAST-LINE WALL\n(to remain, ≈ {top - base:.1f}')", size=7, ha="left")
    diff = np.abs(cv - pr) > 0.05
    cvd = np.where(diff, cv, np.nan)
    ax.plot(s, cvd, color=RED, lw=1.8, ls=(0, (5, 3)))
    ax.plot(s, pr, color=PROP, lw=2.2)
    for v, txt, dz, kw in notes:                                      # labels: at a station, dz above the grade
        zz_ = G.fg(*pt(v))
        label(ax, v, zz_ + dz, txt, size=7.5, **kw)
    for lv in range(int(lo) + 1, int(hi) + 1, 2):
        ax.plot([a0, a0 + 8], [lv, lv], color=INK, lw=0.6)
        ax.text(a0 - 4, lv, f"{lv}", fontsize=7, ha="right", va="center")
    lots = (0.0, LD) if axis == "y" else (L0, L1)
    for v in lots:
        ax.plot([v, v], [lo + 0.3, lo + 1.6], color=INK, lw=0.9)
        ax.text(v, lo + 0.1, "LOT LINE", fontsize=7, ha="center", va="top")
    ax.text(a0, hi + 0.2, title, fontsize=9.5, weight="bold", va="bottom")
    return ax


def key_plan(fig, left, bottom, scale=1 / 16):
    x0, y0, x1, y1 = L0 - 40, S.EDGE_OF_PAVEMENT - 20, L1 + 40, LD + 40
    ax = P.scaled_axes(fig, left, bottom, x0, y0, x1, y1, scale=scale)
    ax.add_patch(Rectangle((L0, 0), S.LOT_W, LD, fill=False, ec=INK, lw=1.2, ls="-."))
    ax.plot([x0, x1], [S.EDGE_OF_PAVEMENT] * 2, color=INK, lw=0.8)
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc=FILL, ec=INK, lw=1.2))
    cx0, cy0, cx1, cy1 = S.CARPORT
    ax.add_patch(Rectangle((cx0, cy0), cx1 - cx0, cy1 - cy0, fill=False, ec="#777", lw=0.8, ls="--"))
    ax.add_patch(Rectangle((COURT[0], COURT[1]), COURT[2] - COURT[0], COURT[3] - COURT[1], fc=PROP, ec="none", alpha=0.15))
    for name, (xa, ya, xb, yb) in (("A", (S.W - 48, -20, S.W - 48, LD + 20)), ("B", (L0 - 20, S.S + 60, L1 + 20, S.S + 60)),
                                   ("C", (CUT_C, S.EDGE_OF_PAVEMENT, CUT_C, LD + 20)), ("D", (L0 - 20, CUT_D, L1 + 20, CUT_D)),
                                   ("E", (L0 - 20, CUT_E, L1 + 20, CUT_E))):
        ax.plot([xa, xb], [ya, yb], color=INK, lw=0.9, ls=(0, (8, 3, 2, 3)))
        label(ax, xa - (14 if ya == yb else 0), ya - (0 if ya == yb else 18), name, size=9, weight="bold")
    label(ax, (x0 + x1) / 2, S.EDGE_OF_PAVEMENT - 12, "LAUREL DRIVE", size=7)
    ax.text(x0, y1, "KEY PLAN  1/16\" = 1'-0\"  (A and B on GP-1)", fontsize=8.5, weight="bold", va="top")


def sheet2(z):
    fig = sheet()
    fig.texts[[k for k, tx in enumerate(fig.texts) if tx.get_text() == "GP-1"][0]].set_text("GP-2")
    fig.texts[[k for k, tx in enumerate(fig.texts) if tx.get_text() == "GRADING\nPROPOSAL"][0]].set_text(
        "GRADING\nPROPOSAL:\nSECTIONS")
    key_plan(fig, 0.9, 16.0)
    cx0, cy0, cx1, cy1 = S.CARPORT
    ex0, ey0, ex1, ey1 = S.ENTRY_COURT
    section2(fig, z, 10.4, 17.0, "y", CUT_C, S.EDGE_OF_PAVEMENT - 20, LD + 30,
             "SECTION C   north-south through the driveway, carport and courtyard, street on the left   "
             "(3/16\" = 1'-0\", vertical x2)", scale=3 / 16,
             notes=[(S.EDGE_OF_PAVEMENT + 10, "STREET\nEDGE", 0.9, {}),
                    ((S.EDGE_OF_PAVEMENT + cy0) / 2, "DRIVEWAY, DOWN ≈ 3-4%\nTO THE CARPORT (AS C-3)", 1.6, {}),
                    (cy0, "CHANNEL DRAIN\n(AS C-3)", -1.3, {"color": PROP}),
                    ((cy0 + cy1) / 2, "CARPORT SLAB", 0.8, {}),
                    ((cy1 + LD) / 2, "COURTYARD TERRACE ≈ 1435.0\n(cut = fill)", 1.2, {"color": PROP})])
    section2(fig, z, 1.6, 9.2, "x", CUT_D, L0 - 30, L1 + 30,
             "SECTION D   east-west across the front yard, 3'-8\" in front of the house, east on the left   "
             "(3/16\" = 1'-0\", vertical x2)", scale=3 / 16,
             notes=[((L0 + cx0) / 2, "BIN STRIP\n(with the drive)", 1.3, {}),
                    ((cx0 + cx1) / 2, "DRIVEWAY", 0.9, {}),
                    ((ex0 + ex1) / 2, "ENTRY COURT\n(porch level)", 1.2, {}),
                    ((ex1 + S.W - EASE_X()) / 2, "FRONT YARD AS C-3", 1.0, {"color": PROP}),
                    (S.W - 200, "EASED DOWN TOWARD\nTHE WEST FENCE LINE", 1.4, {"color": PROP}),
                    ((S.W + L1) / 2, "IN FRONT OF THE\nWEST FENCE", 1.4, {"color": PROP})])
    section2(fig, z, 1.6, 1.4, "x", CUT_E, L0 - 30, L1 + 30,
             "SECTION E   east-west through the carport and the house, east on the left   (3/16\" = 1'-0\", vertical x2)", scale=3 / 16,
             notes=[((L0 + cx0) / 2, "BIN STRIP", 1.0, {}),
                    ((cx0 + cx1) / 2, "CARPORT SLAB", 0.9, {}),
                    ((S.W + L1) / 2, "WEST SIDE YARD\n(≈ 10% to the rear)", 1.6, {"color": PROP})])
    ly = 6.0
    fig.text(23.4 / W_IN, (ly + 0.4) / H_IN, "SECTION LINES", fontsize=9, weight="bold")
    for c, ls, lab in ((EARTH, "--", "existing grade"), (RED, (0, (5, 3)), "civil set, where it differs from the proposal"),
                       (PROP, "-", "proposal")):
        fig.add_artist(plt.Line2D([23.4 / W_IN, 24.3 / W_IN], [ly / H_IN] * 2, color=c, ls=ls, lw=2.2,
                                  transform=fig.transFigure))
        fig.text(24.5 / W_IN, ly / H_IN, lab, fontsize=8.5, va="center")
        ly -= 0.35
    return fig


def EASE_X():
    import site_grade as G
    return G.EASE


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fig = sheet()
    z = plan(fig)
    section(fig, z, 1.6, 5.0, -20, LD + 30, S.W - 48, "y",
            "SECTION A   through the west end, street on the left   (1/8\" = 1'-0\", vertical x2)", house=(S.N, S.S))
    section(fig, z, 1.6, 0.9, L0 - 30, L1 + 30, S.S + 60, "x",
            "SECTION B   across the rear yard, east on the left   (1/8\" = 1'-0\", vertical x2)", terrace=(L0, WALL_X))
    table(fig)
    Z.save_png(fig, OUT / "grading-proposal.png", dpi=110)
    fig2 = sheet2(z)
    Z.save_png(fig2, OUT / "grading-proposal-sections.png", dpi=110)
    from matplotlib.backends.backend_pdf import PdfPages
    with PdfPages(OUT / "grading-proposal.pdf") as pdf:
        pdf.savefig(fig); pdf.savefig(fig2)
    plt.close(fig); plt.close(fig2)
    print("  ", OUT / "grading-proposal.png")


if __name__ == "__main__":
    main()
