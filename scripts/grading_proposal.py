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
from matplotlib.patches import Polygon as MPoly, Rectangle  # noqa: E402

OUT = S.RENDERS / "civil"
W_IN, H_IN, INK, RED = P.W_IN, P.H_IN, P.INK, P.RED
DATE = "November 30, 2026"
FFE = 1435.50                                   # per the civil set (C-3)
TERRACE = 1435.0                                # courtyard terrace, about 6" under the floor
EARTH, FILL, PROP = "#9a7b4f", "#e8d9b0", "#1f6f43"
L0, L1, LD = S.LOT_X0, S.LOT_X0 + S.LOT_W, S.LOT_D
CY0 = S.CARPORT[3] + 3                          # the courtyard: behind the carport and its fence,
COURT = (L0, CY0, S.E, LD)                      # east of the house, to the rear line
WALL_X = S.E                                    # the low wall, on the house's east wall line
STEP_Y = (S.S + 80, S.S + 116)                  # three steps down beside it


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


def spot(ax, x, y, z, txt="EG", dx=8, dy=8, color=EARTH, **k):
    if z != z:                                  # outside the survey's shots
        return
    ax.plot([x], [y], marker="+", color=color, ms=6, mew=1.2, zorder=6)
    ax.text(x + dx, y + dy, f"{txt} {z:.1f}", fontsize=6, color=color, zorder=6,
            bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.85), **k)


