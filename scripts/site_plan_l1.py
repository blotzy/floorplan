# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "numpy"]
# ///
"""L-1: the owner's final site / landscape plan, for the civil engineer to design the grading and drainage to.

Decisions only (no alternatives, no comparisons): every surface, wall, step and fence; target finished
elevations at the key places (scripts/site_grade.py); and the limits the grading and drainage must keep.

Writes renders/civil/site-landscape-plan.pdf (+ .png).

    uv run scripts/site_plan_l1.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon as MPoly, Rectangle  # noqa: E402

import grading_changes as GC  # noqa: E402
import grading_drainage as GD  # noqa: E402
import grading_proposal as GP  # noqa: E402
import make_3d as M  # noqa: E402
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402
import site_grade as G  # noqa: E402
import zoning_set as Z  # noqa: E402

OUT = GD.OUT
W_IN, H_IN, INK, RED = P.W_IN, P.H_IN, P.INK, P.RED
GRN, BLUE = GD.GRN, GD.BLUE
L0, L1, LD, EP = GD.L0, GD.L1, GD.LD, GD.EP
CX0, CY0, CX1, CY1 = S.CARPORT
FFE = G.FFE
label = GP.label

# surfaces: (face colour, hatch, legend text)
SURF = {
    "pavers":  ("#d7c4ae", "..", "Pavers (permeable where possible)"),
    "lawn":    ("#b9dca0", "", "Lawn, irrigated and mowed"),
    "ground":  ("#d9e8b8", "", "Low groundcover / planting, irrigated (per FM-1)"),
    "gravel":  ("#e3dcd5", "oo", "Gravel: under the gutterless front eave (takes the drip line)"),
    "dg":      ("#f3e2c2", "", "Decomposed granite (DG), stabilized: terraces, side yard, landing"),
    "concrete": ("#c8c8c8", "", "Concrete (driveway, carport slab, entry court)"),
    "swale":   ("#cfc9c2", "xx", "Gravel swale (side yard)"),
}


def site_items():
    """L-1's site, as data shared by the sheet and the plan DXF: a list of dicts, each with a "t" (type):
    surf (kind, pts, z), wall (pts, fc), step (pts, fc), fence / gate (a, b), tree (c, r, new), label (x, y, s,
    size, k: matplotlib text options) and spot (x, y, el, left: the target finished elevations)."""
    E, W, N, Sy = S.E, S.W, S.N, S.S
    out = []
    rect = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]   # noqa: E731

    def surf(kind, x0, y0, x1, y1, z=1):
        out.append({"t": "surf", "kind": kind, "pts": rect(x0, y0, x1, y1), "z": z})

    def lab(x, y, s, size=8, **k):
        out.append({"t": "label", "x": x, "y": y, "s": s, "size": size, "k": k})

    def piece(t, x0, y0, x1, y1, fc):
        out.append({"t": t, "pts": rect(x0, y0, x1, y1), "fc": fc})

    fy = CY1 + 3                                                       # the carport-side fence of the courtyard
    # front (as the civil set): planting per FM-1, the entry court, driveway and carport
    surf("ground", L0, 0, L1, N)
    out.append({"t": "surf", "kind": "concrete", "pts": [tuple(p) for p in S.driveway_outline()], "z": 2})
    surf("concrete", CX0, CY0, CX1, CY1, 2)
    surf("ground", L0, 0, CX0, fy, 1)                                  # the east strip beside the carport (as C-3)
    surf("dg", CX0 - 60, 258, CX0, fy, 2)                              # 5' noncombustible zone beside the carport (DG),
    surf("pavers", L0 + 6, CY0 - 60, CX0, 258, 3)                      # and the apron across to the bin enclosure
    py_ = S.PORCH_Y
    surf("concrete", E, min(py_, N), S.PORCH_X, max(py_, N), 5)        # the porch
    surf("concrete", L0 + 6, 262, L0 + 54, 382, 3)                     # the bin pad beside the carport
    lab(L0 + 30, 322, "BINS", size=6.5, rotation=90)
    e0, e1, e2, e3 = S.ENTRY_COURT
    surf("concrete", e0, e1, e2, e3, 3)
    surf("gravel", E, N - 60, W, N, 2)                                 # the street wall's 5' strip
    # courtyard
    surf("ground", L0, fy, E, LD)
    surf("pavers", L0 + 6, fy + 1, E, fy + 61, 2)
    surf("pavers", S.LAWN[2], fy + 61, E, LD, 2)                       # patio: house wall out to the lawn (0-5' zone)
    surf("lawn", *S.LAWN, 2)
    # rear terraces
    surf("dg", E + 8, Sy, L1, LD)                                      # terraces: DG now, owner's planting later
    surf("ground", E + 8, LD - 36, L1, LD, 2)                          # planting bed along the rear fence, drip
    lab(1000, LD - 18, "3' PLANTING BED along the rear and west fences, drip irrigation (FM-1 G1 groundcover, low shrubs)",
        size=6.5, color=GRN)
    # west side yard
    surf("ground", G.SIDE_SWALE + 6, N + 48, L1, LD, 2)                # planting bed along the west fence, joining
                                                                        # the rear fence's bed at the corner
    surf("dg", W, N + 48, G.SIDE_PATH[0], Sy + 60, 3)                  # DG from the house wall to the walk
    surf("dg", W, N, L1, N + 48, 3)                                    # the gate landing
    surf("dg", G.SIDE_PATH[0], N + 48, G.SIDE_PATH[1], Sy + 60, 3)     # the walk
    surf("swale", G.SIDE_SWALE - 6, N + 48, G.SIDE_SWALE + 6, Sy + 60, 4)
    lab(700, 140, "FRONT YARD, ENTRY COURT, DRIVEWAY AND CARPORT AS THE CIVIL SET (C-3);\nplanting per the fuel modification plan (FM-1)", size=8)
    lab((CX0 + CX1) / 2, 400, "CARPORT SLAB", size=8)
    lab((CX0 + CX1) / 2, 60, "DRIVEWAY", size=8)
    lab(650, -40, "PARKWAY: existing grade", size=7, color=GRN)
    # walls, steps, fences
    piece("wall", L0, GP.CY0, L0 + GP.EWALL, LD, "#555")
    lab(L0 + 22, 560, "EXIST. EAST-LINE WALL (as C-3)", size=6.5, rotation=90)
    piece("wall", E, Sy, E + 8, LD, "#777")                            # W1, the courtyard retaining wall
    for k in range(3):
        piece("step", E + 8 + 11 * k, GP.STEP_Y[0], E + 19 + 11 * k, GP.STEP_Y[1], "white")
    lab(E + 50, GP.STEP_Y[1] + 14, "W1 + 3 STEPS", size=7, weight="bold", ha="left")
    for ya, yb in ((Sy, G.TER_STEPS[0]), (G.TER_STEPS[1], G.WALL_END)):
        if yb - ya > 1:
            piece("wall", G.TER_X - 6, ya, G.TER_X + 6, yb, "#a1887f")  # W2, the terrace wall
    for k in range(3):
        piece("step", G.TER_X - 6 + 12 * k, G.TER_STEPS[0], G.TER_X + 6 + 12 * k, G.TER_STEPS[1], "#d7ccc8")
    lab(G.TER_X + 50, G.TER_STEPS[1] + 14, "W2 + 3 STEPS", size=7, weight="bold", ha="left")
    flights = G.side_layout()[1]
    for ya_, yb_, _ in flights:
        piece("step", G.SIDE_PATH[0], ya_, G.SIDE_PATH[1], yb_, "#d7ccc8")
    lab(G.SIDE_PATH[1] + 12, (flights[0][0] + flights[2][1]) / 2, "ST1: 3 risers", size=6.5, ha="left")
    lab(G.SIDE_PATH[1] + 12, (flights[3][0] + flights[5][1]) / 2, "ST2: 3 risers", size=6.5, ha="left")
    piece("wall", W, N - 4, S.WEST_GATE[0], N + 4, "#777")             # W3, the curb
    lab(S.WEST_GATE[0] + 4, N - 22, "◄ W3 curb", size=6.5, ha="left", weight="bold")
    out += [{"t": "fence", "a": (W, N), "b": (S.WEST_GATE[0], N)}, {"t": "fence", "a": (S.WEST_GATE[1], N), "b": (L1, N)},
            {"t": "gate", "a": (S.WEST_GATE[0], N), "b": (S.WEST_GATE[1], N)}]
    lab((S.WEST_GATE[0] + S.WEST_GATE[1]) / 2, N + 14, "4' GATE", size=6.5)
    gx = E - S.GATE_L
    out += [{"t": "fence", "a": (L0, fy), "b": (gx, fy)}, {"t": "gate", "a": (gx, fy), "b": (E, fy)}]
    lab((gx + E) / 2, fy - 12, "14' GATE (carport to courtyard)", size=6.5)
    lab(520, LD + 4, "existing lot-line fences to remain, at natural grade", size=6.5, va="bottom")
    # trees
    for tx, ty in S.EXIST_TREES:
        out.append({"t": "tree", "c": (tx, ty), "r": 5, "new": False})
    for (tx, ty), nm in ((S.PRIVACY_TREE, "TOYON (new)"), (S.FRONT_TREE, "WESTERN REDBUD (new)")):
        out.append({"t": "tree", "c": (tx, ty), "r": 26, "new": True})
        lab(tx, ty - 34, nm, size=6.5, color="#2e7d32")
    # area labels
    lab(110, 690, "COURTYARD\nlawn, pavers", size=8, weight="bold")
    lab((E + G.TER_X) / 2, 690, "UPPER TERRACE\nDG", size=8, weight="bold")
    lab((G.TER_X + L1) / 2, 690, "LOWER TERRACE\nDG", size=8, weight="bold")
    lab(W + 22, 470, "SIDE YARD: DG walk, gravel swale", size=7, rotation=90, weight="bold")
    # target finished elevations
    for text, x, y, h, k, col in M.spot_elevations():
        name, el = text.rsplit(" ", 1)
        if name in ("FLOOR", "driveway at PL", "front yard at PL", "front yard at house", "entry court", "carport", "carport drain", "bin pad"):
            continue
        out.append({"t": "spot", "x": x, "y": y, "el": el, "name": name, "left": name.startswith("upper terrace at")})
    return out


def plan(fig, z):
    x0, y0, x1, y1 = L0 - 40, EP - 32, L1 + 50, LD + 8
    ax = P.scaled_axes(fig, 0.75, 7.55, x0, y0, x1, y1, scale=3 / 16)
    fence = dict(color="#333", lw=2.0, zorder=9)
    for it in site_items():
        t = it["t"]
        if t == "surf":
            fc, h, _ = SURF[it["kind"]]
            ax.add_patch(MPoly(it["pts"], closed=True, fc=fc, ec="#888" if it["kind"] != "lawn" else "#6a9a50",
                               lw=0.4, hatch=h or None, zorder=it["z"]))
        elif t in ("wall", "step"):
            ax.add_patch(MPoly(it["pts"], closed=True, fc=it["fc"], ec=INK, lw=0.5 if it["fc"] == "#555" else 0.6,
                               zorder=7 if t == "wall" and it["fc"] != "#777" or t == "wall" and it["pts"][0][1] > S.N else 8))
        elif t == "fence":
            ax.plot(*zip(it["a"], it["b"]), **fence)
        elif t == "gate":
            ax.plot(*zip(it["a"], it["b"]), color="#333", lw=0.8, ls=":", zorder=9)
        elif t == "tree":
            ax.add_patch(Circle(it["c"], 26, fill=False, ec="#2e7d32", lw=1.0, zorder=9) if it["new"]
                         else Circle(it["c"], 5, fc="#2e7d32", ec="none", zorder=9))
        elif t == "label":
            label(ax, it["x"], it["y"], it["s"], size=it["size"], **it["k"])
        elif t == "spot":
            left = it["left"]
            ax.plot([it["x"]], [it["y"]], marker="x", color=BLUE, ms=5, zorder=10)
            ax.text(it["x"] - 6 if left else it["x"] + 6, it["y"] + 4, it["el"], fontsize=7, color=BLUE, weight="bold",
                    zorder=10, ha="right" if left else "left", path_effects=GP.HALO)
    # lot, street, house (the DXF has its own)
    ax.add_patch(Rectangle((L0, 0), L1 - L0, LD, fill=False, ec=INK, lw=1.6, ls="-.", zorder=8))
    ax.plot([x0, x1], [EP, EP], color=INK, lw=0.9)
    label(ax, 700, EP - 22, "LAUREL DRIVE   (edge of pavement; no curb)", size=10, weight="bold")
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc="#f4ecd6", ec=INK, lw=1.8, zorder=6))
    label(ax, (S.E + S.W) / 2, 430, f"HOUSE   FF {FFE:.2f}\nslab on grade on engineered fill;\nretaining stem walls where the floor\n"
          "stands 3' to 6' above the rear and west yards", size=9, weight="bold")
    return ax


def wall_rows():
    """L-1's walls, steps and fences table: (mark, line 1, line 2)."""
    return [("W1", "Courtyard retaining wall: concrete or CMU, in line with the house's east face,",
             f"house corner to the rear line; top about {GP.TERRACE + 2 / 12:.1f}, about 2' exposed. Civil/structural."),
            ("W2", "Terrace wall: reclaimed concrete (the site's old paving), dry-stacked;",
             f"top about {G.ter_wall_top(G.RS_Y):.1f}, about 22\" exposed; stops 3' short of the rear fence."),
            ("W3", f"Curb under the west fence, house to gate: concrete, level top {G.curb_top():.1f},",
             "about 2' above the landing; the fence on it about 4', its top level with the rest."),
            ("STEPS", "Courtyard (W1) and terrace (W2): 3 risers each, 3' wide, in line, 3'-6\" off the house.",
             "Side yard: two flights of 3 risers (6\"), 14\" treads, 3' landings; reclaimed concrete."),
            ("FENCES", "6' fence + 4' gate across the west side yard; 14' gate carport to courtyard;",
             "lot-line fences at natural grade.")]


