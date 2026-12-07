# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "numpy"]
# ///
"""Owner's grading changes from the civil set (GC-1), for the civil engineer: grading only, drainage by civil.

The finished surface is scripts/site_grade.py (also the 3D model's ground); the civil set's grade, approximately,
is grading_proposal.civ (C-3/C-4: the side and rear yards raised to about 1435.0 behind lot-line walls).

Writes renders/civil/grading-changes.pdf (+ .png).

    uv run scripts/grading_changes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon as MPoly, Rectangle  # noqa: E402

import grading_drainage as GD  # noqa: E402
import grading_proposal as GP  # noqa: E402
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402
import site_grade as G  # noqa: E402
import zoning_set as Z  # noqa: E402

OUT = GD.OUT
W_IN, H_IN, INK, RED = P.W_IN, P.H_IN, P.INK, P.RED
GRN, EARTH, ORG, BLUE = GD.GRN, GD.EARTH, GD.ORG, GD.BLUE
L0, L1, LD, EP = GD.L0, GD.L1, GD.LD, GD.EP
CX0, CY0, CX1, CY1 = S.CARPORT
FFE = G.FFE
label = GP.label
CHG = "#fdebd3"                                   # tint: changed from C-3
SAME = "#eeeeee"                                  # tint: as C-3
SPOTS = [(420, S.S + 48), (600, S.S + 48), (790, S.S + 48), (1000, S.S + 48), (1200, S.S + 48),
         (1000, LD - 24), (1200, LD - 24),
         (S.W + 110, 400), (S.W + 50, 575)]


# The civil set's latest C-3 (12" concrete channel version), read off the sheet (approximate): its finished
# grades at the house walls and the lot lines; the side and rear yards fall straight between them.
C3_HOUSE_REAR = [(356.0, 1433.0), (594.0, 1432.4), (790.0, 1431.8), (951.0, 1431.3), (1107.0, 1430.8),
                 (1220.0, 1430.5), (1358.0, 1428.6)]                     # x along y = S.S (house rear wall, extended)
C3_REAR_LINE = [(333.0, 1432.74), (572.0, 1431.72), (768.0, 1430.0), (963.0, 1429.6), (1097.0, 1429.3),
                (1229.0, 1429.0), (1358.0, 1428.4)]                      # x along the rear lot line
C3_HOUSE_WEST = [(0.0, 1435.0), (245.0, 1435.0), (341.0, 1433.9), (449.0, 1432.5), (619.2, 1430.5)]   # y along x = S.W
C3_WEST_LINE = [(0.0, 1433.0), (245.0, 1431.0), (439.0, 1430.3), (617.0, 1428.6)]                    # y along the west line


def civ(x, y, z):
    """The latest C-3's finished grade, approximately: as the proposal at the front, driveway, carport and courtyard;
    the side and rear yards near natural grade, falling to the lot lines."""
    import numpy as np
    it = lambda pts, v: float(np.interp(v, [p[0] for p in pts], [p[1] for p in pts]))   # noqa: E731
    if S.E < x < S.W and S.N < y < S.S:
        return FFE
    if x >= S.E and S.S <= y <= LD:                                        # rear yard (and the rear-west corner)
        a, b = it(C3_HOUSE_REAR, x), it(C3_REAR_LINE, x)
        return a + (b - a) * (y - S.S) / (LD - S.S)
    if x >= S.W and S.N <= y < S.S:                                        # west side yard
        a, b = it(C3_HOUSE_WEST, y), it(C3_WEST_LINE, y)
        return a + (b - a) * (x - S.W) / (L1 - S.W)
    return G.fg(x, y)


def plan(fig, z):
    x0, y0, x1, y1 = L0 - 40, EP - 32, L1 + 50, LD + 8
    ax = P.scaled_axes(fig, 0.75, 7.55, x0, y0, x1, y1, scale=3 / 16)
    ax.add_patch(Rectangle((L0, 0), L1 - L0, LD, fc=SAME, ec="none", zorder=0))
    ax.add_patch(Rectangle((S.E, S.S), L1 - S.E, LD - S.S, fc=CHG, ec="none", zorder=0))      # rear yard
    ax.add_patch(Rectangle((S.W, S.N), L1 - S.W, S.S - S.N, fc=CHG, ec="none", zorder=0))     # west side yard
    GP.contours(ax, x0, y0, x1, y1)
    gx, gy = np.meshgrid(np.arange(L0, L1 + 1, 6.0), np.arange(0, LD + 1, 6.0))
    gz = np.vectorize(G.fg)(gx, gy)
    from shapely.geometry import Point, Polygon
    hp = Polygon(Z.FOOT).buffer(1)
    gz = np.ma.masked_where(np.vectorize(lambda a, b: hp.contains(Point(a, b)))(gx, gy), gz)
    lv = np.arange(1428.0, 1438.01, 0.5)
    cs = ax.contour(gx, gy, gz, levels=lv, colors=GRN, linewidths=[1.1 if v % 1 == 0 else 0.45 for v in lv], zorder=3)
    for txt in ax.clabel(cs, levels=[v for v in lv if v % 1 == 0], fmt=lambda v: f"{v:.0f}", fontsize=6.5, inline=True):
        txt.set_path_effects(GP.HALO)
    ax.add_patch(Rectangle((L0, 0), L1 - L0, LD, fill=False, ec=INK, lw=1.6, ls="-.", zorder=5))
    ax.plot([x0, x1], [EP, EP], color=INK, lw=0.9)
    label(ax, 700, EP - 22, "LAUREL DRIVE   (edge of pavement; no curb)", size=10, weight="bold")
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc="#f4ecd6", ec=INK, lw=1.8, zorder=4))
    ax.plot([GD.SPLIT, GD.SPLIT], [S.N, S.S], color=ORG, lw=1.4, ls=(0, (6, 3)), zorder=6)
    label(ax, (S.E + GD.SPLIT) / 2, 430, f"HOUSE   FF {FFE:.2f}  (as C-3)\nSLAB ON GRADE on engineered fill", size=9, weight="bold")
    label(ax, (GD.SPLIT + S.W) / 2, 430, "FOUNDATION OPTION (structural / geotech):\nthe floor stands 3' to 6' above the rear and west yards:\n"
          "raised floor over a sealed crawlspace west of this line,\nor slab on fill behind retaining stem walls", size=8, color=ORG)
    ax.add_patch(Rectangle((CX0, CY0), CX1 - CX0, CY1 - CY0, fc="#e4e4e4", ec=INK, lw=1.0, ls="--", zorder=4))
    label(ax, (CX0 + CX1) / 2, 400, "CARPORT SLAB\n(as C-3)", size=8)
    ax.add_patch(MPoly(S.driveway_outline(), closed=True, fc="#f3f3f3", ec=INK, lw=0.8, zorder=2))
    label(ax, (CX0 + CX1) / 2, 60, "DRIVEWAY\n(as C-3)", size=7.5)
    e0, e1, e2, e3 = S.ENTRY_COURT
    ax.add_patch(Rectangle((e0, e1), e2 - e0, e3 - e1, fc="#f3f3f3", ec=INK, lw=0.6, zorder=4))
    ax.add_patch(Rectangle((L0, GP.CY0), GP.EWALL, LD - GP.CY0, fc="#555", ec=INK, lw=0.5, zorder=5))     # east-line wall
    label(ax, L0 + 22, 560, "EAST-LINE WALL (as C-3)", size=6.5, rotation=90)
    label(ax, 150, 700, "COURTYARD\n≈ 1435.0 (as C-3)", size=8, weight="bold")
    label(ax, 800, 120, "FRONT YARD, ENTRY COURT, DRIVEWAY AND CARPORT AS THE CIVIL SET (C-3)  (gray)", size=8.5, weight="bold")
    label(ax, 650, -40, "PARKWAY: existing grade", size=7, color=GRN)
    for tx, ty in S.EXIST_TREES:
        ax.add_patch(Circle((tx, ty), 4, fc="#2e7d32", ec="none", zorder=4))
    # the changes
    ax.plot([S.E + 4, S.E + 4], [S.S, LD], color=GRN, lw=3.5, zorder=6)                                            # low wall
    ax.add_patch(Rectangle((S.E + 8, GP.STEP_Y[0]), 33, GP.STEP_Y[1] - GP.STEP_Y[0], fc="white", ec=GRN, lw=0.8, zorder=6))
    label(ax, S.E + 46, 745, "① RETAINING WALL ≈ 2', 3 STEPS", size=7.5, color=GRN, weight="bold", ha="left")
    for ya, yb in ((S.S, G.TER_STEPS[0]), (G.TER_STEPS[1], G.WALL_END)):
        ax.add_patch(Rectangle((G.TER_X - 4, ya), 8, yb - ya, fc="#999", ec=INK, lw=0.6, zorder=7))
    for k in range(3):
        ax.add_patch(Rectangle((G.TER_X - 4 + 12 * k, G.TER_STEPS[0]), 12, G.TER_STEPS[1] - G.TER_STEPS[0], fc="white", ec=GRN, lw=0.8, zorder=7))
    label(ax, G.TER_X - 12, LD - 22, f"③ TERRACE WALL ≈ {(G.ter_wall_top(G.RS_Y) - G.TER_2) * 12:.0f}\" (detail C)",
          size=7.5, color=GRN, weight="bold", ha="right")
    label(ax, (S.E + G.TER_X) / 2, 690, f"② UPPER TERRACE\n2.5% west, {G.TER_1:.1f} to {G.terrace(G.TER_X - 7):.1f}", size=8, color=GRN, weight="bold")
    label(ax, (G.TER_X + G.SUMP[0]) / 2, 690, f"② LOWER TERRACE   2.5% west, {G.TER_2:.1f} to {G.terrace(G.SUMP[0]):.1f}", size=8, color=GRN, weight="bold")
    ax.plot([S.E, L1 - 24], [G.RS_Y, G.RS_Y], color=GRN, lw=1.3, ls=(0, (8, 3, 2, 3)), zorder=6)
    label(ax, 1000, G.RS_Y - 12, "LOW LINE about 9½' off the house: each terrace falls 2% from the house to it (drains or swale per civil)", size=7, color=GRN)
    label(ax, 1030, LD - 10, "④ planted edge inside the line meets the natural ground (≤ about 1'; 3' wide by the seat wall)", size=6.8, color=GRN)
    for ya_, yb_, top_ in G.side_layout()[1]:
        ax.add_patch(Rectangle((G.SIDE_PATH[0], ya_), G.SIDE_PATH[1] - G.SIDE_PATH[0], yb_ - ya_, fc="white", ec=GRN, lw=0.8, zorder=7))
    ax.add_patch(Rectangle((S.W, S.METER_Y - 15), 36, 30, fc="none", ec=INK, lw=0.9, ls=(0, (2, 2)), zorder=8))
    ax.add_patch(Rectangle((S.W - 3, S.METER_Y - 8), 6, 16, fc=INK, ec=INK, zorder=9))
    label(ax, S.W + 40, S.METER_Y + 8, "METER-MAIN 36\" x 30\" WORKING SPACE (4' landing)", size=6, ha="left")
    label(ax, S.W + 22, 470, "⑤ SIDE YARD: 4' landing, 2 × 3 steps, walks ≤ 2%", size=7, color=GRN, weight="bold", rotation=90)
    ax.plot([G.SIDE_SWALE, G.SIDE_SWALE], [S.N + 30, S.S + 20], color=GRN, lw=1.3, ls=(0, (8, 3, 2, 3)), zorder=6)
    label(ax, G.SIDE_SWALE + 12, 560, "gravel swale beside the walk", size=6, color=GRN, rotation=90)
    ax.plot([S.W, S.WEST_GATE[0]], [S.N, S.N], color="#777", lw=4, zorder=8, solid_capstyle="butt")   # curb under the fence
    label(ax, S.W + 6, S.N - 16, "CONCRETE CURB under the fence, house to gate (retains up to about 2')", size=6, ha="left")
    ax.plot([S.W, L1], [S.N, S.N], color="#333", lw=2, zorder=6)
    label(ax, S.W + 70, S.N + 14, "FENCE, GATE", size=6.5)
    # the civil set's lot-line walls, not built
    ax.plot([S.E, L1 - 3], [LD - 3, LD - 3], color=RED, lw=3, ls=(0, (4, 3)), zorder=8)
    ax.plot([L1 - 3, L1 - 3], [0, LD - 3], color=RED, lw=3, ls=(0, (4, 3)), zorder=8)
    label(ax, 640, LD + 18, "C-3's 12\" CONCRETE CHANNEL ALONG THE WEST AND REAR LINES (and its catch basin): NOT NEEDED", size=8, color=RED, weight="bold")
    # spot grades: C-3 vs proposed
    for x, y in SPOTS:
        c, p = civ(x, y, z), G.fg(x, y)
        ax.plot([x], [y], marker="x", color=INK, ms=5, zorder=9)
        ax.text(x, y - 7, f"C-3 {c:.1f}\nnew {p:.1f}  ({p - c:+.1f}')", fontsize=6.5, ha="center", va="top", color=INK,
                zorder=9, path_effects=GP.HALO)
    return ax


def section(fig, z, left, bottom, w, h, pts, title, lo, hi, notes=()):
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    (ax0, ay0), (ax1, ay1) = pts
    n = 300
    xs, ys = np.linspace(ax0, ax1, n), np.linspace(ay0, ay1, n)
    st = np.hypot(xs - ax0, ys - ay0) / 12
    inside = np.array([S.E < x < S.W and S.N < y < S.S for x, y in zip(xs, ys)])
    ex = np.array([z(x, y) for x, y in zip(xs, ys)])
    cv = np.array([civ(x, y, z) for x, y in zip(xs, ys)])
    pr = np.array([G.fg(x, y) for x, y in zip(xs, ys)])
    cv[inside] = np.nan; pr[inside] = np.nan
    ax.plot(st, ex, color=EARTH, lw=1.0, ls="--", label="existing grade (survey)")
    ax.plot(st, cv, color=RED, lw=1.8, ls=(0, (5, 3)), label="civil set, latest C-3 (approx.)")
    ax.plot(st, pr, color=GRN, lw=2.2, label="proposed")
    if inside.any():
        s0, s1 = st[inside][0], st[inside][-1]
        ax.add_patch(Rectangle((s0, FFE - 0.67), s1 - s0, 0.67, fc="#bbb", ec=INK, lw=0.8))
        ax.text((s0 + s1) / 2, FFE + 0.25, f"HOUSE  floor {FFE:.2f}", fontsize=8, ha="center", weight="bold")
    for s, v, t in notes:
        ax.annotate(t, (s, v), (s, v + (hi - lo) * 0.16), fontsize=7.5, ha="center", color=GRN, weight="bold",
                    arrowprops=dict(arrowstyle="-", color=GRN, lw=0.6), path_effects=GP.HALO)
    ax.set_xlim(st[0], st[-1]); ax.set_ylim(lo, hi)
    ax.set_title(title, fontsize=10, weight="bold", loc="left")
    ax.set_xlabel("feet along the line", fontsize=8); ax.tick_params(labelsize=7.5)
    ax.grid(True, color="#ddd", lw=0.5); ax.legend(fontsize=7.5, loc="lower left", framealpha=0.95)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return ax


def detail(fig, left, bottom, w, h):
    """Detail C: the terrace wall, dry-stacked reclaimed concrete (typical; not to scale)."""
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(-2.2, 3.4); ax.set_ylim(-1.0, 3.0); ax.set_aspect("equal"); ax.axis("off")
    lo, up = 0.0, 1.7
    ax.fill([-2.2, 0, 0, -2.2], [lo - 1.0, lo - 1.0, lo, lo], color="#e8dcc6")             # lower terrace soil
    ax.fill([1.2, 3.4, 3.4, 1.2], [lo - 1.0, lo - 1.0, up, up], color="#e8dcc6")            # upper terrace soil
    ax.plot([-2.2, 0], [lo, lo], color=EARTH, lw=1.4); ax.plot([1.3, 3.4], [up, up], color=EARTH, lw=1.4)
    ax.fill([-0.15, 1.45, 1.45, -0.15], [lo - 0.6, lo - 0.6, lo - 0.1, lo - 0.1], color="#cfcfcf", hatch="..", ec=INK, lw=0.6)
    y, xb, xf = lo - 0.1, 1.25, 0.0                                                        # courses, battered
    for k in range(5):
        hgt = 0.38
        ax.add_patch(Rectangle((xf + 0.08 * k, y), xb - xf - 0.12 * k, hgt, fc="#bdbdbd", ec=INK, lw=0.7))
        y += hgt
    ax.add_patch(Rectangle((0.3, y), 1.0, 0.18, fc="#9e9e9e", ec=INK, lw=0.8))             # cap: the seat
    ax.fill([1.25, 1.75, 1.75, 1.6], [lo - 0.1, lo - 0.1, up, up], color="#d6d6d6", hatch="oo", ec=INK, lw=0.5)
    ax.plot([1.75, 1.75], [lo - 0.1, up], color=GRN, lw=1.2, ls=(0, (4, 2)))
    t = lambda x, y_, s, **k: ax.text(x, y_, s, **{"fontsize": 6.6, **k})              # noqa: E731
    t(0.8, 2.25, "CAP: flattest, thickest pieces (old driveway slab)\nor a cast cap; seat about 18-22\"", ha="center")
    t(-2.1, 0.9, "LOWER\nTERRACE", color=EARTH); t(2.2, 1.9, "UPPER TERRACE", color=EARTH)
    t(-2.1, -0.55, "6\" compacted gravel base;\nlargest pieces first,\npartly buried", va="center")
    t(1.9, 0.5, "12\" drain gravel,\nfilter fabric against\nthe soil (dashed)", va="center")
    t(-2.1, 2.7, "C.  TERRACE WALL (typical, not to scale)", weight="bold", fontsize=8)
    t(-2.1, -0.95, "Dry-stacked reclaimed concrete, battered about 1\" per foot, joints staggered, pieces\n"
      "tilted into the slope; about 1'-6\" wide at the base. Exposed height 2' max, under 4' from\n"
      "the base, no surcharge: a landscape wall. Steps the same, even 6-7\" risers.", fontsize=6.2, va="top")


def notes(fig, q):
    X = 23.6
    tx = lambda y, s, **k: fig.text(X / W_IN, y / H_IN, s, va="top", **{"fontsize": 8.6, **k})   # noqa: E731
    tx(23.2, "KEPT AS THE CIVIL SET (C-3)", fontsize=11, weight="bold")
    tx(22.85,
       "Floor 1435.50 and the house pad; the front yard, entry court, driveway,\n"
       "carport slab and channel drain; the courtyard (about 1435.0) and the\n"
       "east-line wall; the parkway at existing grade.")
    tx(21.8, "CHANGES (orange tint): the rear and west yards stay near natural grade", fontsize=11, weight="bold")
    tx(21.45,
       "The latest C-3 already leaves the side and rear yards near natural grade,\n"
       "with no lot-line walls, sloping 12-13% (rear) and 22-27% (west side) to a\n"
       "12\" concrete channel along the lot lines. This proposal reshapes them:\n"
       "① COURTYARD EDGE: a concrete or CMU retaining wall about 2', in line with the\n"
       "   house's east face from its rear corner to the rear line (replacing the\n"
       "   existing wall there, about 1' east of that line), three steps down.\n"
       "② REAR YARD: two terraces, each 2.5% west and 2% from the house to a low\n"
       f"   line about 9½' off it: upper {G.TER_1:.1f} to {G.terrace(G.TER_X - 7):.1f}, lower {G.TER_2:.1f} to {G.terrace(G.SUMP[0]):.1f}.\n"
       "③ TERRACE WALL about 22\" between them, on the lounge | bedroom-wing line:\n"
       "   dry-stacked reclaimed concrete from the site's demolished paving, a\n"
       "   landscape wall under 4' with no surcharge (detail C); three steps, the\n"
       "   same material; it stops 3' short of the rear fence, planted around its end.\n"
       "④ NO PROPERTY-LINE WALLS: planted edges about 2' wide (3' by the seat wall)\n"
       "   inside the rear and west lines meet the natural ground (about 1' or less).\n"
       "⑤ WEST SIDE YARD: a 4' landing inside the gate (about 1433.0, 1.5%: the\n"
       "   meter-main's working space and the gate's swing on it), then two flights\n"
       "   of three reclaimed-concrete steps (6\" risers; no handrail under 4 risers),\n"
       "   each with 3' landings, walks of about 1-2% between, down to the rear yard.\n"
       "⑥ FOUNDATION: the floor stands 3' to 6' above the rear and west yards, so\n"
       "   the foundation there is a raised floor over a sealed crawlspace (west of\n"
       "   the lounge | bedroom-wing line) or a slab on fill behind retaining stem\n"
       "   walls: structural and geotechnical engineers' call.")
    tx(15.9, "DRAINAGE: BY THE CIVIL ENGINEER", fontsize=11, weight="bold")
    tx(15.55,
       "Keep C-3's rear pipe (about 9'-6\" off the house) and its sump at the rear\n"
       "west corner, pumped to the pop-up emitter. The terraces' low line sits on\n"
       "that pipe: add area drains on it, one on each terrace and one at the foot\n"
       "of the terrace wall. The terraces fall 2% away from the house to it (CRC\n"
       "R401.3: drains within 10' where 5% doesn't fit); hard surfaces within 10'\n"
       "at 2% or more. The west side yard drains down its walk into the lower\n"
       "terrace: 5% from the house, the walk 2% across, to a gravel swale along its\n"
       "west edge. With nothing draining toward the lot lines, the 12\" concrete\n"
       "channel and catch basin along the west and rear lines can go. The yards\n"
       "are lower than C-3's, so the sump sits lower and the pump lifts farther.\n"
       "Downspouts: tight-lined to the rear pipe (short laterals, a cleanout and an\n"
       "overflow at each), unless the soils report or County LID rules say otherwise.")
    tot_slab, tot_split = q["fill"] + q["slab"], q["fill"] + q["split"]
    tx(12.4, "COMPARISON (approximate)", fontsize=11, weight="bold")
    rows = [("", "Latest C-3/C-4", "Proposed"),
            ("Fill under the house", "≈ 191 CY", f"≈ {q['slab']:.0f} CY slab  /  ≈ {q['split']:.0f} CY split"),
            ("Fill outside the house", "≈ 93 CY (cut ≈ 19)", f"≈ {q['fill']:.0f} CY  (cut ≈ {q['cut']:.0f} CY)"),
            ("Total fill", "≈ 284 CY", f"≈ {tot_slab:.0f} CY slab  /  ≈ {tot_split:.0f} CY split"),
            ("Rear yard", "12-13% to the rear line", "two terraces at 2.5%, 2% to drains"),
            ("West side yard", "22-27% to the west line", "landing, 2 x 3 steps, walks 1-2%"),
            ("At the lot lines", "12\" concrete channel", "planted edges; no channel"),
            ("Site walls", "east line; courtyard edge", "same; terrace wall ≈ 22\" (reclaimed)"),
            ("Floor above the yards", "6\" front; 2.5-5' rear/west", "6\" front; 2.5-5' rear/west")]
    y = 12.0
    for i, (a, b, c) in enumerate(rows):
        w = "bold" if i == 0 else "normal"
        fig.text(X / W_IN, y / H_IN, a, fontsize=8.3, va="top", weight=w)
        fig.text((X + 3.1) / W_IN, y / H_IN, b, fontsize=8.3, va="top", weight=w, color=RED)
        fig.text((X + 5.2) / W_IN, y / H_IN, c, fontsize=8.3, va="top", weight=w, color=GRN)
        y -= 0.29
    tx(9.2, "LEGEND", fontsize=10, weight="bold")
    tx(8.85,
       "Green solid: proposed finished contour, 6\" (1' labelled)\n"
       "Tan dashed: existing 1' contour (survey)\n"
       "Gray tint: as C-3        Orange tint: changed\n"
       "x  spot grade: latest C-3 (approx.) / proposed (difference)\n"
       "Red dashed: C-3's concrete channel, not needed\n"
       "Orange dashed: foundation option line")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    _, z, _ = P.survey()
    q = GD.quantities(z)
    fig = GD.sheet("GC-1", "GRADING CHANGES\nFROM THE CIVIL SET")
    fig.text(0.9 / W_IN, 23.2 / H_IN, "GRADING CHANGES FROM THE CIVIL SET (latest C-3/C-4, 12\" channel version)   3/16\" = 1'-0\"   (street at the bottom; plan north is down)",
             fontsize=10, weight="bold", va="top")
    plan(fig, z)
    notes(fig, q)
    xs = 1000.0
    section(fig, z, 1.3, 0.9, 14.4, 5.4, [(xs, EP), (xs, LD)],
            f"A.  SECTION through the bedroom wing (street on the left): front as C-3; the rear yard near natural grade",
            1427.0, 1437.5, [((S.S + 48 - EP) / 12, G.fg(xs, S.S + 48), "lower terrace"),
                             ((LD - EP) / 12 - 1, G.fg(xs, LD - 12), "planted edge")])
    ys = G.RS_Y
    section(fig, z, 17.2, 0.9, 9.6, 5.4, [(L0, ys), (L1, ys)],
            "B.  REAR YARD along the low line, east to west",
            1427.0, 1437.5, [((S.E + 6 - L0) / 12, G.fg(S.E + 6, ys), "retaining wall"),
                             ((G.TER_X + 8 - L0) / 12, G.fg(G.TER_X + 8, ys), "terrace wall")])
    detail(fig, 27.6, 0.9, 4.9, 5.4)
    Z.save_png(fig, OUT / "grading-changes.png", dpi=110)
    fig.savefig(OUT / "grading-changes.pdf")
    plt.close(fig)
    print("  ", OUT / "grading-changes.pdf", {k: round(v) for k, v in q.items()})


if __name__ == "__main__":
    main()