def plan(fig):
    _, z, _ = P.survey()
    x0, y0, x1, y1 = L0 - 70, S.EDGE_OF_PAVEMENT - 40, L1 + 70, LD + 70
    ax = P.scaled_axes(fig, 0.9, 10.4, x0, y0, x1, y1, scale=1 / 8)
    P.contours(ax, x0, y0, x1, y1)
    ax.add_patch(Rectangle((L0, 0), S.LOT_W, LD, fill=False, ec=INK, lw=1.6, ls="-."))
    ax.plot([x0, x1], [S.EDGE_OF_PAVEMENT] * 2, color=INK, lw=0.8)
    ax.text((x0 + x1) / 2, S.EDGE_OF_PAVEMENT - 18, "LAUREL DRIVE (edge of pavement)", ha="center", va="top", fontsize=8)
    # the courtyard terrace, the house pad (the only real fill), the carport
    ax.add_patch(Rectangle((COURT[0], COURT[1]), COURT[2] - COURT[0], COURT[3] - COURT[1],
                           fc=PROP, ec="none", alpha=0.12, zorder=1))
    ax.text((COURT[0] + COURT[2]) / 2, (COURT[1] + S.S) / 2 + 10,
            f"COURTYARD TERRACE\n≈ {TERRACE:.1f} (existing ≈ 1434.3-1435.9)\nsmall fill, ≈ 10-20 CY\n2% away from the house",
            ha="center", va="center", fontsize=6.5, color=PROP, weight="bold")
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc=FILL, ec=INK, lw=1.6, hatch="..", zorder=3))
    ax.text((S.E + S.W) / 2, (S.N + S.S) / 2, f"HOUSE PAD: THE ONLY FILL AREA\nFFE {FFE:.2f} (per C-3)\n"
            "≈ 215 CY engineered fill (per C-4)\nperimeter footings / stem walls hold the pad\n(deepest at the rear west corner)",
            ha="center", va="center", fontsize=7.5, weight="bold", zorder=4,
            bbox=dict(fc="white", ec="none", pad=1.5, alpha=0.85))
    cx0, cy0, cx1, cy1 = S.CARPORT
    ax.add_patch(Rectangle((cx0, cy0), cx1 - cx0, cy1 - cy0, fill=False, ec=INK, lw=1.0, ls="--", zorder=3))
    ax.text((cx0 + cx1) / 2, (cy0 + cy1) / 2, "CARPORT\n(as C-3)", ha="center", va="center", fontsize=6.5)
    # the low wall and its steps
    ax.plot([WALL_X, WALL_X], [S.S, LD], color=PROP, lw=4, solid_capstyle="butt", zorder=5)
    wl = (S.S + LD) / 2 + 30
    ax.annotate("LOW RETAINING WALL, ≈ 2.5'\non the house's east wall line,\nhouse corner to the rear fence\n"
                "(holds the courtyard terrace)", (WALL_X, wl), (WALL_X - 330, LD + 40), fontsize=6.5, color=PROP,
                weight="bold", va="bottom", arrowprops=dict(arrowstyle="-", color=PROP, lw=0.8))
    for k in range(4):
        ax.plot([WALL_X - 30, WALL_X], [STEP_Y[0] + k * 12] * 2, color=PROP, lw=0.9, zorder=5)
    ax.text(WALL_X + 8, (STEP_Y[0] + STEP_Y[1]) / 2, "3 STEPS DOWN\n(3 risers max., no handrail)", ha="left",
            va="center", fontsize=5.5, color=PROP)
    # rear and west yards: natural grade; drainage as C-3
    ax.text((S.E + S.W) / 2, (S.S + LD) / 2, "REAR YARD: NATURAL GRADE, NO FILL\n"
            "finished grade falls away from the house (5% for 10', or 2% swales\nwhere the lot line is close); "
            "drains to the rear drain line and sump per C-3", ha="center", va="center", fontsize=6.5, color=PROP)
    ax.text((S.W + L1) / 2, (S.N + S.S) / 2, "WEST SIDE YARD:\nNATURAL GRADE,\nNO FILL\n(slope away; swale\nto the rear)",
            ha="center", va="center", fontsize=6.5, color=PROP)
    for xa, ya, xb, yb in ((S.W + 20, S.S + 70, S.W + 80, S.S + 120), ((S.E + S.W) / 2, S.S + 20, (S.E + S.W) / 2, S.S + 70),
                           (S.W + 30, (S.N + S.S) / 2 + 60, S.W + 90, (S.N + S.S) / 2 + 60)):
        ax.annotate("", (xb, yb), (xa, ya), arrowprops=dict(arrowstyle="->", color=PROP, lw=1.0))
    # what goes away: the civil set's raised yards and property-line walls
    for (xa, ya), (xb, yb) in (((L1, S.N - 40), (L1, LD)), ((S.E, LD), (L1, LD))):
        ax.plot([xa, xb], [ya, yb], color=RED, lw=3, ls=(0, (4, 3)), zorder=5)
    ax.text(L1 + 22, S.N + 40, "C-4: YARDS RAISED TO ≈ 1435.0 WITH\nPROPERTY-LINE RETAINING WALLS\n(UP TO ≈ 6', ≈ 180 LF)"
            "\nNOT NEEDED IN THIS PROPOSAL", fontsize=6.5, color=RED, weight="bold", va="bottom", rotation=90)
    # existing grades
    for x, y in ((S.E, S.N), (S.W, S.N), (S.W, S.S), (S.E, S.S), (L1, LD), (WALL_X, LD), (L0, LD), (L1, 0)):
        spot(ax, x, y, z(x, y))
    # section cuts
    ax_ = S.W - 48
    ax.plot([ax_, ax_], [S.EDGE_OF_PAVEMENT + 10, LD + 30], color=INK, lw=1.0, ls=(0, (12, 4, 2, 4)), zorder=6)
    ax.text(ax_, LD + 34, "A", ha="center", va="bottom", fontsize=11, weight="bold")
    by = S.S + 60
    ax.plot([L0 - 30, L1 + 30], [by, by], color=INK, lw=1.0, ls=(0, (12, 4, 2, 4)), zorder=6)
    ax.text(L0 - 34, by, "B", ha="right", va="center", fontsize=11, weight="bold")
    ax.text(x0 + 10, y0 + 6, "PLAN  (1/8\" = 1'-0\"; street at the bottom; existing 1' contours dashed, from the survey;\n"
            "EG = existing grade)", fontsize=8, weight="bold", va="bottom")
    return z


