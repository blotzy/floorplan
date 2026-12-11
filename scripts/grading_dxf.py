# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "numpy"]
# ///
"""The owner's grading as a DXF for the civil engineer: 220-laurel-grading.dxf.

The plan (scripts/schematic.py) with the grading on its own layers, in the same coordinates as
220-laurel-plan.dxf (inches; +x west, +y south: the street at the bottom), so it overlays:

  C-TOPO-MAJR-N       finished grade, 1' contours (labelled), from scripts/site_grade.py
  C-TOPO-MINR-N  finished grade, 6" contours
  C-TOPO-MAJR-E       existing grade, 1' contours (labelled), from the survey's surface
  C-TOPO-SPOT       finished spot elevations at the key places (a POINT at its elevation, and text)
  C-WALL-SITE       site walls and steps: the courtyard's low wall, the seat wall, the steps
  C-ANNO-NOTE       the low line about 9½' off the house, notes

Everything carries its true elevation as Z, in inches (elevation in feet x 12): contours and spots at theirs, site
walls at their tops, the plan at the floor (1435.50), so a 3D view (Autodesk Viewer, FreeCAD, AutoCAD) is to scale.
Also writes a preview, renders/civil/grading-dxf-preview.png.

    uv run scripts/grading_dxf.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from ezdxf.enums import TextEntityAlignment  # noqa: E402

import grading_proposal as GP  # noqa: E402
import make_3d as M  # noqa: E402
import schematic as S  # noqa: E402
import site_grade as G  # noqa: E402

OUT = S.ROOT / "220-laurel-grading.dxf"
CIVIL = S.ROOT / "220-laurel-grading-survey-ft.dxf"       # gitignored: carries the survey's coordinates
PNG = S.RENDERS / "civil" / "grading-dxf-preview.png"
LAYERS = [("C-TOPO-MAJR-N", 3), ("C-TOPO-MINR-N", 83), ("C-TOPO-MAJR-E", 33), ("C-TOPO-SPOT", 5),
          ("C-WALL-SITE", 8), ("C-ANNO-NOTE", 7)]


def contours(f, levels, step=6.0, mask_house=True):
    """[(level, [(x, y), ...]), ...] over the lot and parkway."""
    from shapely.geometry import Point, Polygon
    house = Polygon(M.Z_FOOT()).buffer(1)
    xs = np.arange(S.LOT_X0, S.LOT_X0 + S.LOT_W + 0.1, step)
    ys = np.arange(S.EDGE_OF_PAVEMENT, S.LOT_D + 0.1, step)
    Z = np.array([[np.nan if mask_house and house.contains(Point(x, y)) else f(x, y) for x in xs] for y in ys])
    fig = plt.figure()
    cs = plt.contour(xs, ys, np.ma.masked_invalid(Z), levels=levels)
    out = [(float(lv), [tuple(map(float, p)) for p in seg]) for lv, segs in zip(cs.levels, cs.allsegs)
           for seg in segs if len(seg) >= 2]
    plt.close(fig)
    return out


def add_contours(sh, cons, layer, label_layer=None, suffix=""):
    best = {}
    for lv, pts in cons:
        pl = sh.msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
        pl.dxf.elevation = lv * 12
        L = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
        if label_layer and L > 60 and (lv not in best or L > best[lv][0]):
            best[lv] = (L, pts)
    for lv, (L, pts) in best.items():
        i = len(pts) // 2
        (x0, y0), (x1, y1) = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        ang = float(np.degrees(np.arctan2(y1 - y0, x1 - x0)))
        ang = ang + 180 if ang > 90 else ang - 180 if ang < -90 else ang
        t = sh.msp.add_text(f"{lv:.0f}{suffix}", height=6.0, rotation=ang, dxfattribs={"layer": label_layer})
        t.set_placement(pts[i], align=TextEntityAlignment.MIDDLE_CENTER)
        t.translate(0, 0, lv * 12)


def main():
    sh = S.build()
    S.cad_export(sh, blocks=False, dims=False)      # units, layer weights, text style (no blocks: plain plan)
    plan = set(id(e) for e in sh.msp)                                  # the plan: lifted to the floor's elevation below
    for name, color in LAYERS:
        sh.doc.layers.add(name, color=color)
    sh.doc.layers.get("C-TOPO-MAJR-E").dxf.linetype = "DASHED"
    G.fg(0.0, 0.0)
    z = G._C["z"]
    # finished grade
    fin = contours(G.fg, np.arange(1427.0, 1439.01, 0.5))
    add_contours(sh, [c for c in fin if c[0] % 1 == 0], "C-TOPO-MAJR-N", "C-TOPO-MAJR-N")
    add_contours(sh, [c for c in fin if c[0] % 1 != 0], "C-TOPO-MINR-N")
    # existing grade (the survey's surface)
    ex = contours(lambda x, y: z(x, y), np.arange(1427.0, 1440.01, 1.0), mask_house=False)
    add_contours(sh, ex, "C-TOPO-MAJR-E", "C-TOPO-MAJR-E", " EX")
    # spot elevations
    for text, x, y, h, k, col in M.spot_elevations():
        name, el = text.rsplit(" ", 1)
        e = float(el)
        n0 = len(sh.msp)
        sh.line((x - 4, y - 4), (x + 4, y + 4), "C-TOPO-SPOT"); sh.line((x - 4, y + 4), (x + 4, y - 4), "C-TOPO-SPOT")
        sh.text(f"{e:.2f}" if name == "FLOOR" else f"{e:.1f}", x, y - 10, 6.0, "C-TOPO-SPOT")
        sh.text(name.upper(), x, y - 19, 3.5, "C-TOPO-SPOT")
        for ent in list(sh.msp)[n0:]:                                  # the cross and text at the spot's elevation
            ent.translate(0, 0, e * 12)
        sh.msp.add_point((x, y, e * 12), dxfattribs={"layer": "C-TOPO-SPOT"})
    # site walls and steps (each outline at its top's elevation)
    n_walls = len(sh.msp)
    sh.rect(S.E, S.S, S.E + 8, S.LOT_D, "C-WALL-SITE")                                   # courtyard low wall
    for k in range(3):
        sh.rect(S.E + 8 + 11 * k, GP.STEP_Y[0], S.E + 8 + 11 * (k + 1), GP.STEP_Y[1], "C-WALL-SITE")
    for ya, yb in ((S.S, G.TER_STEPS[0]), (G.TER_STEPS[1], G.WALL_END)):                  # seat wall
        if yb - ya > 1:
            sh.rect(G.TER_X - 4, ya, G.TER_X + 4, yb, "C-WALL-SITE")
    for k in range(3):
        sh.rect(G.TER_X - 4 + 12 * k, G.TER_STEPS[0], G.TER_X + 8 + 12 * k, G.TER_STEPS[1], "C-WALL-SITE")
    sh.rect(S.W, S.N - 4, S.WEST_GATE[0], S.N + 4, "C-WALL-SITE")                         # curb under the fence
    sh.text(f"CONCRETE CURB, LEVEL TOP {G.curb_top():.1f}", (S.W + S.WEST_GATE[0]) / 2, S.N - 12, 3.5, "C-WALL-SITE")
    for ya_, yb_, top_ in G.side_layout()[1]:                                         # side-yard steps
        sh.rect(G.SIDE_PATH[0], ya_, G.SIDE_PATH[1], yb_, "C-WALL-SITE")
    sh.text(f"LOW WALL (top {GP.TERRACE + 2 / 12:.1f}), 3 STEPS", S.E + 60, S.LOT_D - 40, 4.0, "C-WALL-SITE", rot=90)
    sh.text(f"SEAT WALL (top {G.ter_wall_top(G.RS_Y):.1f}), 3 STEPS; STOPS 3' FROM THE FENCE", G.TER_X - 12, (G.RS_Y + G.WALL_END) / 2,
            4.0, "C-WALL-SITE", rot=90)
    sh.text("4' LANDING; 2 FLIGHTS OF 3 STEPS (6\" RISERS), 3' LANDINGS", G.SIDE_PATH[1] + 14, (S.N + S.S) / 2, 4.0, "C-WALL-SITE", rot=90)
    hard = {"walls": [], "steps": [], "labels": []}                      # the same hardscape, for the plan DXF
    for ent in list(sh.msp)[n_walls:]:
        if ent.dxftype() == "LWPOLYLINE":
            xs, ys = zip(*ent.get_points("xy"))
            b = [min(xs), min(ys), max(xs), max(ys)]
            hard["walls" if min(b[2] - b[0], b[3] - b[1]) <= 8.01 else "steps"].append([round(v, 3) for v in b])
        else:
            q = ent.get_placement()[1]
            hard["labels"].append([ent.dxf.text, round(q.x, 3), round(q.y, 3), ent.dxf.height, ent.dxf.rotation])
    import json
    S.HARDSCAPE.write_text(json.dumps(hard, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for ent in list(sh.msp)[n_walls:]:
        if ent.dxftype() == "LWPOLYLINE":
            pts = list(ent.get_points("xy"))
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            top = (GP.TERRACE + 2 / 12 if abs(cx - (S.E + 4)) < 1 else G.ter_wall_top(cy) if abs(cx - G.TER_X) < 1
                   else G.curb_top() if abs(cy - S.N) < 1 else G.fg(cx, cy))
            ent.translate(0, 0, top * 12)
        else:
            p = ent.dxf.insert
            ent.translate(0, 0, G.fg(p.x, p.y) * 12)
    # notes
    sh.line((S.E, G.RS_Y), (S.LOT_X0 + S.LOT_W - 24, G.RS_Y), "C-ANNO-NOTE")
    sh.text("LOW LINE 9½' OFF THE HOUSE: EACH TERRACE FALLS 2% FROM THE HOUSE TO IT (DRAINS OR SWALE PER CIVIL)",
            1000, G.RS_Y - 8, 4.0, "C-ANNO-NOTE")
    notes = ["OWNER'S PROPOSED GRADING (approximate), for the civil engineer's reference: not for construction.",
             "Elevations in feet on the survey's assumed datum. Z in inches (ft x 12): contours and spots at theirs, walls at their tops, the plan at the floor.",
             "Front yard, entry court, driveway and carport as the civil set (C-3); changes behind the house and in the west side yard.",
             "C-TOPO-MAJR-N finished 1' / C-TOPO-MINR-N 6\"; C-TOPO-MAJR-E existing 1' (survey surface); C-TOPO-SPOT finished spots."]
    for i, s in enumerate(notes):
        t = sh.msp.add_text(s, height=6.0, dxfattribs={"layer": "C-ANNO-NOTE"})
        t.set_placement((S.LOT_X0 + S.LOT_W + 60, 560 - 12 * i), align=TextEntityAlignment.LEFT)
    dz = G.FFE * 12                                                    # the plan and notes at the floor's true
    bad = 0                                                            # elevation, so the grading wraps the house in 3D
    for ent in sh.msp:
        if id(ent) in plan or ent.dxf.layer == "C-ANNO-NOTE":
            try:
                ent.translate(0, 0, dz)
            except Exception:                                          # noqa: BLE001
                bad += 1
    if bad:
        print("  not lifted:", bad)
    S.ascii_text(sh.doc)
    S.fix_text_inserts(sh.doc)                     # justified text: insert points as CAD computes them
    sh.doc.saveas(OUT)
    # preview
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    fig = plt.figure(figsize=(18, 13))
    ax = fig.add_axes([0, 0, 1, 1])
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
    ctx = RenderContext(sh.doc)
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE)
    Frontend(ctx, MatplotlibBackend(ax), config=cfg).draw_layout(sh.doc.modelspace(), finalize=True)
    PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(PNG, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", OUT, "and", PNG)
    S.save_dwg(OUT)
    civil_copy(sh)


def civil_copy(sh):
    """The same drawing for the civil engineer's base: in feet, on the survey's coordinates and datum (true
    elevations in Z), so it drops onto the survey with no scaling or rotating. Needs the survey, which is kept
    privately, and is written beside it in the working folder but not published."""
    import survey_overlay as SV
    if not SV.SURVEY.exists():
        return
    m, doc, msp = SV.plan_to_survey(), sh.doc, sh.msp
    for d in list(msp.query("DIMENSION")):
        blk = d.dxf.get("geometry")
        msp.delete_entity(d)
        if blk and blk in doc.blocks:
            doc.blocks.delete_block(blk, safe=False)
    bad = 0
    for e in list(msp):
        try:
            e.transform(m)
        except Exception:                                              # noqa: BLE001
            msp.delete_entity(e)
            bad += 1
    hd = doc.header
    hd["$INSUNITS"], hd["$LUNITS"], hd["$LUPREC"], hd["$LTSCALE"] = 2, 2, 2, 2.0      # feet, decimal
    from ezdxf import bbox
    ext = bbox.extents(msp)
    hd["$EXTMIN"], hd["$EXTMAX"] = ext.extmin, ext.extmax
    t = msp.add_text("UNITS: FEET, ON THE SURVEY'S COORDINATES AND DATUM (Z = ELEVATION).", height=0.5,
                     dxfattribs={"layer": "C-ANNO-NOTE"})
    t.set_placement((ext.extmin.x, ext.extmin.y - 2, 0))
    doc.saveas(CIVIL)
    S.save_dwg(CIVIL)
    print("wrote", CIVIL.name, "(local only)", f"; {bad} entities dropped" if bad else "")


if __name__ == "__main__":
    main()
