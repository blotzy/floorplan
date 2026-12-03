# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "numpy"]
# ///
"""Owner's grading and drainage plan for the civil engineer: GD-1 (plan) and GD-2 (profiles).

The finished surface is scripts/site_grade.py (also the 3D model's ground). The idea: keep the civil set's floor,
house pad, driveway and carport; no property-line walls; and take as much water as possible to the street by
gravity, leaving a small sump for the rear yard only.

  - Front yard, front eave, entry court, driveway overflow: surface to a swale, west to catch basin CB-1.
  - Carport channel drain, the courtyard terrace's drain and the rear gutter's east downspout: one tight-lined
    trunk, under the carport slab and the front yard, to CB-1.
  - CB-1: under the parkway to an emitter at the street's edge (the civil set's pop-up location).
  - Rear yard, west side yard, the rear gutter's west downspouts: a rock swale to a sump at the rear west corner,
    pumped up the side yard to its own outlet beside the gravity one.

Writes renders/civil/grading-drainage-plan.pdf (+ .png, -profiles.png).

    uv run scripts/grading_drainage.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, Polygon as MPoly, Rectangle  # noqa: E402

import grading_proposal as GP  # noqa: E402
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402
import site_grade as G  # noqa: E402
import zoning_set as Z  # noqa: E402

OUT = S.RENDERS / "civil"
W_IN, H_IN, INK, RED = P.W_IN, P.H_IN, P.INK, P.RED
DATE = "December 2, 2026"
FFE, PAD = G.FFE, G.FFE - 0.67                    # slab subgrade: about 8" under the floor
L0, L1, LD, EP = S.LOT_X0, S.LOT_X0 + S.LOT_W, S.LOT_D, S.EDGE_OF_PAVEMENT
BLUE, GRN, EARTH, ORG = "#1565c0", "#1f6f43", "#9a7b4f", "#e65100"
CX0, CY0, CX1, CY1 = S.CARPORT
SPLIT = 690.0                                     # foundation option: slab east of the lounge | bedroom-wing line,
                                                  # raised floor (crawlspace) west of it
RAIN = 3.0                                        # in/hr, assumed design intensity (engineer to set)
label = GP.label

# the drainage system (plan inches)
DS1 = (S.E - 10.0, S.S + 6.0)                     # rear gutter's east downspout (the shed roof), tight-lined
TX = S.E - 36.0                                   # trunk line, 3' east of the house wall, under the terrace and carport
J1 = (TX, CY0 + 2)                                 # junction at the carport channel drain
TRUNK = [DS1, (TX, DS1[1]), J1, (TX, 136.0), (500.0, 136.0), (540.0, 176.0), (G.CB1[0] - 50, 176.0), G.CB1]   # 10'+ from the new trees
OUTLET = [G.CB1, (G.CB1[0], 60.0), (G.EMIT[0], 60.0), G.EMIT]
FORCE = [G.SUMP, (S.W + 84.0, G.SUMP[1]), (S.W + 84.0, 22.0), (G.EMIT[0] + 8, 22.0), (G.EMIT[0] + 8, G.EMIT[1] + 4)]   # to its own
                                                  # outlet beside the gravity one, sharing the trench across the parkway
INV = {"ds1": 1433.9, "j1": 1433.45, "cb1": 1432.5}   # trunk inverts (the line sags below the emitter's rim)


def sheet(num, title):
    fig = plt.figure(figsize=(W_IN, H_IN))
    fig.add_artist(Rectangle((0.5 / W_IN, 0.5 / H_IN), (W_IN - 1) / W_IN, (H_IN - 1) / H_IN,
                             transform=fig.transFigure, fill=False, lw=2, ec=INK))
    tb = 32.8 / W_IN
    fig.add_artist(plt.Line2D([tb, tb], [0.5 / H_IN, 23.5 / H_IN], transform=fig.transFigure, lw=1.5, color=INK))
    t = lambda y, s, **k: fig.text(tb + 0.12 / W_IN, y / H_IN, s, va="top", **k)   # noqa: E731
    t(23.3, "ACOSTA RESIDENCE", fontsize=16, weight="bold")
    t(22.85, "220 Laurel Dr\nAltadena, CA 91001\nAPN 5832-003-027", fontsize=10)
    t(21.6, "OWNER'S PROPOSAL\nfor the civil engineer's\nreview and design.\nNot for construction:\nelevations, pipe sizes\nand quantities are\napproximate, to be\nverified by civil.", fontsize=10,
      color=RED, weight="bold")
    t(18.6, f"Date: {DATE}", fontsize=9)
    t(6.2, "© 2026 Richard Acosta.\nAll rights reserved.", fontsize=8.5)
    t(3.6, title, fontsize=13, weight="bold")
    t(1.9, num, fontsize=40, weight="bold")
    return fig


def arrows(ax, pts, color, every=140.0, **k):
    """A polyline with flow arrowheads along it."""
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, zorder=k.pop("zorder", 9), **k)
    for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
        d = math.hypot(a1 - a0, b1 - b0)
        for s in np.arange(every / 2, d, every) if d > every * 0.6 else ([d / 2] if d > 30 else []):
            u = ((a1 - a0) / d, (b1 - b0) / d)
            p = (a0 + u[0] * s, b0 + u[1] * s)
            ax.add_patch(FancyArrowPatch((p[0] - u[0] * 5, p[1] - u[1] * 5), (p[0] + u[0] * 5, p[1] + u[1] * 5),
                                         arrowstyle="-|>", mutation_scale=11, color=color, lw=0, zorder=10))


def length(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])) / 12


def quantities(z):
    """(areas sq ft, earthwork CY) on a 1' grid: finished grade against the survey, and the fill under the house."""
    from shapely.geometry import Point, Polygon
    house, drive = Polygon(Z.FOOT), Polygon(S.driveway_outline())
    fill = cut = 0.0
    under = {"slab": 0.0, "split": 0.0}
    for x in np.arange(L0 + 6, L1, 12.0):
        for y in np.arange(6, LD, 12.0):
            e = z(x, y)
            if e != e:
                continue
            if house.contains(Point(x, y)):
                d = max(0.0, PAD - e)
                under["slab"] += d
                under["split"] += d if x < SPLIT else 0.0
                continue
            f = G.fg(x, y) - (0.5 if (CX0 < x < CX1 and CY0 < y < CY1) or drive.contains(Point(x, y)) else 0.0)
            fill += max(0.0, f - e); cut += max(0.0, e - f)
    return {k: v / 27 for k, v in dict(fill=fill, cut=cut, slab=under["slab"], split=under["split"]).items()}