def section(fig, z, left, bottom, a0, a1, at, axis, title, house=None, terrace=None, scale=1 / 8, vex=2.5):
    """A section along y (axis 'y', at x=at) or along x (axis 'x', at y=at): existing grade, the proposal and
    the civil set's raised yards. Vertical exaggeration vex."""
    import numpy as np
    lo, hi = 1425.0, 1439.0
    w, h = (a1 - a0) / 12 * scale, (hi - lo) * scale * vex
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(a0, a1); ax.set_ylim(lo, hi); ax.axis("off")
    s = np.arange(a0, a1 + 1, 6.0)
    eg = np.array([z(at, v) if axis == "y" else z(v, at) for v in s])
    if axis == "x":                                                       # plan +x is west: draw east on the left
        pass
    ax.plot(s, eg, color=EARTH, lw=1.2, ls="--", label="existing grade")
    # the civil set: everything outside the house raised to about 1435.0, walls at the property lines
    lot0, lot1 = (0.0, LD) if axis == "y" else (L0, L1)
    r0 = S.S if axis == "y" else lot0                                    # the side and rear yards (the front
    raised = np.where((s >= r0) & (s <= lot1), np.maximum(eg, 1435.0), eg)   # yard falls to the street either way)
    ax.plot(s, raised, color=RED, lw=1.6, ls=(0, (4, 3)), label="civil set (C-3/C-4): yards raised, walls at the lot lines")
    for edge in (lot1,) if axis == "y" else (lot1,):
        ze = z(at, edge) if axis == "y" else z(edge, at)
        ax.plot([edge, edge], [ze - 1.5, 1435.0], color=RED, lw=3)
        ax.text(edge + 4, 1435.3, f"C-4 WALL ≈ {1435.0 - ze:.1f}' exposed", fontsize=6, color=RED, va="bottom")
    # the proposal
    prop = eg.copy()
    if terrace:
        t0, t1 = terrace
        m = (s >= t0) & (s <= t1)
        prop[m] = np.maximum(eg[m], TERRACE)
        zw = z(t1, at) if axis == "x" else z(at, t1)
        ax.plot([t1, t1], [zw - 1.0, TERRACE], color=PROP, lw=3)
        ax.text(t1 + 4, TERRACE + 0.3, f"LOW WALL ≈ {TERRACE - zw:.1f}'", fontsize=6, color=PROP, va="bottom",
                weight="bold")
    if house:
        h0, h1 = house
        m = (s >= h0) & (s <= h1)
        ax.fill_between(s[m], eg[m], FFE - 0.67, color=FILL, hatch="..", ec=EARTH, lw=0)
        ax.add_patch(Rectangle((h0, FFE - 0.67), h1 - h0, 0.67, fc="#bbb", ec=INK, lw=0.8))    # slab and base
        for e in (h0, h1):                                                # perimeter footing / stem wall
            ze = z(at, e) if axis == "y" else z(e, at)
            ax.add_patch(Rectangle((e - (8 if e == h0 else 0), ze - 1.5), 8, FFE - ze + 1.5, fc="#999", ec=INK, lw=0.8))
        ax.text((h0 + h1) / 2, FFE + 1.5, f"HOUSE  FFE {FFE:.2f}", ha="center", fontsize=7, weight="bold")
        ax.text((h0 + h1) / 2, (FFE + min(eg[m])) / 2 - 0.4, "ENGINEERED FILL\n(compaction report)", ha="center",
                va="center", fontsize=6)
        for e in (h0, h1):
            ze = z(at, e) if axis == "y" else z(e, at)
            prop[np.abs(s - e) < 3] = np.minimum(FFE - 0.5, np.maximum(ze, prop[np.abs(s - e) < 3]))
        prop[m] = np.nan
    ax.plot(s, prop, color=PROP, lw=2.0, label="proposal: natural grade outside the house; courtyard terrace")
    for lv in range(int(lo) + 1, int(hi) + 1, 2):
        ax.plot([a0, a0 + 6], [lv, lv], color=INK, lw=0.5)
        ax.text(a0 - 4, lv, f"{lv}", fontsize=5.5, ha="right", va="center")
    for v in (lot0, lot1):
        ax.plot([v, v], [lo + 0.5, lo + 2], color=INK, lw=0.8)
        ax.text(v, lo + 0.3, "LOT LINE", fontsize=5.5, ha="center", va="top")
    ax.text(a0, hi, title, fontsize=8.5, weight="bold", va="top")
    return ax


