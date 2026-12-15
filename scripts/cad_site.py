# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "numpy"]
# ///
"""The site, grading and survey layers of the plan DXF (220-laurel-plan.dxf), added by schematic.py's main():

  L-SITE-PAVR / -CONC / -DG / -GRVL / -SWAL, L-PLNT-TURF / -BEDS   the surfaces of L-1, as closed outlines that
                    don't overlap, with their hatches on L-SITE-PATT
  L-WALL, L-SITE-STEP, L-SITE-FENC, L-PLNT                           walls W1-W3 and the east-line wall, steps,
                    fences and gates, trees
  L-ANNO-TEXT, L-ANNO-NOTE                                           L-1's labels; its legend, walls table and limits
  C-TOPO-SPOT       target finished elevations (L-1), a POINT at each elevation
  C-TOPO-MAJR-N / -MINR-N   the owner's proposed finished grade, 1' and 6" contours (scripts/site_grade.py)
  C-TOPO-MAJR-E     existing grade, 1' contours (the survey's surface)
  V-SURV-*          the topographic survey's existing conditions and spot elevations (scripts/survey_overlay.py)

Contours, their labels and the spot POINTs carry their elevation as Z (feet x 12); everything else is at Z = 0.
Also writes 220-laurel-plan-survey-ft.dxf/.dwg: the same file in feet on the survey's coordinates and datum, for
the civil engineer's base (gitignored: sent directly, never committed).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from ezdxf.enums import TextEntityAlignment  # noqa: E402
from shapely.geometry import Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import schematic as S  # noqa: E402

SURVEY_DIR = S.ROOT / "private" / "survey"
CIVIL = S.ROOT / "220-laurel-plan-survey-ft.dxf"         # gitignored: carries the survey's coordinates

# name -> (ACI colour, plot weight, linetype, description)
LAYERS = {
    "L-SITE-PAVR": (32, 18, None, "Pavers"),
    "L-SITE-CONC": (8, 25, None, "Concrete: driveway, carport slab, porch, entry court, bin pad"),
    "L-SITE-DG": (42, 18, None, "Decomposed granite (DG), stabilized"),
    "L-SITE-GRVL": (252, 18, None, "Gravel under the gutterless front eave"),
    "L-SITE-SWAL": (251, 18, None, "Gravel swale (side yard)"),
    "L-PLNT-TURF": (82, 18, None, "Lawn"),
    "L-PLNT-BEDS": (92, 18, None, "Groundcover / planting beds, drip irrigated (per FM-1)"),
    "L-SITE-PATT": (253, 5, None, "Surface hatches"),
    "L-WALL": (94, 35, None, "Site walls: W1 courtyard retaining wall, W2 terrace wall, W3 curb; existing east-line wall"),
    "L-SITE-STEP": (94, 25, None, "Site steps"),
    "L-SITE-FENC": (8, 35, None, "Fences; gates dashed"),
    "L-PLNT": (3, 18, None, "Trees"),
    "L-ANNO-TEXT": (7, 13, None, "Site labels"),
    "L-ANNO-NOTE": (7, 18, None, "Site plan notes: surfaces, walls, limits for the grading and drainage"),
    "L-PLNT-DEMO": (1, 25, None, "Existing trees to be removed"),
    "L-ANNO-SYMB": (7, 25, None, "North arrow"),
    "L-ANNO-DIMS": (1, 13, None, "Site dimensions: the lot, and the house to the property lines"),
    "C-UTIL-POC": (150, 25, None, "Utility points of connection and equipment (routing per civil / MEP)"),
    "C-STRM-DSPT": (5, 25, None, "Gutters and downspouts (approximate; number, locations and discharge per civil)"),
    "C-TOPO-SPOT": (5, 18, None, "Target finished elevations (ft), a point at each elevation"),
    "C-TOPO-MAJR-N": (3, 25, None, "Owner's proposed finished grade, 1' contours (civil to design)"),
    "C-TOPO-MINR-N": (83, 9, None, "Owner's proposed finished grade, 6\" contours"),
    "C-TOPO-MAJR-E": (33, 18, "DASHED", "Existing grade, 1' contours (survey surface)"),
}
SURF_LAYER = {"pavers": "L-SITE-PAVR", "concrete": "L-SITE-CONC", "dg": "L-SITE-DG", "gravel": "L-SITE-GRVL",
              "swale": "L-SITE-SWAL", "lawn": "L-PLNT-TURF", "ground": "L-PLNT-BEDS"}
HATCH = {"pavers": ("NET", 96.0, 0), "concrete": ("ANSI31", 64.0, 0), "dg": ("DOTS", 288.0, 0),   # simple,
         "gravel": ("ANSI37", 48.0, 0), "swale": ("ANSI37", 24.0, 0), "lawn": ("DASH", 64.0, 0),    # widely spaced
         "ground": ("SWAMP", 96.0, 0)}                                                              # patterns: quick to load
SITE_ONLY = [*LAYERS, "V-SURV-WALL", "V-SURV-MISC", "V-SURV-PAVE", "V-SURV-FENC", "V-SURV-LOT", "V-SURV-TREE",
             "V-SURV-UTIL", "V-SURV-ELEV", "V-SURV-TEXT"]


def available() -> bool:
    """The site layers need the topographic survey (kept privately)."""
    return any(SURVEY_DIR.glob("*.dxf"))


def _layers(doc):
    for name, (color, lw, lt, desc) in LAYERS.items():
        lay = doc.layers.get(name) if name in doc.layers else doc.layers.add(name)
        lay.dxf.color, lay.dxf.lineweight, lay.description = color, lw, desc
        if lt:
            lay.dxf.linetype = lt


def _text(msp, s, x, y, h, layer, rot=0.0, align=TextEntityAlignment.MIDDLE_CENTER, z=0.0):
    t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer, "style": "ARIAL"})
    t.set_placement((x, y, z), align=align)
    return t


def contours(f, levels, step=3.0, mask_house=True):
    """[(level, [(x, y), ...]), ...] over the lot and parkway. With mask_house, the house, site walls, steps and
    stairs are masked: the grade jumps at their faces, so the contours stop there instead of smearing across."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import make_3d as M
    from shapely.geometry import Point
    import site_plan_l1 as L1
    house = unary_union([Polygon(M.Z_FOOT()).buffer(1)] + [Polygon(it["pts"]).buffer(1) for it in L1.site_items()
                                                            if it["t"] in ("wall", "step")])
    xs = np.arange(S.LOT_X0, S.LOT_X0 + S.LOT_W + 0.1, step)
    ys = np.arange(S.EDGE_OF_PAVEMENT, S.LOT_D + 0.1, step)
    Z = np.array([[np.nan if mask_house and house.contains(Point(x, y)) else f(x, y) for x in xs] for y in ys])
    fig = plt.figure()
    cs = plt.contour(xs, ys, np.ma.masked_invalid(Z), levels=levels)
    out = [(float(lv), [tuple(map(float, p)) for p in seg]) for lv, segs in zip(cs.levels, cs.allsegs)
           for seg in segs if len(seg) >= 2]
    plt.close(fig)
    return out