LIMITS = ("1. Target elevations (blue) are approximate; adjust as the drainage needs, within these limits.\n"
          "2. No walking surface steeper than 5% (walks, landings, terraces, courtyard).\n"
          "3. Ground and hard surfaces fall away from the house: hard surfaces 2% min. within 10';\n"
          "   drains or swales within 10' where 5% doesn't fit (CRC R401.3).\n"
          "4. No walls or channels at the property lines; the grading meets the existing ground there\n"
          "   (2:1 max; steeper bits armored with the reclaimed concrete). Walls only as W1-W3 above\n"
          "   and the existing east-line wall.\n"
          "5. Courtyard: one plane (no dished drains in the paving), drain at its low corner.\n"
          "6. Rear terraces: two, about 2.5% west, with W2 between; drains where needed (the rear\n"
          "   pipe and sump of the latest C-3 can stay).\n"
          "7. West side yard: level-ish 4' landing at the gate (2%; the meter-main's 36\" working\n"
          "   space), the two flights of steps, walks 1-2%; water beside the walk, not on it.\n"
          "8. Gutters at the rear eave and the carport's east edge; the front eave is gutterless (gravel\n"
          "   below). Downspout number, locations and discharge per civil (locations shown approximate).\n"
          "9. Front yard, driveway, carport, east strip and front drainage: as the latest C-3.")