AREAS = {   # (sq ft, runoff coefficient): plan areas, roofs with their eaves
    "A": [("Front yard, entry court", 1700, 0.45), ("Driveway (on the lot) and carport", 760, 0.9),
          ("East strip, bin pad", 480, 0.7), ("Courtyard terrace", 660, 0.8),
          ("Roof: carport", 400, 0.95), ("Roof: shed's rear gutter, to DS-1", 1560, 0.95),
          ("Roof: gable's street eave", 600, 0.95)],
    "B": [("Rear yard", 1100, 0.45), ("West side yard and the strip in front of it", 590, 0.45),
          ("Roof: gable's rear gutter, DS-2 and DS-3", 600, 0.95)],
}


def flow(zone):
    ca = sum(a * c for _, a, c in AREAS[zone])
    q = ca * RAIN / 43560
    return sum(a for _, a, _ in AREAS[zone]), q, q * 448.8


def plan(fig, z):
    x0, y0, x1, y1 = L0 - 40, EP - 32, L1 + 50, LD + 8
    ax = P.scaled_axes(fig, 0.75, 7.55, x0, y0, x1, y1, scale=3 / 16)
    # drainage zones
    ax.add_patch(Rectangle((L0, 0), L1 - L0, S.N, fc="#e3f0fb", ec="none", zorder=0))
    ax.add_patch(Rectangle((L0, S.N), S.E - L0, LD - S.N, fc="#e3f0fb", ec="none", zorder=0))
    ax.add_patch(Rectangle((S.E, S.S), L1 - S.E, LD - S.S, fc="#fdebd3", ec="none", zorder=0))
    ax.add_patch(Rectangle((S.W, 0), L1 - S.W, S.S, fc="#fdebd3", ec="none", zorder=0))
    GP.contours(ax, x0, y0, x1, y1)
    # finished contours at 6" (labelled each foot), outside the house
    gx, gy = np.meshgrid(np.arange(L0, L1 + 1, 6.0), np.arange(0, LD + 1, 6.0))
    gz = np.vectorize(G.fg)(gx, gy)
    from shapely.geometry import Point, Polygon
    hp = Polygon(Z.FOOT).buffer(1)
    gz = np.ma.masked_where(np.vectorize(lambda a, b: hp.contains(Point(a, b)))(gx, gy), gz)
    lv = np.arange(1428.0, 1438.01, 0.5)
    cs = ax.contour(gx, gy, gz, levels=lv, colors=GRN, linewidths=[1.1 if v % 1 == 0 else 0.45 for v in lv], zorder=3)
    for txt in ax.clabel(cs, levels=[v for v in lv if v % 1 == 0], fmt=lambda v: f"{v:.0f}", fontsize=6.5, inline=True):
        txt.set_path_effects(GP.HALO)
    # lot, street, house, carport, court, walls, trees
    ax.add_patch(Rectangle((L0, 0), L1 - L0, LD, fill=False, ec=INK, lw=1.6, ls="-.", zorder=5))
    ax.plot([x0, x1], [EP, EP], color=INK, lw=0.9)
    label(ax, 700, EP - 22, "LAUREL DRIVE   (edge of pavement; no curb)", size=10, weight="bold")
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc="#f4ecd6", ec=INK, lw=1.8, zorder=4))
    ax.plot([SPLIT, SPLIT], [S.N, S.S], color=ORG, lw=1.4, ls=(0, (6, 3)), zorder=6)
    label(ax, (S.E + SPLIT) / 2, 430, f"HOUSE   FF {FFE:.2f}\n(civil C-3)\n\nSLAB ON GRADE\non engineered fill", size=9, weight="bold")
    label(ax, (SPLIT + S.W) / 2, 430, "FOUNDATION OPTION (structural / geotech):\nRAISED FLOOR OVER A SEALED CRAWLSPACE\nwest of this line, stem walls to the floor framing\n"
          "(the floor is 3' to 6' above the rear and west yards);\notherwise slab on fill behind retaining stem walls", size=8, color=ORG)
    ax.add_patch(Rectangle((CX0, CY0), CX1 - CX0, CY1 - CY0, fc="#eeeeee", ec=INK, lw=1.0, ls="--", zorder=4))
    label(ax, (CX0 + CX1) / 2, 400, "CARPORT SLAB\n1434.9 at the drain\nto 1435.4 (2%)", size=8)
    ax.add_patch(MPoly(S.driveway_outline(), closed=True, fc="#f3f3f3", ec=INK, lw=0.8, zorder=2))
    label(ax, (CX0 + CX1) / 2, 60, "DRIVEWAY\n2.5% down to the carport,\ncross-fall west to the swale;\nwest edge flush (no curb)", size=7.5)
    e0, e1, e2, e3 = S.ENTRY_COURT
    ax.add_patch(Rectangle((e0, e1), e2 - e0, e3 - e1, fc="#f3f3f3", ec=INK, lw=0.6, zorder=4))
    for b in S.ENTRY_WALLS:
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc="#999", ec=INK, lw=0.5, zorder=5))
    ax.add_patch(Rectangle((L0, GP.CY0), GP.EWALL, LD - GP.CY0, fc="#555", ec=INK, lw=0.5, zorder=5))     # east-line wall
    ax.plot([S.E, S.E], [S.S, LD], color=GRN, lw=3.5, zorder=6)                                            # low wall
    ax.add_patch(Rectangle((S.E, GP.STEP_Y[0]), 33, GP.STEP_Y[1] - GP.STEP_Y[0], fc="white", ec=GRN, lw=0.8, zorder=6))
    label(ax, 150, 700, "COURTYARD TERRACE\n1435.0, 2% to AD-T", size=8, color=GRN, weight="bold")
    label(ax, S.E + 60, 745, "LOW WALL ≈ 2', 3 STEPS", size=7, color=GRN, ha="left")
    for tx, ty in S.EXIST_TREES:
        ax.add_patch(Circle((tx, ty), 60, fill=False, ec="#2e7d32", lw=0.6, ls=":", zorder=4))
        ax.add_patch(Circle((tx, ty), 4, fc="#2e7d32", ec="none", zorder=4))
    label(ax, 1087, -128, "EXIST. OLIVES: no grading or trenching in the root zones (dotted)", size=6.5, color="#2e7d32")
    ax.plot([CX1, G.PKWY_X], [0, 0], color=GRN, lw=3.2, alpha=0.55, zorder=6, solid_capstyle="butt")
    arrows(ax, [(G.PKWY_X + 6, 14), (G.SOAK[0] - 10, 14), G.SOAK], BLUE, every=90, lw=1.2, ls=(0, (4, 3)))
    ax.add_patch(Circle(G.SOAK, 14, fc="none", ec=BLUE, lw=1.2, ls=(0, (2, 2)), zorder=11))
    label(ax, G.SOAK[0] - 6, -24, "NATURAL LOW SPOT (existing condition, left as is): under the olives the parkway and this strip are\n"
          "below the street and soak in here, as they always have. Gravel or groundcover; no pit, no pipe", size=6.8, color=BLUE)
    label(ax, 1080, 22, "lot-line strip at existing grade (berm 2' inside)", size=6.5, color=BLUE)
    label(ax, 650, -40, "PARKWAY REGRADED to fall from the lot line to the street's edge (lot line ≥ 0.1' above it):\n"
          "street water stays in the street (it pooled here, in a dip at the pavement's edge)", size=7, color=GRN)
    label(ax, (CX0 + CX1) / 2, -128, "APRON: 0.15' hump 3' in", size=7)
    for tx, ty in (S.PRIVACY_TREE, S.FRONT_TREE):
        ax.add_patch(Circle((tx, ty), 26, fill=False, ec="#2e7d32", lw=0.8, zorder=4))
    ax.plot([S.W, L1], [S.N, S.N], color="#333", lw=2, zorder=6)
    label(ax, S.W + 70, S.N + 14, "FENCE, 4' GATE", size=6.5)
    # swales
    fsw = [(CX1 + 6, G.SW_Y), (G.SW_X0, G.SW_Y), G.CB1]
    arrows(ax, fsw, BLUE, lw=1.6, ls=(0, (8, 3, 2, 3)))
    label(ax, 800, G.SW_Y + 16, f"FRONT SWALE  {100 * (G.SW_Z0 - G.SW_Z1) / ((G.CB1[0] - G.SW_X0) / 12):.1f}%  (planted or cobble; 10' inside the lot line, 7'+ from the new trees)", size=8, color=BLUE, weight="bold")
    rsw = [(S.E + 30, G.RS_Y), G.SUMP]
    arrows(ax, rsw, BLUE, lw=1.6, ls=(0, (8, 3, 2, 3)))
    label(ax, 800, G.RS_Y + 16, "REAR SWALE  about 4-7%  (river rock on fabric, 2-3' wide, 8' off the house)", size=8, color=BLUE, weight="bold")
    arrows(ax, [(S.W + 60, S.N + 30), G.SUMP], BLUE, lw=1.6, ls=(0, (8, 3, 2, 3)))
    label(ax, S.W + 34, 430, "SIDE YARD about 12%:\nlandscape steps", size=7, color=BLUE, rotation=90)
    # pipes, drains
    ax.plot([L0 + 30, CX1], [CY0, CY0], color=BLUE, lw=5, zorder=9, solid_capstyle="butt")
    label(ax, (CX0 + CX1) / 2, CY0 - 14, "CHANNEL DRAIN 1434.9, sediment basket", size=7.5, color=BLUE, weight="bold")
    arrows(ax, TRUNK, BLUE, lw=2.6)
    arrows(ax, [G.AD_T, (TX, G.AD_T[1])], BLUE, every=40, lw=2.0)
    arrows(ax, OUTLET, BLUE, lw=3.2)
    arrows(ax, FORCE, INK, every=220, lw=1.8, ls=(0, (5, 3)))
    for p_, s_ in ((G.AD_T, "AD-T 1434.75"), (G.CB1, f"CB-1  rim {G.SW_Z1:.1f}")):
        ax.add_patch(Rectangle((p_[0] - 8, p_[1] - 8), 16, 16, fc="white", ec=BLUE, lw=2, zorder=11))
    label(ax, G.AD_T[0] - 12, G.AD_T[1] - 20, "AD-T rim 1434.75", size=7.5, color=BLUE, weight="bold")
    label(ax, G.CB1[0] - 14, G.CB1[1] + 24, f"CB-1 rim {G.SW_Z1:.1f}\n(catch basin, sump bottom)", size=7.5, color=BLUE, weight="bold", ha="right")
    ax.add_patch(Circle(G.SUMP, 13, fc=RED, ec=INK, lw=1.2, zorder=11))
    label(ax, G.SUMP[0] - 20, G.SUMP[1] + 30, f"SUMP rim ≈ {G.fg(*G.SUMP) - 0.3:.1f}\npump + alarm + battery backup", size=7.5, color=RED, weight="bold", ha="right")
    ax.add_patch(Circle(G.EMIT, 10, fc="white", ec=BLUE, lw=2.4, zorder=11))
    label(ax, G.EMIT[0] + 4, G.EMIT[1] - 26, f"EMITTER / OUTLET rim {G.EMIT_Z:.1f}\n(as C-3's pop-up; street edge ≈ 1432.9)", size=7.5, color=BLUE, weight="bold", ha="center")
    for (dx, dy), nm in ((DS1, "DS-1"), ((850.0, S.S + 6), "DS-2"), ((S.W - 10.0, S.S + 6), "DS-3")):
        ax.add_patch(Circle((dx, dy), 5, fc=BLUE, ec="none", zorder=11))
        label(ax, dx + 10, dy + 16, nm + (" (tight-lined)" if nm == "DS-1" else " to rock splash"), size=7, color=BLUE, ha="left")
    label(ax, TX - 10, 380, "TRUNK under the terrace and carport slab (sleeved)", size=7, color=BLUE, rotation=90)
    label(ax, 830, 190, "TRUNK: 4-6\" solid pipe, 12\" min. cover; runs full (sags below the outlet): cleanouts at bends and every 50'", size=7.5, color=BLUE)
    label(ax, S.W + 96, 330, "PUMPED LINE 1½-2\"", size=7, rotation=90)
    # overflow routes
    for a, b in (((CX1 - 30, 150), (CX1 + 50, 90)), ((G.CB1[0] + 40, 50), (G.CB1[0] + 150, -60)), ((G.SUMP[0] + 20, G.SUMP[1] - 10), (L1 + 30, G.SUMP[1] - 40))):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=16, color=ORG, lw=2.2, ls=(0, (3, 2)), zorder=12))
    # spot grades
    def fgs(x, y, dx=8, dy=8, **k):
        ax.plot([x], [y], marker="x", color=GRN, ms=5, mew=1.2, zorder=12)
        label(ax, x + dx, y + dy, f"{G.fg(x, y):.1f}", size=7.5, color=GRN, weight="bold", **{"ha": "left", **k})
    for x in (520, 760, 1000, S.W - 8):
        fgs(x, S.N - 4, dy=-12); fgs(x, 2, dy=10)
    for x in (S.E + 60, 700, 1000, S.W - 70):
        fgs(x, S.S + 4, dy=-14)
    for y in (S.N + 40, 430, S.S - 20):
        fgs(S.W + 4, y)
    for pt in ((S.W + 60, S.N - 4), (S.W + 60, 2), (60, 560), (L1 - 10, LD - 10), (S.E + 30, LD - 8), (700, LD - 8)):
        fgs(*pt)
    for x, v in ((269, 1436.25), (595, 1435.17), (872, 1434.33), (1028, 1433.51), (1243, 1433.37)):
        label(ax, x, EP + 12, f"EP {v:.2f}", size=7, color="#6b5230", weight="bold")
    label(ax, 400, 216, "ENTRY COURT\n1435.3", size=7)
    return ax