def add_contours(msp, cons, layer, label=True, suffix=""):
    best = {}
    for lv, pts in cons:
        pl = msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
        pl.dxf.elevation = lv * 12
        L = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
        if label and L > 60 and (lv not in best or L > best[lv][0]):
            best[lv] = (L, pts)
    for lv, (L, pts) in best.items():
        i = len(pts) // 2
        (x0, y0), (x1, y1) = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        ang = float(np.degrees(np.arctan2(y1 - y0, x1 - x0)))
        ang = ang + 180 if ang > 90 else ang - 180 if ang < -90 else ang
        _text(msp, f"{lv:.0f}{suffix}", pts[i][0], pts[i][1], 6.0, layer, rot=ang, z=lv * 12)


def site(sh):
    """L-1's surfaces, walls, steps, fences, trees, labels and target elevations."""
    import site_grade as G
    import site_plan_l1 as L1
    import zoning_set as Z
    msp = sh.msp
    items = L1.site_items()
    solid = [Polygon(it["pts"]) for it in items if it["t"] in ("wall", "step")]
    covered = unary_union([Polygon(Z.FOOT), *solid])
    lot = box(S.LOT_X0, S.EDGE_OF_PAVEMENT, S.LOT_X0 + S.LOT_W, S.LOT_D)
    surfs = sorted((it for it in items if it["t"] == "surf"), key=lambda it: -it["z"])     # top first
    for it in surfs:
        shape = Polygon(it["pts"]).intersection(lot).difference(covered)
        covered = covered.union(shape)
        lay = SURF_LAYER[it["kind"]]
        pat, scale, ang = HATCH[it["kind"]]
        for g in getattr(shape, "geoms", [shape]):
            if g.geom_type != "Polygon" or g.area < 4:
                continue
            g = g.simplify(0.01)
            rings = [list(g.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in g.interiors]
            for r in rings:
                msp.add_lwpolyline(r, close=True, dxfattribs={"layer": lay})
            h = msp.add_hatch(dxfattribs={"layer": "L-SITE-PATT"})
            for k, r in enumerate(rings):
                h.paths.add_polyline_path(r, is_closed=True, flags=1 if k == 0 else 0)
            h.set_pattern_fill(pat, scale=scale, angle=ang)
    for it in items:
        t = it["t"]
        if t in ("wall", "step"):
            msp.add_lwpolyline(it["pts"], close=True, dxfattribs={"layer": "L-WALL" if t == "wall" else "L-SITE-STEP"})
        elif t == "fence":
            msp.add_line(it["a"], it["b"], dxfattribs={"layer": "L-SITE-FENC"})
        elif t == "gate":
            msp.add_line(it["a"], it["b"], dxfattribs={"layer": "L-SITE-FENC", "linetype": "DASHED"})
        elif t == "tree":
            msp.add_circle(it["c"], it["r"], dxfattribs={"layer": "L-PLNT"})
        elif t == "label":
            k, s = it["k"], it["s"].replace("◄ ", "")
            h = max(6.0, it["size"] * 0.85)
            lines = s.split("\n")
            rot = float(k.get("rotation", 0))
            align = {"left": TextEntityAlignment.MIDDLE_LEFT, "right": TextEntityAlignment.MIDDLE_RIGHT}.get(
                k.get("ha"), TextEntityAlignment.MIDDLE_CENTER)
            for i, ln in enumerate(lines):
                off = (i - (len(lines) - 1) / 2) * h * 1.5
                x, y = (it["x"] + off, it["y"]) if rot else (it["x"], it["y"] - off)
                _text(msp, ln.upper(), x, y + (h * 0.6 if k.get("va") == "bottom" else 0), h, "L-ANNO-TEXT", rot=rot,
                      align=align)
        elif t == "spot":
            x, y, el = it["x"], it["y"], float(it["el"])
            z = el * 12
            for a, b in (((x - 4, y - 4), (x + 4, y + 4)), ((x - 4, y + 4), (x + 4, y - 4))):
                msp.add_line((*a, z), (*b, z), dxfattribs={"layer": "C-TOPO-SPOT"})
            msp.add_point((x, y, z), dxfattribs={"layer": "C-TOPO-SPOT"})
            left = it["left"]
            _text(msp, f"{el:.1f}", x - 7 if left else x + 7, y + 5, 6.0, "C-TOPO-SPOT",
                  align=TextEntityAlignment.MIDDLE_RIGHT if left else TextEntityAlignment.MIDDLE_LEFT, z=z)
    _text(msp, f"HOUSE  FF {G.FFE:.2f}", (S.E + S.W) / 2, S.N + 40, 12.0, "L-ANNO-TEXT")
    _text(msp, "LAUREL DRIVE (EDGE OF PAVEMENT; NO CURB)", 700, S.EDGE_OF_PAVEMENT - 22, 10.0, "L-ANNO-TEXT")
    msp.add_line((S.LOT_X0 - 40, S.EDGE_OF_PAVEMENT), (S.LOT_X0 + S.LOT_W + 50, S.EDGE_OF_PAVEMENT),
                 dxfattribs={"layer": "L-SITE-CONC"})


def site_notes(sh, x, y):
    """L-1's legend, walls table and limits, as text in model space at (x, y) (top left)."""
    import site_plan_l1 as L1
    msp = sh.msp
    rows = ["SITE PLAN NOTES (SHEET L-1: THE OWNER'S FINAL SITE / LANDSCAPE PLAN, FOR THE CIVIL ENGINEER TO",
            "DESIGN THE GRADING AND DRAINAGE TO; TARGET ELEVATIONS ARE APPROXIMATE)", "", "SURFACES"]
    rows += [f"  {SURF_LAYER[k]:<13} {txt}" for k, (_, _, txt) in L1.SURF.items()]
    rows += ["", "WALLS, STEPS, FENCES"]
    for a, b, c in L1.wall_rows():
        rows += [f"  {a:<7} {b}", f"          {c}"]
    rows += ["", "LIMITS FOR THE GRADING AND DRAINAGE (CIVIL TO DESIGN WITHIN THESE)"]
    rows += ["  " + r for r in L1.LIMITS.replace("(blue)", "(layer C-TOPO-SPOT)").split("\n")]
    rows += ["", "CAD NOTES",
             "1. ONE MODEL, FULL SIZE, IN INCHES (1 UNIT = 1\"), ON LOCAL PLAN COORDINATES (NOT THE SURVEY'S). PLAN NORTH",
             "   (THE STREET, LAUREL DR) IS AT THE BOTTOM; TRUE NORTH IS ABOUT 22 DEG OFF, PER THE ARROW. TO ALIGN WITH",
             "   THE SURVEY BASE: SCALE BY 1/12 (FEET) AND MATCH THE PROPERTY CORNERS (SURVEY LINEWORK ON V-SURV-*).",
             "2. EACH LAYOUT IS A VIEWPORT INTO THIS MODEL WITH LAYERS FROZEN: FLOOR PLAN (1/4\"); SITE PLAN (1/8\", OVER",
             "   THE EXISTING CONTOURS); GRADING AND SURVEY (1/8\", REFERENCE); NOTES AND SCHEDULES. THAW LAYERS IN A",
             "   VIEWPORT TO SEE MORE.",
             "3. ELEVATIONS: CONTOURS, SPOT POINTS AND CONTOUR LABELS SIT AT THEIR ELEVATION AS Z (FT x 12), SO A SURFACE",
             "   CAN BE BUILT FROM THEM; EVERYTHING ELSE IS AT Z = 0. HOUSE FF 1435.50.",
             "4. LAYERS: AIA/NCS NAMES, EACH DESCRIBED IN THE LAYER PROPERTIES MANAGER. C-TOPO-MAJR-N / -MINR-N ARE THE",
             "   OWNER'S PROPOSED FINISHED GRADE (REFERENCE ONLY; GRADING PER CIVIL); C-TOPO-MAJR-E IS THE EXISTING GRADE",
             "   (SURVEY SURFACE); V-SURV-* IS THE SURVEY; C-STRM-DSPT AND C-UTIL-POC ARE APPROXIMATE."]
    for i, s in enumerate(rows):
        if s:
            _text(msp, s, x, y - 11 * i, 6.0 if i in (0, 1) else 5.0, "L-ANNO-NOTE", align=TextEntityAlignment.LEFT)


def grading(sh):
    """The owner's proposed finished grade and the existing grade, as contours."""
    import site_grade as G
    msp = sh.msp
    G.fg(0.0, 0.0)
    z = G._C["z"]
    fin = contours(G.fg, np.arange(1427.0, 1439.01, 0.5))
    add_contours(msp, [c for c in fin if c[0] % 1 == 0], "C-TOPO-MAJR-N")
    add_contours(msp, [c for c in fin if c[0] % 1 != 0], "C-TOPO-MINR-N", label=False)
    add_contours(msp, contours(lambda x, y: z(x, y), np.arange(1427.0, 1440.01, 1.0), mask_house=False),
                 "C-TOPO-MAJR-E", suffix=" EX")


def extras(sh):
    """What the civil engineer designs around: downspouts, existing trees to be removed, the utility points of
    connection and the outdoor unit, a north arrow, and the house's distances to the property lines."""
    import math
    import grading_drainage as GD
    import permit_set as P
    msp, doc = sh.msp, sh.doc
    L = TextEntityAlignment.MIDDLE_LEFT
    gx, gy0, gy1 = S.CARPORT_ROOF[0] + 3, S.CARPORT_ROOF[1], S.CARPORT_ROOF[3]     # the carport's east-edge gutter
    msp.add_line((gx, gy0), (gx, gy1), dxfattribs={"layer": "C-STRM-DSPT"})
    ds4 = (gx, gy1 - 6)                                                # its downspout at the back (south) corner
    for (x, y), nm in ((GD.DS1, "DS-1"), (GD.DS2, "DS-2"), (GD.DS3, "DS-3"), (ds4, "DS-4")):
        msp.add_circle((x, y), 3.0, dxfattribs={"layer": "C-STRM-DSPT"})
        _text(msp, nm, x, y + 10, 6.0, "C-STRM-DSPT")
    _text(msp, "CARPORT GUTTER", gx - 8, (gy0 + gy1) / 2 - 60, 6.0, "C-STRM-DSPT", rot=90)
    _text(msp, "GUTTERS: REAR EAVE AND CARPORT EAST EDGE; FRONT EAVE GUTTERLESS (GRAVEL BELOW). DOWNSPOUTS APPROX.:",
          (S.E + S.W) / 2, S.S + 70, 6.0, "C-STRM-DSPT")
    _text(msp, "NUMBER, LOCATIONS AND DISCHARGE PER CIVIL.", (S.E + S.W) / 2, S.S + 61, 6.0, "C-STRM-DSPT")
    for x, y, nm in S.REMOVED_TREES:
        msp.add_circle((x, y), 18.0, dxfattribs={"layer": "L-PLNT-DEMO"})
        for a, b in (((x - 13, y - 13), (x + 13, y + 13)), ((x - 13, y + 13), (x + 13, y - 13))):
            msp.add_line(a, b, dxfattribs={"layer": "L-PLNT-DEMO"})
        _text(msp, f"{nm}: REMOVE", x + 24, y, 6.0, "L-PLNT-DEMO", align=L)
    R = TextEntityAlignment.MIDDLE_RIGHT                               # their notes stacked in the front yard,
    nx = S.LOT_X0 + S.LOT_W - 12                                        # each with a leader to its point

    def note(lines, y, pt):
        for i, ln in enumerate(lines):
            _text(msp, ln, nx, y - 9 * i, 6.0, "C-UTIL-POC", align=R)
        msp.add_line(pt, (nx + 4, y + 6), dxfattribs={"layer": "C-UTIL-POC"})
    mx, my = S.W, S.METER_Y                                            # electric: the meter-main on the west wall
    msp.add_lwpolyline([(mx, my - 10), (mx + 6, my - 10), (mx + 6, my + 10), (mx, my + 10)], close=True,
                       dxfattribs={"layer": "C-UTIL-POC"})
    note(["PROPOSED METER-MAIN, 200A (WEST WALL);", "UNDERGROUND SERVICE TO SCE PER SCE"], 175, (mx + 6, my))
    wx, wy = S.W, S.N + 60                                             # water: enters at the northwest corner
    msp.add_circle((wx + 4, wy), 4.0, dxfattribs={"layer": "C-UTIL-POC"})
    note(["WATER SERVICE ENTRY (APPROX.), FROM THE EXIST. METER, 1\" MIN.;",
          "BACKFLOW PREVENTER AND FIRE SPRINKLER TEE AHEAD OF THE HOUSE",
          "SHUTOFF (PER WATER CO. AND SPRINKLER DESIGNER)"], 145, (wx + 8, wy))
    _, _, utils = P.survey()
    cx, cy = utils["SEWER CLEANOUT"]                                   # sewer: out the front wall toward the cleanout
    sx = min(max(cx, S.PORCH_X + 12), S.W - 12)
    msp.add_circle((sx, S.N - 4), 4.0, dxfattribs={"layer": "C-UTIL-POC"})
    for i, ln in enumerate(["BUILDING SEWER OUT (APPROX.), TO THE EXIST.", "CLEANOUT; LATERAL LOCATION OPEN (PER CIVIL)"]):
        _text(msp, ln, sx + 6, S.N - 72 - 9 * i, 6.0, "C-UTIL-POC", align=L)
    msp.add_line((sx, S.N - 8), (sx, S.N - 66), dxfattribs={"layer": "C-UTIL-POC"})
    _text(msp, "UTILITY ROUTING PER CIVIL / MEP. ALL-ELECTRIC: NO GAS SERVICE.", nx, 110, 6.0, "C-UTIL-POC", align=R)
    hx = sum(next(w[3:5] for w in S.WALLS if w[0] == "bath|storage")) / 2   # the heat pump's outdoor unit
    msp.add_lwpolyline([(hx - 21, S.S + 10), (hx + 21, S.S + 10), (hx + 21, S.S + 30), (hx - 21, S.S + 30)],
                       close=True, dxfattribs={"layer": "C-UTIL-POC"})
    _text(msp, "HEAT PUMP OUTDOOR UNIT ON PAD", hx, S.S + 38, 6.0, "C-UTIL-POC")
    t = math.radians(S.PLAN_NORTH_AZ)                                  # true north
    ux, uy = math.sin(t), -math.cos(t)
    bx, by, ln = S.LOT_X0 + S.LOT_W - 60, -80.0, 60.0
    tip = (bx + ux * ln, by + uy * ln)
    msp.add_line((bx, by), tip, dxfattribs={"layer": "L-ANNO-SYMB"})
    hx_, hy_ = -uy, ux
    base = (tip[0] - ux * 14, tip[1] - uy * 14)
    msp.add_solid([tip, (base[0] + hx_ * 6, base[1] + hy_ * 6), (base[0] - hx_ * 6, base[1] - hy_ * 6)],
                  dxfattribs={"layer": "L-ANNO-SYMB"})
    _text(msp, "TRUE N", tip[0] + ux * 12, tip[1] + uy * 12, 9.0, "L-ANNO-SYMB")
    if "ARCH-SITE" not in doc.dimstyles:                               # the plan's dimension style at 1/8" = 1'-0"
        ds = doc.dimstyles.duplicate_entry("ARCH", "ARCH-SITE")
        ds.dxf.dimscale = 2.0

    def dim(p1, p2, base, ang):
        meas = abs(p2[1] - p1[1]) if ang == 90 else abs(p2[0] - p1[0])
        d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=ang, dimstyle="ARCH-SITE",
                               text=S.ascii_ft(S.ftin(meas)), dxfattribs={"layer": "L-ANNO-DIMS"})
        d.render()
        d.dimension.dxf.text = ""
    x0, x1 = S.LOT_X0, S.LOT_X0 + S.LOT_W
    dim((x0, S.LOT_D), (x1, S.LOT_D), (0, S.LOT_D + 24), 0)          # the lot
    dim((x1, 0), (x1, S.LOT_D), (x1 + 30, 0), 90)
    ym = (S.N + S.S) / 2                                               # the house to each property line
    dim((x0, ym), (S.E, ym), (0, ym), 0)
    dim((S.W, S.N + 140), (x1, S.N + 140), (0, S.N + 140), 0)
    xm = (S.E + S.W) / 2 + 120
    dim((xm, 0), (xm, S.N), (xm, 0), 90)
    dim((xm, S.S), (xm, S.LOT_D), (xm, 0), 90)