def notes(fig):
    X = 23.6
    tx = lambda y, s, **k: fig.text(X / W_IN, y / H_IN, s, va="top", **{"fontsize": 8.6, **k})   # noqa: E731
    tx(23.2, "SURFACES", fontsize=11, weight="bold")
    y = 22.85
    for k, (fc, h, txt) in SURF.items():
        fig.add_artist(Rectangle((X / W_IN, (y - 0.22) / H_IN), 0.45 / W_IN, 0.22 / H_IN, transform=fig.transFigure,
                                 fc=fc, ec="#888", lw=0.5, hatch=h or None))
        fig.text((X + 0.6) / W_IN, y / H_IN, txt, fontsize=8.4, va="top")
        y -= 0.3
    y -= 0.25
    tx(y, "WALLS, STEPS, FENCES", fontsize=11, weight="bold"); y -= 0.35
    for a, b, c in wall_rows():
        fig.text(X / W_IN, y / H_IN, a, fontsize=8.4, va="top", weight="bold")
        fig.text((X + 0.85) / W_IN, y / H_IN, b + "\n" + c, fontsize=8.2, va="top")
        y -= 0.55
    y -= 0.15
    tx(y, "LIMITS FOR THE GRADING AND DRAINAGE (civil to design within these)", fontsize=11, weight="bold"); y -= 0.35
    tx(y, LIMITS, fontsize=8.3)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    _, z, _ = P.survey()
    fig = GD.sheet("L-1", "SITE /\nLANDSCAPE PLAN",
                   note="OWNER'S FINAL\nSITE / LANDSCAPE PLAN\nfor the civil engineer\nto design the grading\nand drainage to.\n"
                        "Target elevations are\napproximate.")
    fig.text(0.9 / W_IN, 23.2 / H_IN, "SITE / LANDSCAPE PLAN   3/16\" = 1'-0\"   (street at the bottom; plan north is down)",
             fontsize=10, weight="bold", va="top")
    plan(fig, z)
    notes(fig)
    Z.save_png(fig, OUT / "site-landscape-plan.png", dpi=110)
    fig.savefig(OUT / "site-landscape-plan.pdf")
    plt.close(fig)
    print("  ", OUT / "site-landscape-plan.pdf")


if __name__ == "__main__":
    main()