def tables(fig, q):
    X = 23.6
    tx = lambda y, s, **k: fig.text(X / W_IN, y / H_IN, s, va="top", **{"fontsize": 8.6, **k})   # noqa: E731
    tx(23.2, "HOW IT WORKS", fontsize=11, weight="bold")
    tx(22.85,
       "1. FRONT (blue tint) drains to the street by gravity. The yard falls 5% from the\n"
       "   house to a swale 10' inside the front line; the swale runs west at 1.4% to\n"
       "   catch basin CB-1. The street's edge is higher than the yard along most of\n"
       "   the frontage, so the only gravity outlet is the northwest corner (≈ 1432.9).\n"
       "2. ONE TRUNK LINE carries the carport's channel drain, the terrace's drain (AD-T)\n"
       "   and the shed roof's rear gutter (DS-1) under the carport slab and the front\n"
       "   yard to CB-1. It is tight-lined and runs under a little head (its outlet is\n"
       "   only 1.9' below the channel drain), like a downspout line to a pop-up emitter.\n"
       "3. CB-1 TO THE STREET: one pipe under the parkway, clear of the olives, to an\n"
       "   emitter or County-standard outlet at the pavement's edge, where the civil set\n"
       "   (C-3) already puts its pop-up emitter. Road permit with the driveway work.\n"
       "4. REAR (orange tint) cannot reach the street by gravity (≈ 1429 against 1433).\n"
       "   It runs on the surface: 2% off the house to a rock swale, west to a sump at\n"
       "   the low corner, pumped up the side yard to its own outlet beside the gravity\n"
       "   one (same trench across the parkway). It serves about a quarter of the site.\n"
       "5. IF ANYTHING CLOGS OR FAILS (orange arrows): the driveway spills west into the\n"
       "   front swale; the swale spills over its berm at the northwest corner to the\n"
       "   street; the sump corner ponds about 6' below the floor and follows the\n"
       "   natural (existing) path west. Nothing drains toward the house.\n"
       "6. STREET WATER STAYS IN THE STREET: the parkway east of the olives is regraded\n"
       "   to fall to the pavement (the lot line just above its edge, filling the dip\n"
       "   where water used to pool), and the driveway's apron has a small hump.\n"
       "   Under the olives the lot line stays at existing grade with the swale's berm\n"
       "   2' inside it: that strip and the parkway, below the street, soak in at their\n"
       "   low point near the west corner, as they always have (left as is).\n"
       "7. NO PROPERTY-LINE WALLS. The rear and west yards stay near natural grade,\n"
       "   so the floor stands 3' to 6' above them: see the foundation option on the plan.")
    a_a, q_a, g_a = flow("A"); a_b, q_b, g_b = flow("B")
    tx(15.0, f"DRAINAGE AREAS   (rational method, i = {RAIN:g} in/hr assumed; civil to confirm)", fontsize=10, weight="bold")
    rows = [("TO THE STREET BY GRAVITY (CB-1)", "", "")] + [(f"   {n}", f"{a:,}", f"{c:.2f}") for n, a, c in AREAS["A"]] + \
           [("   Subtotal", f"{a_a:,}", f"{q_a:.2f} cfs ({g_a:.0f} gpm)"), ("TO THE SUMP (pumped to the street)", "", "")] + \
           [(f"   {n}", f"{a:,}", f"{c:.2f}") for n, a, c in AREAS["B"]] + [("   Subtotal", f"{a_b:,}", f"{q_b:.2f} cfs ({g_b:.0f} gpm)")]
    y = 14.6
    fig.text((X + 5.2) / W_IN, y / H_IN, "sq ft", fontsize=8, weight="bold", ha="right", va="top")
    fig.text((X + 5.6) / W_IN, y / H_IN, "C  /  peak flow", fontsize=8, weight="bold", va="top")
    for n, a, c in rows:
        y -= 0.27
        w = "bold" if not n.startswith("   ") or "Subtotal" in n else "normal"
        fig.text(X / W_IN, y / H_IN, n, fontsize=8.3, va="top", weight=w)
        fig.text((X + 5.2) / W_IN, y / H_IN, a, fontsize=8.3, va="top", ha="right", weight=w)
        fig.text((X + 5.6) / W_IN, y / H_IN, c, fontsize=8.3, va="top", weight=w)
    y -= 0.55
    fig.text(X / W_IN, y / H_IN, "COMPARISON (approximate)", fontsize=10, weight="bold", va="top")
    tot_slab, tot_split = q["fill"] + q["slab"], q["fill"] + q["split"]
    cmp_ = [("", "Civil set C-3", "This plan"),
            ("Fill under the house", "≈ 215 CY", f"≈ {q['slab']:.0f} CY slab  /  ≈ {q['split']:.0f} CY split"),
            ("Fill outside the house", "≈ 306 CY", f"≈ {q['fill']:.0f} CY  (cut ≈ {q['cut']:.0f} CY)"),
            ("Total fill", "≈ 521 CY", f"≈ {tot_slab:.0f} CY slab  /  ≈ {tot_split:.0f} CY split"),
            ("Property-line walls", "≈ 180 LF, to ≈ 6'", "none"),
            ("Other site walls", "east line ≈ 3.5'", "same + bench; low wall ≈ 2'"),
            ("Area drains", "≈ 12 + linear drain", "2 + linear drain + sump basin"),
            ("Buried gravity pipe", f"≈ 260 LF", f"≈ {length(TRUNK) + length(OUTLET) + 8:.0f} LF"),
            ("Pumped line", "≈ 75 LF", f"≈ {length(FORCE):.0f} LF"),
            ("Runoff that depends on the pump", "all but the front yard", f"≈ {100 * q_b / (q_a + q_b):.0f}% of the peak flow"),
            ("Floor above the yards", "≈ 6\" all round", "6\" front/east; 3' to 6' rear/west")]
    for i, (a, b, c) in enumerate(cmp_):
        y -= 0.29
        w = "bold" if i == 0 else "normal"
        fig.text(X / W_IN, y / H_IN, a, fontsize=8.3, va="top", weight=w)
        fig.text((X + 3.1) / W_IN, y / H_IN, b, fontsize=8.3, va="top", weight=w, color=RED)
        fig.text((X + 5.2) / W_IN, y / H_IN, c, fontsize=8.3, va="top", weight=w, color=GRN)
    # under the plan: legend and the list for civil
    bx = lambda xi, y, s, **k: fig.text(xi / W_IN, y / H_IN, s, va="top", **{"fontsize": 8.6, **k})   # noqa: E731
    bx(0.9, 7.25, "FOR THE CIVIL ENGINEER TO VERIFY AND DESIGN", fontsize=11, weight="bold")
    bx(0.9, 6.85,
       "a. Street-edge elevations at the outlet (survey: EP 1433.37 at 103' from the east line and 1432.76 a foot past the west corner, so about 1432.9 at the\n"
       "   outlet, with no shot between them: please shoot it) and the County's outlet detail in the parkway;\n"
       "   CB-1's rim must stay above the outlet. If the corner is flatter than surveyed, raise the west end of the swale and the berm together.\n"
       "b. The trunk's hydraulics: head from the channel drain (1434.9) and AD-T (1434.75) to the outlet (1433.0); 6\" is suggested from the carport junction on.\n"
       "   Weep holes in gravel at CB-1 and the outlet's elbow so the sag drains between storms, or a continuously graded line if the cover can be made to work.\n"
       "c. Sleeves for the trunk through the carport's footings and under its slab; cleanouts at each bend; sediment basket in the channel drain.\n"
       "d. Sump basin, pump, check valve, high-water alarm and battery backup for the flow shown; its line runs to its own outlet beside the gravity outlet.\n"
       "e. Low-impact-development measures if required for a fire rebuild: the swales and DS-2/DS-3's rock splash pads already disconnect most of the roof.\n"
       "f. Erosion control for rainy-season grading; fill under the slab and behind any retaining stem walls per the geotechnical report.\n"
       "g. Routing clear of the water service, the electrical conduit (west side yard), the old sewer lateral (under the old driveway) and the new trees.",
       fontsize=8.3)
    lx, ly = 0.9, 3.25
    bx(lx, ly, "LEGEND", fontsize=10, weight="bold")
    items = [("Finished contour, 6\" interval (1' bold)", dict(color=GRN, lw=1.1)), ("Existing 1' contour (survey)", dict(color="#c8b089", lw=0.8, ls="--")),
             ("Swale (surface flow)", dict(color=BLUE, lw=1.6, ls=(0, (8, 3, 2, 3)))), ("Gravity pipe (tight-lined trunk, outlet)", dict(color=BLUE, lw=2.8)),
             ("Pumped line", dict(color=INK, lw=1.8, ls=(0, (5, 3)))), ("Overflow route if a drain clogs or the pump fails", dict(color=ORG, lw=2.2, ls=(0, (3, 2)))),
             ("Foundation option line (slab | raised floor)", dict(color=ORG, lw=1.4, ls=(0, (6, 3))))]
    for i, (s, kw) in enumerate(items):
        yy = ly - 0.36 - 0.3 * (i % 4); xx = lx + 7.6 * (i // 4)
        fig.add_artist(plt.Line2D([xx / W_IN, (xx + 0.8) / W_IN], [(yy - 0.07) / H_IN] * 2, transform=fig.transFigure, **kw))
        bx(xx + 0.95, yy, s, fontsize=8.3)
    bx(lx + 15.4, ly - 0.36, "x 1434.2   finished spot grade\nEP 1433.37   street edge (survey)\nBlue tint: drains to the street by gravity\nOrange tint: drains to the sump", fontsize=8.3)
    fig.text(0.9 / W_IN, 23.15 / H_IN, "GRADING AND DRAINAGE PLAN   3/16\" = 1'-0\"   (street at the bottom; plan north is down)", fontsize=10.5, weight="bold", va="top")


def profile(fig, z, left, bottom, w, h, path, title, lo, hi, marks=(), pipe=None, extra=None):
    """A profile along `path` (plan points): existing and finished ground, optional pipe [(station ft, invert)]."""
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    st, pts = [0.0], [path[0]]
    for a, b in zip(path, path[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1]); n = max(2, int(d / 6))
        for k in range(1, n + 1):
            pts.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)); st.append(st[-1] + d / n / 12)
    st = np.array(st)
    ex = np.array([z(*p) for p in pts])
    fg = np.array([np.nan if (S.E < p[0] < S.W and S.N < p[1] < S.S) else G.fg(*p) for p in pts])
    ax.plot(st, ex, color=EARTH, lw=1.0, ls="--", label="existing grade (survey)")
    ax.plot(st, fg, color=GRN, lw=1.8, label="finished grade")
    if pipe:
        ax.plot([s for s, _ in pipe], [v for _, v in pipe], color=BLUE, lw=2.4, label="pipe invert")
    for s, v, txt, col in marks:
        ax.plot([s], [v], marker="o", color=col, ms=5, zorder=6)
        ax.annotate(txt, (s, v), (s, v + (hi - lo) * 0.09), fontsize=7.5, color=col, ha="center", weight="bold",
                    arrowprops=dict(arrowstyle="-", color=col, lw=0.6), path_effects=GP.HALO)
    if extra:
        extra(ax, st, pts)
    ax.set_xlim(st[0], st[-1]); ax.set_ylim(lo, hi)
    ax.set_title(title, fontsize=10, weight="bold", loc="left")
    ax.set_xlabel("feet along the line", fontsize=8); ax.tick_params(labelsize=7.5)
    ax.grid(True, color="#ddd", lw=0.5); ax.legend(fontsize=7.5, loc="upper right", framealpha=0.95)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return ax, st, pts