def add_all(sh, notes_at):
    """Everything above, onto the plan's sheet (after its labels are tidied)."""
    import survey_overlay as SV
    _layers(sh.doc)
    site(sh)
    extras(sh)
    grading(sh)
    SV.survey_layers(sh, topo=False)
    for name, what in (("ELEV", "spot elevations"), ("FENC", "fences"), ("LOT", "lot lines"), ("MISC", "other features"),
                       ("PAVE", "paving and driveways"), ("TEXT", "labels"), ("TREE", "trees"), ("UTIL", "utilities"),
                       ("WALL", "walls")):
        if f"V-SURV-{name}" in sh.doc.layers:
            sh.doc.layers.get(f"V-SURV-{name}").description = f"Topographic survey (existing): {what}"
    site_notes(sh, *notes_at)


def civil_copy(dxf: Path) -> None:
    """The saved plan file again, in feet on the survey's coordinates and datum (Z = elevation), so it drops onto
    the civil engineer's survey base with no scaling or rotating. Model space only."""
    import ezdxf
    from ezdxf import bbox
    import survey_overlay as SV
    m = SV.plan_to_survey()
    doc = ezdxf.readfile(dxf)
    msp = doc.modelspace()
    for name in [lay.name for lay in doc.layouts if lay.name != "Model"][1:]:
        doc.layouts.delete(name)
    for d in list(msp.query("DIMENSION")):
        msp.delete_entity(d)
    bad = 0
    for e in list(msp):
        try:
            e.transform(m)
        except Exception:                                              # noqa: BLE001
            msp.delete_entity(e)
            bad += 1
    hd = doc.header
    hd["$INSUNITS"], hd["$LUNITS"], hd["$LUPREC"], hd["$LTSCALE"] = 2, 2, 2, 2.0      # feet, decimal
    ext = bbox.extents(msp)
    hd["$EXTMIN"], hd["$EXTMAX"] = ext.extmin, ext.extmax
    t = msp.add_text("UNITS: FEET, ON THE SURVEY'S COORDINATES AND DATUM (Z = ELEVATION).", height=0.5,
                     dxfattribs={"layer": "L-ANNO-NOTE"})
    t.set_placement((ext.extmin.x, ext.extmin.y - 2, 0))
    doc.saveas(CIVIL)
    S.save_dwg(CIVIL)
    print("wrote", CIVIL.name, "(local only)", f"; {bad} entities dropped" if bad else "")