def table(fig):
    rows = [("", "Civil set (C-3/C-4)", "Proposal"),
            ("Fill under the house", "≈ 215 CY", "≈ 215 CY (same pad, FFE 1435.50)"),
            ("Fill in the yards", "≈ 306 CY", "≈ 10-20 CY (courtyard terrace)"),
            ("Total fill / cut", "≈ 521 CY / 18 CY", "≈ 225-235 CY / small"),
            ("Imported", "≈ 500 CY", "≈ 210-220 CY"),
            ("Property-line walls", "≈ 180 LF, up to ≈ 6'", "none"),
            ("Other walls", "-", "one low wall ≈ 2.5', house corner\nto the rear fence"),
            ("Foundation", "pad within raised yards", "perimeter stem walls hold the pad;\nup to ≈ 5-6' exposed at the rear west"),
            ("Drainage", "rear drain line to the sump,\npop-up emitter at the street", "same (C-3)")]
    y = 23.0
    fig.text(23.4 / W_IN, y / H_IN, "COMPARISON (approximate; quantities per C-4 and the survey)", fontsize=9,
             weight="bold", va="top")
    y -= 0.45
    for i, (a, b, c) in enumerate(rows):
        kw = dict(fontsize=7, va="top", weight="bold" if i == 0 else "normal")
        fig.text(23.4 / W_IN, y / H_IN, a, **kw)
        fig.text(25.9 / W_IN, y / H_IN, b, color=RED if i else INK, **kw)
        fig.text(28.9 / W_IN, y / H_IN, c, color=PROP if i else INK, **kw)
        y -= 0.24 + 0.16 * max(b.count("\n"), c.count("\n"))
    notes = ("NOTES\n"
             "1. The proposal keeps the civil set's floor level (FFE 1435.50) and its\n"
             "   drainage (rear drain line, sump, pop-up emitter); it changes only where\n"
             "   the fill goes.\n"
             "2. Fill only under the house and the courtyard terrace. The rear and west\n"
             "   yards stay near natural grade, so no retaining walls are needed along\n"
             "   the west or rear property lines.\n"
             "3. The courtyard (the lot's high corner) becomes an upper terrace at about\n"
             "   1435.0, held by one low wall on the house's east wall line, from the house\n"
             "   corner to the rear fence, with 3 steps down (3 risers max., no handrail).\n"
             "4. The house's perimeter footings deepen into stem walls that hold the pad,\n"
             "   deepest at the rear west corner (finish the exposed concrete, e.g. stucco\n"
             "   or a smooth plaster coat). Foundation design per the structural engineer.\n"
             "5. Finished grade falls away from the house: 5% for 10', or 2% swales where\n"
             "   the lot line is close (CRC R401.3); 6\" min. clearance to the stucco.\n"
             "6. Fill under the house (within the footprint + 5') is exempt from a grading\n"
             "   permit but needs compaction testing and a report; yard fill stays under\n"
             "   50 CY.\n"
             "7. Existing grades are read from the topographic survey and are\n"
             "   approximate; exact grades, wall heights and quantities per civil.")
    fig.text(23.4 / W_IN, (y - 0.3) / H_IN, notes, fontsize=7, va="top", family="DejaVu Sans")
    leg = [(EARTH, "--", "existing grade"), (RED, (0, (4, 3)), "civil set (C-3/C-4): raised yards, property-line walls"),
           (PROP, "-", "proposal: natural grade, courtyard terrace, low wall")]
    ly = 6.0
    fig.text(23.4 / W_IN, (ly + 0.35) / H_IN, "SECTION LINES", fontsize=8, weight="bold")
    for c, ls, lab in leg:
        fig.add_artist(plt.Line2D([23.4 / W_IN, 24.4 / W_IN], [ly / H_IN] * 2, color=c, ls=ls, lw=2, transform=fig.transFigure))
        fig.text(24.6 / W_IN, ly / H_IN, lab, fontsize=7, va="center")
        ly -= 0.3


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fig = sheet()
    z = plan(fig)
    section(fig, z, 1.6, 5.5, S.EDGE_OF_PAVEMENT, LD + 40, S.W - 48, "y",
            "SECTION A  (through the west end, street on the left; 1/8\" = 1'-0\", vertical x2.5)",
            house=(S.N, S.S))
    section(fig, z, 1.6, 0.8, L0 - 30, L1 + 30, S.S + 60, "x",
            "SECTION B  (across the rear yard, east on the left; 1/8\" = 1'-0\", vertical x2.5)",
            terrace=(L0, WALL_X))
    table(fig)
    Z.save_png(fig, OUT / "grading-proposal.png", dpi=110)
    fig.savefig(OUT / "grading-proposal.pdf")
    plt.close(fig)
    print("  ", OUT / "grading-proposal.png")


if __name__ == "__main__":
    main()