def sheet2(z):
    fig = sheet("GD-2", "DRAINAGE\nPROFILES")
    fig.text(0.9 / W_IN, 23.15 / H_IN, "PROFILES   (vertical exaggerated; elevations in feet; lines keyed to GD-1)", fontsize=10.5, weight="bold", va="top")
    # 1. the trunk: DS-1 to the outlet
    path = TRUNK + OUTLET[1:]
    cum = [0.0]
    for a, b in zip(path, path[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]) / 12)
    s_j1, s_cb, s_em = cum[2], cum[len(TRUNK) - 1], cum[-1]
    pipe = [(0, INV["ds1"]), (s_j1, INV["j1"]), (cum[4], 1433.15), (s_cb, INV["cb1"]), (s_em - 1.5, INV["cb1"] - 0.15), (s_em - 1.5, G.EMIT_Z)]

    def ex1(ax, st, pts):
        ax.plot([0, s_em], [G.EMIT_Z, G.EMIT_Z], color=BLUE, lw=0.8, ls=":")
        ax.text(s_em * 0.45, G.EMIT_Z - 0.16, f"outlet rim {G.EMIT_Z:.1f}: the line below this holds water after a storm (weep holes in gravel at CB-1 and the outlet)",
                fontsize=7.5, color=BLUE, ha="center", va="top")
        hg = [G.EMIT_Z + 0.3 + 0.006 * (s_em - s) for s in st]
        ax.plot(st, hg, color=ORG, lw=1.2, ls=(0, (6, 2)), label="hydraulic grade at peak flow (≈ 0.6'/100')")
        ax.plot([0, s_em], [FFE, FFE], color=INK, lw=0.8); ax.text(2, FFE + 0.05, f"floor {FFE:.2f}", fontsize=7.5)
    marks = [(0, 1434.9, "DS-1\n(gutter above)", BLUE), (cum[1] + (G.AD_T[1] - DS1[1]) / -12 if False else cum[1] + 3.5, 1434.75, "AD-T\nrim 1434.75", BLUE),
             (s_j1, 1434.9, "CHANNEL DRAIN\ngrate 1434.9", BLUE), (s_cb, G.SW_Z1, f"CB-1\nrim {G.SW_Z1:.1f}", BLUE), (s_em - 1.5, G.EMIT_Z, f"OUTLET\n{G.EMIT_Z:.1f}", BLUE)]
    profile(fig, z, 1.3, 16.6, 30.4, 5.6, path, "1.  TRUNK LINE: rear-east downspout (DS-1) → terrace drain → carport channel drain → under the front yard → CB-1 → outlet at the street",
            1431.5, 1436.2, marks, pipe, ex1)
    # 2. front swale
    p2 = [(CX1 + 6, G.SW_Y), G.CB1, (S.W, G.SW_Y), (L1, G.SW_Y)]

    def ex2(ax, st, pts):
        hw = [G.house_wall(min(p[0], S.W)) if p[0] <= S.W else np.nan for p in pts]
        ax.plot(st, hw, color=INK, lw=1.0, ls="-.", label="grade at the house wall")
        ep = [np.interp(p[0], [131, 269, 595, 701, 872, 1028, 1243, 1371], [1436.69, 1436.25, 1435.17, 1434.93, 1434.33, 1433.51, 1433.37, 1432.76]) for p in pts]
        ax.plot(st, ep, color=RED, lw=1.2, ls=":", label="street edge opposite (survey)")
        pl = [G.fg(p[0], 1.0) for p in pts]
        ax.plot(st, pl, color=GRN, lw=0.8, ls=(0, (2, 2)), label="front lot line (berm at the west end)")
    scb = (G.CB1[0] - CX1 - 6) / 12
    profile(fig, z, 1.3, 9.2, 14.4, 5.6, p2, "2.  FRONT SWALE, east to west: the street edge is above the yard until the northwest corner",
            1432.0, 1437.0, [(scb, G.SW_Z1, f"CB-1 {G.SW_Z1:.1f}", BLUE)], None, ex2)
    # 3. rear swale
    p3 = [(L0 + 20, G.RS_Y), (S.E - 1, G.RS_Y), (S.E + 1, G.RS_Y), G.SUMP, (L1, G.RS_Y)]

    def ex3(ax, st, pts):
        ax.plot([st[0], st[-1]], [FFE, FFE], color=INK, lw=1.0); ax.text(st[-1] * 0.5, FFE + 0.1, f"house floor {FFE:.2f}", fontsize=7.5, ha="center")
        ax.fill_between(st, [G.fg(*p) for p in pts], FFE, where=[S.E < p[0] < S.W for p in pts], color="#f4ecd6", alpha=0.6, lw=0)
        ax.text((S.W + S.E) / 2 / 12 - 2, 1433.6, "floor above the rear yard: 3' at the east end, 6' at the west end\n(crawlspace stem wall, or a retaining stem wall holding the slab's fill)",
                fontsize=7.5, ha="center", color=ORG)
    ssu = (S.E - L0 - 20 + 2 + G.SUMP[0] - S.E - 1) / 12
    profile(fig, z, 17.2, 9.2, 14.5, 5.6, p3, "3.  REAR SWALE, east to west: terrace, low wall, then a steady fall to the sump",
            1427.5, 1437.0, [(ssu, G.fg(*G.SUMP) - 0.3, "SUMP", RED)], None, ex3)
    # 4. north-south section through the bedroom wing
    xs = 1000.0
    p4 = [(xs, EP), (xs, 0), (xs, S.N - 0.5), (xs, S.N + 0.5), (xs, S.S - 0.5), (xs, S.S + 0.5), (xs, LD)]

    def ex4(ax, st, pts):
        a, b = (S.N - EP) / 12, (S.S - EP) / 12
        ax.add_patch(Rectangle((a, FFE), b - a, 0.45, fc="#bbb", ec=INK, lw=0.8))
        ax.plot([a, a], [G.fg(xs, S.N - 2) - 1.5, FFE], color=INK, lw=2.5); ax.plot([b, b], [G.fg(xs, S.S + 2) - 1.5, FFE], color=INK, lw=2.5)
        ax.text((a + b) / 2, FFE + 0.7, f"HOUSE  floor {FFE:.2f}", fontsize=8, ha="center", weight="bold")
        ax.text((a + b) / 2, 1432.6, "crawlspace (option) or engineered fill", fontsize=7.5, ha="center", color=ORG)
        ax.text((G.SW_Y - EP) / 12, G.swale(xs) - 0.35, "front swale", fontsize=7.5, ha="center", color=BLUE, va="top")
        ax.text((14 - EP) / 12, G.fg(xs, 14) - 0.35, "lot-line strip\n(parkway's water,\nwest to the low spot)", fontsize=7, ha="center",
                color=BLUE, va="top")
        ax.text((G.RS_Y - EP) / 12, G.fg(xs, G.RS_Y) - 0.35, "rear swale", fontsize=7.5, ha="center", color=BLUE, va="top")
        ax.axvline(-EP / 12, color="#888", lw=0.6, ls=":"); ax.axvline((LD - EP) / 12, color="#888", lw=0.6, ls=":")
        ax.text(-EP / 12, 1437.6, "front lot line", fontsize=7, ha="center"); ax.text((LD - EP) / 12 - 1, 1437.6, "rear lot line", fontsize=7, ha="right")
        ax.text(1, 1434.0, "street", fontsize=7.5)
    profile(fig, z, 1.3, 1.6, 14.4, 5.8, p4, "4.  SECTION through the bedroom wing (street on the left): the yard falls to a swale on each side",
            1427.5, 1438.2, [], None, ex4)
    # 5. west side yard and the pumped line
    xw = S.W + 60
    p5 = [(xw, EP), (xw, 0), (xw, S.N), G.SUMP, (xw, LD)]
    sg = (S.N - EP) / 12
    ss = (G.SUMP[1] - EP) / 12
    profile(fig, z, 17.2, 1.6, 14.5, 5.8, p5, "5.  WEST SIDE YARD (street on the left): the strip and the side yard fall to the sump; the pumped line climbs back to the street",
            1426.0, 1436.0, [(sg, G.GATE, f"GATE {G.GATE:.1f}", INK), (ss, G.fg(*G.SUMP) - 0.3, "SUMP", RED)],
            [(ss, G.fg(*G.SUMP) - 2.5), (sg, G.GATE - 1.2), ((22 - EP) / 12, G.fg(xw, 22) - 1.2), ((G.EMIT[1] - EP) / 12, G.EMIT_Z - 1.0)], None)
    return fig


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    _, z, _ = P.survey()
    q = quantities(z)
    fig = sheet("GD-1", "GRADING AND\nDRAINAGE PLAN")
    plan(fig, z)
    tables(fig, q)
    Z.save_png(fig, OUT / "grading-drainage-plan.png", dpi=110)
    fig2 = sheet2(z)
    Z.save_png(fig2, OUT / "grading-drainage-profiles.png", dpi=110)
    from matplotlib.backends.backend_pdf import PdfPages
    with PdfPages(OUT / "grading-drainage-plan.pdf") as pdf:
        pdf.savefig(fig); pdf.savefig(fig2)
    plt.close(fig); plt.close(fig2)
    print("  ", OUT / "grading-drainage-plan.pdf", {k: round(v) for k, v in q.items()}, flow("A"), flow("B"))


if __name__ == "__main__":
    main()
