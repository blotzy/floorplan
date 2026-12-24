# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2", "pymupdf"]
# ///
"""Architectural permit set (draft), 24" x 36" sheets drawn to scale, from the schematic and the main
plan's exterior. Sheets follow LA County Building and Safety's Eaton & Palisades Fire Rebuild minimum
residential submittal list (architectural plans: site plan, floor plan with door and window schedules,
smoke and CO alarms, heating appliances and water heater; roof plan; elevations; sections).

  A-2  Floor plan, door and window schedules, alarms, equipment

Writes renders/permit/architectural-set.pdf and a PNG of each sheet.

    uv run scripts/permit_set.py
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exterior as X  # noqa: E402
import schematic as S  # noqa: E402
import zoning_set as Z  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Circle, Polygon as MPoly, Rectangle  # noqa: E402
from shapely.geometry import Point, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

OUT = S.RENDERS / "permit"
GN_SHEET = S.RENDERS / "county" / "GN-standard-notes-2023.pdf"   # the County's sheet GN, appended to the set
W_IN, H_IN = 36.0, 24.0                         # ARCH D sheet, landscape
INK, RED = "#111", "#b03a2e"
REV_DATE = "December 23, 2026"                         # the set's revision date (title block); bump with each issue
SETBACK = "#7b2fbe"                                    # A-1 setback lines and required yards (purple)
ftin = Z.ftin
DOOR_H = 96.0                                   # interior and front doors: 8' (headers at 8')


# ---- sheet, title block, scaled drawing areas -------------------------------------------------
def sheet(num, title):
    fig = plt.figure(figsize=(W_IN, H_IN))
    fig.add_artist(Rectangle((0.5 / W_IN, 0.5 / H_IN), (W_IN - 1) / W_IN, (H_IN - 1) / H_IN,
                             transform=fig.transFigure, fill=False, lw=2, ec=INK))
    tb = 32.8 / W_IN                                                     # title block strip on the right
    fig.add_artist(plt.Line2D([tb, tb], [0.5 / H_IN, 23.5 / H_IN], transform=fig.transFigure, lw=1.5, color=INK))
    t = lambda y, s, **k: fig.text(tb + 0.12 / W_IN, y / H_IN, s, va="top", **k)   # noqa: E731
    t(23.3, "ACOSTA RESIDENCE", fontsize=16, weight="bold")
    t(22.85, "Single-family residence\nfire rebuild (Eaton Fire)", fontsize=10)
    t(22.0, "220 Laurel Dr\nAltadena, CA 91001\nAPN 5832-003-027", fontsize=10)
    t(20.9, "Zone R-1 · Altadena CSD\nVery High Fire Hazard\nSeverity Zone", fontsize=9)
    t(19.6, "Owner: Richard Acosta", fontsize=9)
    t(19.15, "Prepared by: Richard Acosta, owner", fontsize=9)
    t(17.9, "Signature: ______________\n\nDate signed: ____________", fontsize=9)
    t(18.7, "Structural: by engineer\n(separate sheets)", fontsize=9)
    t(16.6, f"Date: {Z.DATE}\nRevision date: {REV_DATE}", fontsize=9)
    t(6.2, "\u00a9 2026 Richard Acosta.\nAll rights reserved.\nThese drawings are for\n220 Laurel Dr only. Not to\nbe copied, adapted, sold\nor built from on any\nother site.", fontsize=8.5)
    t(3.4, title, fontsize=13, weight="bold", wrap=True)
    t(1.9, num, fontsize=40, weight="bold")
    return fig


def scaled_axes(fig, left_in, bottom_in, x0, y0, x1, y1, scale=0.25):
    """Axes showing plan inches x0..x1, y0..y1 at `scale` paper inches per foot (1/4" = 1'-0" default)."""
    w, h = (x1 - x0) / 12 * scale, (y1 - y0) / 12 * scale
    ax = fig.add_axes([left_in / W_IN, bottom_in / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.axis("off")
    return ax


def dim_string(ax, pts, at, horiz=True, fs=7, color=INK):
    """Chain of dimensions through the points `pts` (x's for a horizontal string at y=`at`, or y's)."""
    pts = sorted(set(round(p, 2) for p in pts))
    a0, a1 = pts[0], pts[-1]
    if horiz:
        ax.plot([a0, a1], [at, at], color=color, lw=0.6)
    else:
        ax.plot([at, at], [a0, a1], color=color, lw=0.6)
    for p in pts:                                                        # architectural ticks
        if horiz:
            ax.plot([p - 3, p + 3], [at - 3, at + 3], color=color, lw=1.0)
        else:
            ax.plot([at - 3, at + 3], [p - 3, p + 3], color=color, lw=1.0)
    for a, b in zip(pts, pts[1:]):
        if b - a < 6:
            continue
        m = (a + b) / 2
        if horiz:
            ax.text(m, at + 3, ftin(b - a), fontsize=fs, ha="center", va="bottom", color=color)
        else:
            ax.text(at - 3, m, ftin(b - a), fontsize=fs, ha="right", va="center", rotation=90, color=color)


def table(fig, left_in, top_in, title, cols, widths, rows, fs=7.5, row_h=0.24):
    """A schedule: column headings and rows of text, ruled, top-left at (left_in, top_in)."""
    x = [left_in]
    for w in widths:
        x.append(x[-1] + w)
    fig.text(left_in / W_IN, (top_in + 0.1) / H_IN, title, fontsize=10, weight="bold")
    y = top_in
    for i, r in enumerate([cols] + rows):
        lines = max(str(c).count("\n") + 1 for c in r)
        h = row_h * lines
        for j, c in enumerate(r):
            fig.text((x[j] + 0.05) / W_IN, (y - 0.05) / H_IN, str(c), fontsize=fs, va="top",
                     weight="bold" if i == 0 else "normal")
        y -= h
        fig.add_artist(plt.Line2D([x[0] / W_IN, x[-1] / W_IN], [y / H_IN] * 2, transform=fig.transFigure,
                                  lw=1.0 if i == 0 else 0.4, color=INK))
    for xx in x:
        fig.add_artist(plt.Line2D([xx / W_IN] * 2, [top_in / H_IN, y / H_IN], transform=fig.transFigure,
                                  lw=0.4, color=INK))
    fig.add_artist(plt.Line2D([x[0] / W_IN, x[-1] / W_IN], [top_in / H_IN] * 2, transform=fig.transFigure,
                              lw=1.0, color=INK))
    return y


# ---- rooms, openings ---------------------------------------------------------------------------
def rooms(sh):
    """[(name, polygon)]: the spaces between walls, named by the plan's room labels inside them."""
    solids = unary_union([S.ext_rect(ax, f, d, a, b) for ax, f, d, a, b in S.EXT_WALLS.values()]
                         + [S.wall_rect(ax, c, a, b, t) for _, ax, c, a, b, t in S.WALLS])
    spaces = box(S.E, S.N, S.W, S.S).difference(solids)
    labels = [(e.dxf.text, e.dxf.insert.x, e.dxf.insert.y) for e in sh.msp.query("TEXT[layer=='A-AREA-IDEN']")
              if not any(ch.isdigit() for ch in e.dxf.text)]
    out = []
    for poly in getattr(spaces, "geoms", [spaces]):
        names = [(n, x, y) for n, x, y in labels if poly.contains(Point(x, y))]
        out.append((names, poly))
    return out


def room_at(rms, x, y):
    if S.face("bedroom hall wall", +1) < y < S.face("south hall wall", -1) and \
            S.face("lounge|gym", +1) < x < S.face("hall end", -1):
        return "LOBBY"                                   # the hall runs on from the lounge: one open space
    for names, poly in rms:
        if poly.contains(Point(x, y)):
            if not names:
                return "EXTERIOR"
            return min(names, key=lambda n: (n[1] - x) ** 2 + (n[2] - y) ** 2)[0]
    return "EXTERIOR"


def sides(o):
    """Points 20" either side of an opening's centre: (minus side, plus side) along the wall normal."""
    axis, c, t = S.wall_info(o[0])
    m = (o[1] + o[2]) / 2
    if axis == "x":
        return (m, c - t / 2 - 20), (m, c + t / 2 + 20)
    return (c - t / 2 - 20, m), (c + t / 2 + 20, m)


def outward(name):
    """+1/-1: the outside of an exterior wall along its normal (+y for x walls, +x for y walls)."""
    return -S.EXT_WALLS[name][2]


def doors():
    return [o for o in S.OPENINGS if o[3] in ("door", "pair", "slider", "bifold", "pocket")]


def windows():
    ws = [(o[0], o[1], o[2], *(o[4:6] if len(o) > 4 else (30.0, 96.0)),
           "window" if o[0] in S.EXT_WALLS else "interior")
          for o in S.OPENINGS if o[3] in ("window", "transom")]
    lx0, lx1 = X.CLERESTORY_X                                             # clerestory, above the lounge window
    ws.append(("north", lx0, lx1, X.CLERESTORY_SILL, X.CLERESTORY_SILL + 36.0, "clerestory"))
    return ws


def window_type(rm, w, h, sill, kind):
    """(operation, notes) for the schedule: notes only where something is required."""
    if kind == "clerestory":
        return f"Fixed, {X.CLERESTORY_UNITS} units mulled", "Clerestory"
    if kind == "interior":
        return "Fixed transom", "Interior, over the door; reeded glass"
    if rm == "READING NOOK":                                            # for the breeze (the bedroom's escape
        return "Casement, crank", ""                                      # window is its south slider)
    if rm in ("GYM", "GUEST", "OFFICE", "PRIMARY") and sill <= 44:
        return "Horizontal slider", "Emergency escape (note 6)"
    if rm == "LOUNGE":
        return "Fixed center, slider each end", ""
    if rm == "DINING":
        return "Fixed, two units mulled", ""
    if rm == "KITCHEN":
        return "Casement pair, crank", "Operated over the counter"
    if rm in ("PORCH", "FOYER"):
        return "Fixed, reeded glass", "Tempered (CRC R308.4.2)"
    if "ENSUITE" in rm:
        return "Awning", "Obscure glass"
    return "Awning", ""


CASEWORK_WORDS = {"HANG", "SHELVES", "SHELVES ABOVE", "SHELVES TO 6'", "DRAWERS", "BENCH", "BEV",
                  "TALL STORAGE", "WALL CAB. ABOVE", "HOOD CAB. ABOVE", "APPL. GARAGE", "CAB. ABOVE FRIDGE", "TRASH", "ON PEDESTAL", "HIGH WINDOW", "FOLDING COUNTER",
                  "LEDGE", "CURBLESS", "HALF WALL 42\""}
KEEP_OUTSIDE = {"CARPORT", S.carport_size(), "COVERED WALKWAY (NOT PARKING)", "CONDENSER", "PORCH", "WOOD-LOOK FEATURE WALL"}


def build_doc():
    """The schematic for the permit plans: no loose furniture or built-in casework (shelves, rods,
    drawers, benches: they can change without a revision), no site work; walls, doors, windows,
    plumbing fixtures, appliances, equipment, closets and the carport stay."""
    from ezdxf import bbox
    sh = S.build()
    drop = set(id(e) for e in sh.movable)
    house = box(S.E - 2, S.N - 2, S.W + 2, S.S + 2)
    carport = box(*S.CARPORT).buffer(8)
    closets = [(e.dxf.insert.x, e.dxf.insert.y) for e in sh.msp.query("TEXT")
               if e.dxf.text in ("CL", "CLOSET", "LINEN CLOSET")]
    for e in list(sh.msp):
        lay, kind = e.dxf.layer, e.dxftype()
        txt = e.dxf.text if kind == "TEXT" else None
        bb = bbox.extents([e])
        geo = box(bb.extmin.x, bb.extmin.y, bb.extmax.x, bb.extmax.y) if bb.has_data else None
        gone = (id(e) in drop or lay in ("A-ANNO-DIMS", "L-PLNT", "A-FENC", "C-PROP")
                or (lay == "A-FURN" and not (geo and any(geo.buffer(1).contains(Point(p)) for p in closets)))
                or (txt in CASEWORK_WORDS) or txt == "S" or (txt and "FENCE" in txt))     # S: switch marks
        if (not gone and lay == "A-WALL" and geo is not None and geo.area > 0
                and geo.intersection(house).area < 0.5 * geo.area and not geo.within(carport)):
            gone = True                                                # the entry court's seat wall
        if not gone and geo is not None and not geo.intersects(house) and txt not in KEEP_OUTSIDE:
            gone = not (geo.within(carport) or lay == "A-EQPM" or (lay == "L-SITE" and geo.within(carport)))
        if lay == "L-SITE" and not (geo and geo.within(carport)):
            gone = True
        if gone:
            sh.msp.delete_entity(e)
    return sh


# ---- survey surface, grades ---------------------------------------------------------------------
_SURF = {}


def survey():
    """(ground shots [(x, y, z)], smooth surface z(x, y) in feet, utilities {label: (x, y)}) from the
    topographic survey, in plan inches."""
    if _SURF:
        return _SURF["shots"], _SURF["z"], _SURF["utils"]
    import re
    import ezdxf
    import matplotlib.tri as mtri
    import numpy as np
    import survey_overlay as O
    msp = O.flatten(ezdxf.readfile(O.SURVEY).modelspace())
    to_lot, _, _ = O.lot_transform(msp)
    shots = []
    for m in O.of(msp, "MTEXT"):
        if "pts label" not in m.dxf.layer:
            continue
        hit = re.search(r"\b(FG|CONC|FS|EP)\s+(14\d\d\.\d\d)", m.plain_text())
        if hit:
            x, y = to_lot(m.dxf.insert.x, m.dxf.insert.y)
            if -200 < y < S.LOT_D + 60 and -80 < x < S.LOT_W + 100:
                shots.append((x, y, float(hit.group(2))))
    mesh = {}                                        # the surveyor's surface mesh: its vertices are the measured
    for e in O.of(msp, "LINE"):                      # points themselves (the labels sit up to 6' off their points)
        if "SRF-VIEW" in e.dxf.layer:
            for q in (e.dxf.start, e.dxf.end):
                x, y = to_lot(q.x, q.y)
                if q.z > 1000 and -200 < y < S.LOT_D + 60 and -80 < x < S.LOT_W + 100:
                    mesh[(round(x, 1), round(y, 1))] = q.z
    if len(mesh) > 50:
        shots = [(x, y, v) for (x, y), v in mesh.items()]
    xs, ys, zs = (np.array(v) for v in zip(*shots))
    tri = mtri.Triangulation(xs, ys)
    t = tri.triangles
    edge = np.max([np.hypot(xs[t[:, i]] - xs[t[:, (i + 1) % 3]], ys[t[:, i]] - ys[t[:, (i + 1) % 3]])
                   for i in range(3)], axis=0)
    tri.set_mask(edge > 360)
    interp = mtri.CubicTriInterpolator(tri, zs, kind="geom")
    lin = mtri.LinearTriInterpolator(mtri.Triangulation(xs, ys), zs)

    def z(x, y):
        v = interp(x, y)
        return float(lin(x, y)) if np.ma.is_masked(v) else float(v)
    names = {"WM": "WATER METER", "SSCO": "SEWER CLEANOUT", "PP": "POWER POLE"}
    utils = {names[t.dxf.text.strip()]: to_lot(t.dxf.insert.x, t.dxf.insert.y)
             for t in O.of(msp, "TEXT") if t.dxf.text.strip() in names}
    walls = []                                                           # existing walls and the chimney
    for e in msp:
        lay = e.dxf.layer
        if ("sw wall" in lay or "sw chimney" in lay) and "hatch" not in lay and e.dxftype() in ("LINE", "LWPOLYLINE"):
            pts = ([to_lot(e.dxf.start.x, e.dxf.start.y), to_lot(e.dxf.end.x, e.dxf.end.y)] if e.dxftype() == "LINE"
                   else [to_lot(q[0], q[1]) for q in e.get_points("xy")])
            kind = "chimney" if "chimney" in lay else ("line" if max(q[0] for q in pts) < 20 else "old")
            walls.append((kind, pts))
    old_drive = []                                                       # the old driveway and its street approach
    for e in O.of(msp, "HATCH"):
        if "conc hatch" in e.dxf.layer:
            for p in e.paths:
                v = list(getattr(p, "vertices", [])) or [ed.start for ed in getattr(p, "edges", [])]
                pts = [to_lot(q[0], q[1]) for q in v]
                if pts and min(q[1] for q in pts) < 0:
                    old_drive = pts
    _SURF.update(shots=shots, z=z, utils=utils, grid=(xs, ys, zs, interp), walls=walls, old_drive=old_drive)
    return shots, z, utils


CIVIL_FFE = 1435.50                     # finished floor elevation per the engineer's civil set (C-3)


def ff_elev():
    """Finished floor elevation (ft), per the civil set."""
    return CIVIL_FFE


def contours(ax, x0, y0, x1, y1, color="#9a7b4f"):
    import numpy as np
    survey()
    xs, ys, zs, interp = _SURF["grid"]
    gx, gy = np.meshgrid(np.arange(max(x0, xs.min()), min(x1, xs.max()), 12.0),
                         np.arange(max(y0, ys.min()), min(y1, ys.max()), 12.0))
    gz = interp(gx, gy)
    lo, hi = int(np.floor(zs.min())), int(np.ceil(zs.max()))
    cs = ax.contour(gx, gy, gz, levels=range(lo, hi + 1), colors=color,
                    linewidths=[1.3 if lv % 5 == 0 else 0.7 for lv in range(lo, hi + 1)], linestyles="--")
    ax.clabel(cs, levels=[lv for lv in range(lo, hi + 1)], fmt=lambda v: f"{v:.0f}", fontsize=5, inline=True)


# ---- A-1 site plan ---------------------------------------------------------------------------
def site_plan(pdf):
    fig, _ = site_plan_fig()
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-1-site-plan.png", dpi=80); plt.close(fig)


def site_plan_fig():
    """Sheet A-1 as (figure, plan axes); the parkway trees packet reuses it."""
    from matplotlib.patches import FancyArrow
    fig = sheet("A-1", "SITE PLAN")
    x0, y0, x1, y1 = S.LOT_X0 - 60, -350, S.LOT_X0 + S.LOT_W + 70, S.LOT_D + 60
    ax = scaled_axes(fig, 0.9, 3.0, x0, y0, x1, y1, scale=3 / 16)
    contours(ax, x0, y0, x1, y1)
    L = S.LOT_X0, 0, S.LOT_X0 + S.LOT_W, S.LOT_D
    ax.add_patch(Rectangle((L[0], L[1]), L[2] - L[0], L[3] - L[1], fill=False, ec=INK, lw=1.6, ls="-."))
    # setback lines: the required yards tinted, the lines bold, each side labelled
    bx0, by0, bx1, by1 = L[0] + Z.SIDE_REQ, 240.0, L[2] - Z.SIDE_REQ, L[3] - Z.REAR_REQ
    for r in ((L[0], L[1], bx0, L[3]), (bx1, L[1], L[2], L[3]), (bx0, L[1], bx1, by0), (bx0, by1, bx1, L[3])):
        ax.add_patch(Rectangle((r[0], r[1]), r[2] - r[0], r[3] - r[1], fc=SETBACK, ec="none", alpha=0.10, zorder=0))
    ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fill=False, ec=SETBACK, lw=1.8, ls=(0, (8, 3)), zorder=3))
    lab = dict(color=SETBACK, fontsize=7, weight="bold", ha="center", zorder=4,
               bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9))
    ax.text(700, by0 - 4, f"FRONT SETBACK LINE ({ftin(240.0)})", va="top", **lab)
    ax.text(1090, by1 + 4, f"REAR SETBACK LINE ({ftin(Z.REAR_REQ)})", va="bottom", **lab)
    ax.text(bx0 + 4, 330, f"SIDE SETBACK LINE ({ftin(Z.SIDE_REQ)})", va="center", rotation=90, **{**lab, "ha": "left"})
    ax.text(bx1 - 4, 330, f"SIDE SETBACK LINE ({ftin(Z.SIDE_REQ)})", va="center", rotation=90,
            **{**lab, "ha": "right"})
    # house, porch, carport, eaves
    ax.add_patch(MPoly(Z.FOOT, closed=True, fc="#cfcfcf", ec=INK, lw=1.4, hatch="////"))
    ax.text((S.E + S.W) / 2, (S.N + S.S) / 2, "NEW 1-STORY RESIDENCE\n" + f"{Z.HOUSE:,.0f} SQ FT\n"
            f"FF {ff_elev():.2f}' (PER CIVIL, C-3)", ha="center", va="center", fontsize=8, weight="bold",
            bbox=dict(fc="white", ec="none", pad=1.5))
    ax.add_patch(Rectangle((S.E - X.EAVE, S.N - X.EAVE), S.W - S.E + 2 * X.EAVE, S.S - S.N + X.EAVE + X.EAVE_REAR,
                           fill=False, ec=INK, lw=0.6, ls="--"))
    cx0, cy0, cx1, cy1 = S.CARPORT
    ax.add_patch(Rectangle((cx0, cy0), cx1 - cx0, cy1 - cy0, fc="#eeeeee", ec=INK, lw=1.0, ls="--"))
    py = cy0 + S.CARPORT_WALK
    ax.plot([cx0, cx1], [py, py], color=INK, lw=0.8, ls="--")
    ax.text((cx0 + cx1) / 2, cy0 + S.CARPORT_WALK / 2, "COVERED WALKWAY\n(NOT PARKING)", ha="center", va="center",
            fontsize=5.5)
    ax.text((cx0 + cx1) / 2, (py + cy1) / 2, f"OPEN CARPORT\n{Z.CARPORT:,.0f} SQ FT\n2 SPACES 8'-6\" x 18'-0\",\n"
            "BEHIND THE FRONT DOOR", ha="center", va="center", fontsize=6.5)
    ax.text((S.E + S.PORCH_X) / 2, (S.N + S.PORCH_Y) / 2, "PORCH", ha="center", va="center", fontsize=5.5)
    # landscaping: the courtyard lawn (the rest per FM-1)
    lx0, ly0, lx1, ly1 = S.LAWN
    ax.add_patch(Rectangle((lx0, ly0), lx1 - lx0, ly1 - ly0, fc="#dcebd0", ec="#2e7d32", lw=0.6, zorder=1))
    ax.text((lx0 + lx1) / 2, (ly0 + ly1) / 2, "LAWN\n(IRRIGATED)", ha="center", va="center", fontsize=5.5,
            color="#2e7d32")
    # new fences and gates (6' high): heavy line with posts, keyed to the detail on A-4
    import math
    fy = S.CARPORT[3] + 3
    gx = S.E - S.GATE_L

    def fence(pts):
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=FENCE_C, lw=2.4, zorder=4, solid_capstyle="butt")
        for (a0, b0), (a1, b1) in zip(pts, pts[1:]):                 # posts at 6' o.c. max
            n = max(1, math.ceil(math.dist((a0, b0), (a1, b1)) / 72))
            for k in range(n + 1):
                ax.add_patch(Rectangle((a0 + (a1 - a0) * k / n - 3, b0 + (b1 - b0) * k / n - 3), 6, 6,
                                       fc=FENCE_C, ec="none", zorder=5))

    def tag(x, y, s, rot=0):
        ax.text(x, y, s, fontsize=6.5, weight="bold", color=FENCE_C, ha="center", va="center", zorder=7,
                rotation=rot, bbox=dict(fc="white", ec=FENCE_C, lw=0.6, pad=1.2))
    fence([(L[0], fy), (gx, fy)])                                      # courtyard fence behind the carport
    ax.add_patch(matplotlib.patches.Arc((S.E, fy), 2 * S.GATE_L, 2 * S.GATE_L, theta1=180, theta2=270,
                                        color=FENCE_C, lw=0.8, ls="--", zorder=4))
    ax.plot([gx, S.E], [fy, fy], color=FENCE_C, lw=1.2, zorder=4)     # the 14' gate leaf (closed)
    tag((L[0] + gx) / 2, fy + 18, "6' FENCE"); tag((gx + S.E) / 2, fy + 18, "14' GATE, 6' HIGH")
    fence([(L[0], 386), (L[0] + 60, 386), (L[0] + 60, 258)])          # bin pad enclosure
    tag(L[0] + 76, 322, "6' FENCE (BIN PAD)", rot=90)
    fence([(S.W, S.N), (S.WEST_GATE[0], S.N)]); fence([(S.WEST_GATE[1], S.N), (L[2], S.N)])   # west side yard
    ax.plot([S.WEST_GATE[0], S.WEST_GATE[1]], [S.N, S.N], color=FENCE_C, lw=1.2, zorder=4)    # its 4' gate
    tag((S.WEST_GATE[0] + S.WEST_GATE[1]) / 2, S.N - 18, "4' GATE, 6' HIGH"); tag((S.W + S.WEST_GATE[0]) / 2, S.N + 18, "6' FENCE")
    tag((S.ENTRY_WALLS[0][0] + S.ENTRY_WALLS[0][2]) / 2, S.ENTRY_WALLS[0][1] - 24, "24\" SEAT WALL WITH\nADDRESS NUMBERS\n(NOTE 16)")
    import site_grade as G                                              # site walls and steps (see L-1)
    import grading_proposal as GP
    WALL_C = "#5d5d5d"
    ax.add_patch(Rectangle((S.E, S.S), 8, L[3] - S.S, fc=WALL_C, ec="none", zorder=5))           # W1
    for k in range(3):
        ax.add_patch(Rectangle((S.E + 8 + 11 * k, GP.STEP_Y[0]), 11, GP.STEP_Y[1] - GP.STEP_Y[0], fc="white", ec=WALL_C, lw=0.6, zorder=6))
    for ya, yb in ((S.S, G.TER_STEPS[0]), (G.TER_STEPS[1], G.WALL_END)):                          # W2
        if yb - ya > 1:
            ax.add_patch(Rectangle((G.TER_X - 6, ya), 12, yb - ya, fc="#8d6e63", ec="none", zorder=5))
    for k in range(3):
        ax.add_patch(Rectangle((G.TER_X - 6 + 12 * k, G.TER_STEPS[0]), 12, G.TER_STEPS[1] - G.TER_STEPS[0], fc="white", ec=WALL_C, lw=0.6, zorder=6))
    for ya_, yb_, _ in G.side_layout()[1]:                                                          # side-yard steps
        ax.add_patch(Rectangle((G.SIDE_PATH[0], ya_), G.SIDE_PATH[1] - G.SIDE_PATH[0], yb_ - ya_, fc="white", ec=WALL_C, lw=0.6, zorder=6))
    tag(S.E + 60, L[3] - 30, "NEW RETAINING WALL ~2' (W1) + 3 STEPS")
    tag(G.TER_X + 70, L[3] - 30, "TERRACE WALL ~22\" (W2) + 3 STEPS")
    tag(G.SIDE_PATH[1] + 40, (S.N + S.S) / 2 + 60, "2 x 3 STEPS", rot=90)
    # vehicle parking and backup space: the drive from the parking spaces to the street
    by0, by1 = S.EDGE_OF_PAVEMENT, S.N + S.CARPORT_WALK
    Z.dim(ax, (S.CARPORT[2] - 30, by0), (S.CARPORT[2] - 30, by1), f"BACKUP SPACE\n{ftin(by1 - by0)} TO PAVEMENT",
          fs=5.5, rot=90)
    # hardscape
    survey()
    od = _SURF["old_drive"]                                             # the old driveway (survey): removed
    if od:
        ax.add_patch(MPoly(od, closed=True, fc="#f6dcd8", ec="#b03a2e", lw=0.9, ls="--", hatch="xx", alpha=0.5,
                           zorder=1))
        ex = [q[0] for q in od if q[1] < S.EDGE_OF_PAVEMENT + 10]
        a0, a1 = min(ex), max(ex)
        ax.text(max(q[0] for q in od) + 8, 150, "EXIST. DRIVEWAY (SURVEY)\nTO BE REMOVED", fontsize=5,
                color="#b03a2e", va="center", bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9), zorder=6)
        Z.dim(ax, (a0, S.EDGE_OF_PAVEMENT - 10), (a1, S.EDGE_OF_PAVEMENT - 10),
              f"EXIST. APPROACH ~{ftin(round(a1 - a0))}: CLOSED,\nPARKWAY RESTORED (COUNTY PERMIT)", fs=5,
              off=(0, -24))
    ax.add_patch(MPoly(S.driveway_outline(), closed=True, fc="#f3f3f3", ec=INK, lw=0.8))
    ax.text((S.CARPORT[0] + S.CARPORT[2]) / 2, 120, "NEW DRIVEWAY", ha="center", fontsize=6.5)
    e0, e1, e2, e3 = S.ENTRY_COURT
    ax.add_patch(Rectangle((e0, e1), e2 - e0, e3 - e1, fc="#f3f3f3", ec=INK, lw=0.6))
    for b in S.ENTRY_WALLS:
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc="#999", ec=INK, lw=0.5))
    ax.text((e0 + e2) / 2, (e1 + e3) / 2, "ENTRY COURT\n24\" SEAT WALL", ha="center", va="center", fontsize=5)
    ax.plot([L[0], L[2]], [S.EDGE_OF_PAVEMENT] * 2, color=INK, lw=0.8)
    ax.text((L[0] + L[2]) / 2, -235, "LAUREL DRIVE (50' R/W, PUBLIC STREET)", ha="center", fontsize=10, weight="bold")
    cl = -300.0                                                         # street centreline, 25' from the line
    ax.plot([x0, x1], [cl, cl], color=INK, lw=0.8, ls=(0, (12, 4, 2, 4)))
    ax.text(L[0] + 40, cl + 5, "CENTERLINE OF LAUREL DRIVE", fontsize=5.5, va="bottom")
    Z.dim(ax, (1395, cl), (1395, 0), "25'-0\"\n(PL TO CL)", fs=6, rot=90)
    hy = -268.0                                                         # nearest public fire hydrant, off-sheet east
                                                                        # (pointer in the street, clear of the parkway)
    ax.add_artist(FancyArrow(415, hy, x0 + 8 - 415, 0, width=1.0, head_width=10, head_length=14, color=RED,
                             length_includes_head=True, zorder=5))
    ax.text(422, hy, "NEAREST PUBLIC FIRE HYDRANT (EXIST.): ±214' EAST OF THE EAST\n"
            "PROPERTY LINE, IN THE PARKWAY AT THE SW CORNER OF LAUREL DR AND\n"
            "GLENROSE AVE (THIS SIDE OF LAUREL; 34.20099 N, 118.14827 W). Distance from\nthe Assessor's map frontages (50' + 15.35' + 148.31' to Glenrose).",
            fontsize=5, color=RED, va="center", bbox=dict(fc="white", ec="none", pad=1, alpha=0.9))
    ax.text(L[0] + 20, S.EDGE_OF_PAVEMENT + 5, "EDGE OF PAVEMENT", fontsize=5)
    # trees and utilities
    trees = [(x, y, "EXIST. OLIVE (REMAIN)") for x, y in S.EXIST_TREES] + [
        (*S.PRIVACY_TREE, "NEW TREE (TOYON)"), (*S.FRONT_TREE, "NEW TREE (WESTERN REDBUD)")]
    for x, y, lab in S.REMOVED_TREES:                                   # removed for the driveway
        ax.plot([x - 14, x + 14], [y - 14, y + 14], color="#b03a2e", lw=1.0)
        ax.plot([x - 14, x + 14], [y + 14, y - 14], color="#b03a2e", lw=1.0)
        ax.text(x, y - 20, lab + "\nTO BE REMOVED", fontsize=4.5, ha="center", va="top", color="#b03a2e")
    for x, y, lab in trees:
        ax.add_patch(Circle((x, y), 30, fill=False, ec="#2e7d32", lw=0.8))
        ax.add_patch(Circle((x, y), 3, fc="#2e7d32", ec="none"))
        new = lab.startswith("NEW")                                     # new trees: label inside the lot, off the line
        ax.text(x, y + 36 if new else y - 38, lab, fontsize=6 if new else 5.5, ha="center",
                va="bottom" if new else "top", color="#2e7d32", zorder=5,
                bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9))
    _, z, utils = survey()
    for kind, pts in _SURF["walls"]:                                     # existing walls and chimney
        c, ls = ("#b03a2e", "--") if kind != "line" else ("#555", "-")
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=c, lw=1.4 if kind == "line" else 1.1, ls=ls)
    lead = dict(arrowstyle="-|>", color="#b03a2e", lw=0.6, mutation_scale=6)     # the burned house's leftovers
    box = dict(fc="white", ec="none", pad=0.8, alpha=0.9)
    ax.annotate("EXIST. CHIMNEY (DASHED BOX)\nTO BE REMOVED", (346, 700), (395, 700), fontsize=5.5, color="#b03a2e",
                va="center", arrowprops=lead, bbox=box, zorder=6)
    ax.annotate("EXIST. RETAINING WALL (DASHED)\nTO BE REMOVED", (330, 752), (395, 752), fontsize=5.5, color="#b03a2e",
                va="center", arrowprops=lead, bbox=box, zorder=6)
    ax.annotate("", (470, 575), (450, 740), arrowprops=lead, zorder=6)                  # its run under the house
    ax.text(S.LOT_X0 + 10, 300, "EXIST. RETAINING WALL AT THE\nEAST LINE (NEIGHBOR'S GRADE):\nTO REMAIN, NO EXCAVATION\n"
            "AT ITS BASE", fontsize=5, color="#555", va="center", rotation=90)
    for lab, (x, y) in utils.items():
        ax.add_patch(Rectangle((x - 5, y - 5), 10, 10, fc="white", ec="#1f5e9e", lw=0.8))
        ax.text(x + 9, y, lab, fontsize=5, color="#1f5e9e", va="center")
    blue = "#1f5e9e"                                                    # electric service, for SCE's site plan
    mx, my = S.W, S.METER_Y                                             # on the west wall, behind the side-yard gate
    ax.add_patch(Rectangle((mx, my - 10), 6, 20, fc=blue, ec=INK, lw=0.6, zorder=6))
    ax.plot([mx + 6, mx + 12, mx + 12], [my, my, 0], color=blue, lw=1.0, ls=(0, (6, 3)), zorder=5)   # conduit to the P/L
    ax.annotate("E  PROPOSED METER-MAIN (EXTERIOR, WEST WALL, BEHIND THE\nSIDE-YARD GATE: GATE UNLOCKED FOR SCE AND FIRE ACCESS):\n"
                "200A MAIN, 225A BUS, 120/240V 1-PHASE; UNDERGROUND SERVICE\nCONDUIT SIZED FOR 400A TO THE SCE SERVICE POINT (PER SCE)",
                (mx + 3, my), (mx - 258, 80), fontsize=5, color=blue, va="center",
                arrowprops=dict(arrowstyle="-|>", color=blue, lw=0.6, mutation_scale=6),
                bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9), zorder=7)
    Z.dim(ax, (mx + 6, my + 40), (L[2], my + 40), f"{ftin(L[2] - mx - 6)} TO P/L", fs=5, color=blue)
    Z.dim(ax, (mx + 122, 0), (mx + 122, my), f"{ftin(my)} TO P/L", fs=5, color=blue, rot=90)
    wmx, wmy = utils["WATER METER"]                                     # water: meter to the house's northwest corner
    ex, ey = S.W + 26, S.N + 60
    ax.plot([wmx, wmx, ex, ex, S.W + 6], [wmy + 5, 14, 14, ey, ey], color="#0a7d8c", lw=1.3, ls=(0, (9, 2, 2, 2)), zorder=5)
    ax.add_patch(Circle((S.W + 4, ey), 4, fc="#0a7d8c", ec=INK, lw=0.6, zorder=6))
    tag = dict(fontsize=5, va="center", bbox=dict(fc="white", ec="none", pad=0.8, alpha=0.9), zorder=7)
    ax.text(wmx + 22, -14, "W  NEW WATER SERVICE, 1\" MIN. (UPSIZED METER): BACKFLOW PREVENTER, FIRE\n"
            "SPRINKLER TEE, MAIN SHUTOFF; HAND DIG AT THE OLIVE'S ROOTS", color="#0a7d8c", va="top",
            **{k: v for k, v in tag.items() if k != "va"})
    scx, scy = utils["SEWER CLEANOUT"]                                  # sewer: house to the cleanout, then the lateral
    ax.plot([scx, scx], [S.N, scy + 5], color="#7a4a1e", lw=1.6, zorder=5)
    ax.annotate("", (scx, S.EDGE_OF_PAVEMENT - 28), (scx, scy - 5), zorder=5,
                arrowprops=dict(arrowstyle="-|>", color="#7a4a1e", lw=1.3, ls=(0, (6, 3)), mutation_scale=8))
    ax.text(scx + 8, 128, "S  NEW 4\" BUILDING SEWER,\n1/4\" PER FT, TO THE CLEANOUT", color="#7a4a1e", **tag)
    ax.text(scx + 8, -72, "S  EXIST. LATERAL TO THE 8\" CLAY\nMAIN IN LAUREL DR: ROUTE AND\nCONDITION TO BE VERIFIED BY CAMERA",
            color="#7a4a1e", **tag)
    ax.text(1212, 132, "G  NO GAS SERVICE\nOR METER (ALL-ELECTRIC)", color="#555", ha="right", **tag)
    for nm, (dx, dy) in S.DOWNSPOUTS.items():
        ax.add_patch(Circle((dx, dy), 4, fc="white", ec=blue, lw=1.1, zorder=6))
        ax.text(dx + 7, dy + 6, nm, fontsize=5, color=blue, va="center", zorder=7, bbox=dict(fc="white", ec="none", pad=0.4))
    px, py = utils["POWER POLE"]
    ax.text(px - 8, py - 22, "EXIST. SCE POWER POLE (SURVEY);\nAREA UNDERGROUNDING IN PROGRESS.\n"
            "NO TRANSFORMER ON THE SURVEY", fontsize=4.5, color=blue, ha="right", va="top",
            bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.9), zorder=7)
    hx = sum(next(w[3:5] for w in S.WALLS if w[0] == "bath|storage")) / 2
    ax.add_patch(Rectangle((hx - 21, S.S + 10), 42, 20, fc="white", ec=INK, lw=0.6))
    ax.text(hx, S.S + 34, "HEAT PUMP\nOUTDOOR UNIT", fontsize=4.5, ha="center", va="bottom")
    # existing grade at the corners, drainage away from the house
    for x, y in ((S.E, S.N), (S.W, S.N), (S.W, S.S), (S.E, S.S), (S.PORCH_X, S.N)):
        ax.text(x, y, f"  {z(x, y):.1f}", fontsize=5, color="#9a7b4f", ha="left", va="center")
    arr = dict(width=1.2, head_width=9, head_length=12, color="#1f5e9e", length_includes_head=True)
    for (ax_, ay), (dx, dy) in [((700, S.N - 10), (0, -60)), ((1000, S.N - 10), (0, -60)),
                                ((700, S.S + 45), (0, 50)), ((1000, S.S + 45), (0, 50)),
                                ((S.W + 10, 330), (60, 0)), ((S.W + 10, 540), (60, 0)),
                                ((S.E - 10, 560), (-50, 0))]:
        ax.add_artist(FancyArrow(ax_, ay, dx, dy, **arr))
    ax.text(1180, S.S + 120, "DRAINAGE: finished grade slopes away from\nthe house (6\" in 10', or 2% to drains or\n"
            "swales within 10', CRC R401.3); site\ndrainage per civil.", fontsize=5.5, color="#1f5e9e", va="top")
    # dimensions
    Z.dim(ax, (950, 0), (950, S.N), f"{ftin(S.N)}\n(20'-0\" req.)", fs=6.5, rot=90)
    Z.dim(ax, (950, S.S), (950, S.LOT_D), f"{ftin(S.LOT_D - S.S)} ({ftin(Z.REAR_REQ)} req.)", fs=6.5, rot=90)
    Z.dim(ax, (S.W, 430), (L[2], 430), f"{ftin(L[2] - S.W)}\n({ftin(Z.SIDE_REQ)} req.)", fs=6.5, rot=90)
    Z.dim(ax, (L[0], 485), (cx0, 485), f"{ftin(cx0 - L[0])}\n({ftin(Z.SIDE_REQ)} req.)", fs=6.5)
    dim_string(ax, [L[0], L[2]], L[3] + 25, fs=7)
    dim_string(ax, [0, L[3]], L[2] + 35, horiz=False, fs=7)
    ax.text(L[0] + 10, L[3] - 14, "PROPERTY LINE (S67°36'30\"E 113.00')", fontsize=5)
    ax.text((L[0] + L[2]) / 2, y0 + 8, "SITE PLAN   3/16\" = 1'-0\"", fontsize=12, weight="bold", ha="center")
    ax.annotate("", (S.W + 40, 120), (S.W + 40, 190), arrowprops=dict(arrowstyle="->", lw=1.5))
    ax.text(S.W + 48, 155, "PLAN NORTH", fontsize=6, va="center")
    import math
    az = math.radians(S.PLAN_NORTH_AZ)
    tx, ty = 1280, 100                                   # true north: plan north is ~22° east of true, so true
    ax.annotate("", (tx + 55 * math.sin(az), ty - 55 * math.cos(az)), (tx, ty),   # north leans toward plan west (+x)
                arrowprops=dict(arrowstyle="-|>", lw=1.2, color=INK))
    ax.text(tx - 6, ty + 8, "TRUE N", fontsize=6, ha="right")

    y = 22.9                                                            # site notes (right column)
    notes = ("SITE NOTES\n"
             "1. Lot lines, existing trees, utilities, spot\n   elevations and 1' contours (dashed) from\n"
             "   the owner's topographic survey.\n"
             "2. Finished floor elevation, grading and drainage\n   per civil (separate sheets).\n"
             "3. Eaves (dashed) 2'-6\"; the rear 2'-0\" so its gutter\n   stays within the 2'-6\" projection (LACC 22.110.090).\n"
             "4. West parkway olives protected during construction\n   (root zones); the dead maple and the east\n   parkway olive and ficus removed (County permit;\n   parkway sheet per civil, with Public Works).\n"
             "5. Ember-resistant zone under the eaves and 5' beyond\n   them; planting per the fuel modification plan (FM-1).\n"
             "6. Utilities: new water (W), building sewer (S) and\n   electric (E) lines as drawn, routes approximate,\n   final per the utilities. No gas service or meter\n   (all-electric); any old gas service is cut and\n   capped by the gas company. Call 811 first.\n"
             "7. Demolition: remove the remaining retaining wall and\n   chimney from the burned house (dashed red); asbestos\n"
             "   survey first if required (SCAQMD Rule 1403); fill\n   and grade per civil.\n"
             "8. The retaining wall along the east line holds the\n   neighbor's higher grade: protect it in place.\n"
             "9. Setbacks are to the FINISHED outside face of the\n   exterior walls (stucco), not the slab edge or framing;\n"
             "   front, rear and side margins are only 2-3 1/4\". Wall:\n   2x6, sheathing, 7/8\" stucco. Lay out the slab\n"
             "   and framing back from the drawn finished face. A\n   licensed surveyor stakes the corners and checks the\n"
             "   foundation forms against the setback lines before\n   the pour (form survey).\n"
             "10. Legal access: direct frontage on Laurel Drive, a\n   public street; no access easements needed.\n"
             "11. Parking: 2 covered spaces (carport), 8'-6\" x 18'-0\",\n   backing out over the driveway to the street.\n"
             "12. Not applicable: bike parking (single-family);\n   on-site access roads; septic and wells (public\n"
             "   sewer and water); no oak trees on the site.\n"
             "13. Fences: new 6' fences and gates as shown;\n   existing property-line fences and walls to remain.\n"
             "14. Site walls and steps: W1 new retaining wall\n   along the house's east face (per civil/\n   structural); W2 terrace wall, reclaimed\n   concrete. Grade between the front yard and the\n   west side yard at the fence per civil;\n   surfaces and walls per L-1 (site plan).\n"
             "15. Downspouts DS-1 to DS-4: sizes and discharge\n   on A-4.\n"
             "16. FIRE DEPARTMENT: Approved building address\n   numbers, building numbers or approved building\n"
             "   identification shall be provided and maintained so\n   as to be plainly visible and legible from the street\n"
             "   fronting the property. The numbers shall contrast\n   with their background, be Arabic numerals or\n"
             "   alphabet letters, and be a minimum of 4 inches high\n   with a minimum stroke width of 0.5 inch. Fire Code\n   505.1")
    fig.text(25.9 / W_IN, (y - 0.3) / H_IN, notes, fontsize=8, va="top", linespacing=1.35)
    return fig, ax


# ---- A-3 roof plan ---------------------------------------------------------------------------
def text_at(sh, label):
    for e in sh.msp.query("TEXT"):
        if e.dxf.text == label:
            return e.dxf.insert.x, e.dxf.insert.y
    return None


def roof_plan(pdf):
    fig = sheet("A-3", "ROOF PLAN")
    OV, cx0, cy0, cx1, cy1 = X.EAVE, *S.CARPORT
    x0, y0, x1, y1 = cx0 - 40, S.N - OV - 110, S.W + OV + 150, S.S + OV + 130
    ax = scaled_axes(fig, 1.2, 6.5, x0, y0, x1, y1)
    X0, X1, Y0, Y1 = S.E - OV, S.W + OV, S.N - OV, S.S + X.EAVE_REAR
    ax.add_patch(Rectangle((X0, Y0), X1 - X0, Y1 - Y0, fc="#e6e6e6", ec=INK, lw=1.6))
    ax.add_patch(MPoly(Z.FOOT, closed=True, fill=False, ec="#777", ls="--", lw=0.8))
    rx0, ry0, rx1, ry1 = S.CARPORT_ROOF
    ax.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fc="#f4f4f4", ec=INK, lw=1.0))
    wx, ry = X.WING_X, X.RIDGE_Y
    ax.plot([wx, wx], [Y0, Y1], color=INK, lw=1.2)                         # shed / gable line
    ax.plot([wx, X1], [ry, ry], color=INK, lw=1.8)                         # the wing's ridge
    ax.text(X1 - 8, ry - 6, "RIDGE", fontsize=7, ha="right")
    ax.text(wx + 6, Y0 + 45, "SHED WALL ABOVE THE GABLE:\nstep + kick-out flashing", fontsize=5.5)
    for xx in (470, 680):                                              # shed: down toward the rear
        ax.annotate("", (xx, Y1 - 30), (xx, Y0 + 40), arrowprops=dict(arrowstyle="->", lw=1.4))
        ax.text(xx + 8, (Y0 + Y1) / 2, "2:12\nDN", fontsize=8, va="center")
    for xx in (960, 1170):                                             # gable: down each way from the ridge
        ax.annotate("", (xx, Y1 - 30), (xx, ry + 12), arrowprops=dict(arrowstyle="->", lw=1.4))
        ax.annotate("", (xx, Y0 + 30), (xx, ry - 12), arrowprops=dict(arrowstyle="->", lw=1.4))
        ax.text(xx + 8, (ry + Y1) / 2 + 40, "2:12\nDN", fontsize=8, va="center")
        ax.text(xx + 8, (Y0 + ry) / 2, "2:12\nDN", fontsize=8, va="center")
    ax.annotate("", (cx0 + 10, (cy0 + cy1) / 2), (cx1 - 20, (cy0 + cy1) / 2), arrowprops=dict(arrowstyle="->", lw=1.2))
    ax.text((cx0 + cx1) / 2, (cy0 + cy1) / 2 + 14, "CARPORT ROOF\n1/2\":12 DN, away from house\nstanding-seam metal, double-lock",
            ha="center", fontsize=6.5)
    ax.plot([X0, X1], [Y1 + 4, Y1 + 4], color=INK, lw=2.5)                 # rear gutter
    for nm in ("DS-1", "DS-2", "DS-3"):
        gx = S.DOWNSPOUTS[nm][0]
        ax.add_patch(Circle((gx, Y1 + 4), 6, fc="white", ec=INK, lw=1.0))
        ax.text(gx, Y1 + 13, nm, fontsize=6.5, weight="bold", ha="center", va="bottom")
    ax.text(X1 - 14, Y1 + 26, "6\" GUTTER ALONG THE REAR EAVE, SLOPED TO THE DOWNSPOUTS (O); HIGH POINT AT THE SHED / GABLE LINE. "
            "SIZES AND DISCHARGE ON A-4", fontsize=6.5, ha="right", va="bottom")
    ax.text(X1 - 14, Y0 - 16, "WING'S STREET EAVE: NO GUTTER (drip edge to a gravel drip trench with a drain, per civil)",
            fontsize=6.5, ha="right")
    ax.plot([cx0 - 8, cx0 - 8], [S.CARPORT_ROOF[1], S.CARPORT_ROOF[3]], color=INK, lw=2.0)
    ax.text(cx0 - 14, (cy0 + cy1) / 2, "GUTTER", fontsize=5.5, rotation=90, ha="right", va="center")
    ax.add_patch(Circle((cx0 - 8, S.CARPORT_ROOF[3] - 6), 6, fc="white", ec=INK, lw=1.0))   # its downspout
    ax.text(cx0 - 20, S.CARPORT_ROOF[3] - 6, "DS-4", fontsize=6.5, weight="bold", ha="right", va="center")
    sh = S.build()
    sk = text_at(sh, "SKYLIGHT")                                        # the common bath's skylight: its dome in the
    sk = sk and (868.0, sk[1])                                          # rear-slope row, the tube angling a little
    hs = text_at(sh, '14" SKYLIGHT')                                    # the hall's: dome on the street slope,
    hs = hs and (hs[0], X.RIDGE_Y - S.HALL_DOME_DOWN)                   # 3' down the street slope
    h1 = (S.HALL_TUBE_1, S.HALL_TUBE_Y)                                 # the hall's first stretch: straight up, on the shed
    for lab, note, p in (("SKYLIGHT", "", sk),
                         ("HALL 1", "14\" TUBULAR SKYLIGHT (CLASS A),\nstraight up from the hall; 3'+\neast of the shed / gable line", h1),
                         ("RANGE", "RANGE HOOD CAP, EMBER-RESISTANT DAMPER: duct from the hood\ncabinet through the pantry soffit and attic; set the PV layout around it", text_at(sh, "HOOD DUCT")),
                         ("HALL", "14\" TUBULAR SKYLIGHT (CLASS A), centred in the hall; its tube\njogs 3' in the attic to a "
                          "dome on the street slope 3' below the\nridge (flashed into the panels, diverter upslope); out of the PV area", hs)):
        if p:
            ax.add_patch(Circle(p, 7, fc="white", ec=INK, lw=0.9))
            if note:
                mid = lab == "HALL 1"                                   # over its dome, clear of the shed / gable line
                ax.text(p[0] + (0 if mid else 10), p[1] + 10, note, fontsize=5.5, va="bottom", ha="center" if mid else "left")
    # plumbing vents: the guest ensuite's on the street slope (off the PV area), the rest in one cluster
    ax.add_patch(MPoly(pv_area(), closed=True, fill=False, ec="#1f5e9e", lw=1.0, ls="--"))
    ax.text(X0 + 48, Y1 - 50, "POTENTIAL SOLAR PV AREA (dashed): the south-facing planes, clear of the shed's high-edge\n"
            "setback, the ridge setback and the 36\" pathways at both ends (CRC R324.6); final layout per the solar design",
            fontsize=6.5, color="#1f5e9e")
    (ax0, ay0) = pv_area()[0]                                           # first array: its footprint only (the solar
    bw, bd = PV_BLOCK[0] * PV_PANEL[0], PV_BLOCK[1] * PV_PANEL[1]       # provider lays out the panels)
    ax.add_patch(Rectangle((ax0, ay0), bw, bd, fc="#1f5e9e", alpha=0.10, ec="#1f5e9e", lw=1.2, zorder=3))
    ax.text(ax0 + bw / 2, ay0 + bd / 2, "FUTURE PV ARRAY, ABOUT 10 kW\nBY OTHERS, SEPARATE PERMIT\n"
            "(footprint only; layout per the solar design)", fontsize=6.5, color="#1f5e9e", ha="center", va="center",
            weight="bold", zorder=4)
    px = S.face("kitchen|pantry", +1) + 24                              # its wiring: one flashed penetration just
    py = min(max(ay0 + bd / 2, S.face("south hall wall", +1) + 18), S.S_IN - 18)   # west of it, over the attic
    ax.add_patch(Rectangle((px - 5, py - 5), 10, 10, fc="white", ec="#1f5e9e", lw=1.2, zorder=5))
    ax.text(px + 10, py, "PV CONDUIT PENETRATION (one, flashed),\nover the pantry/laundry attic", fontsize=5.5,
            color="#1f5e9e", va="center", zorder=5)
    # penetrations: side by side across each slope (never one directly upslope of another), about 2' between
    # flashings; on the rear (solar) slope, one row at the gable's east end, the slope west of it left for PV
    # both groups stay west of the shed / gable transition: clear of the shed's rake overhang over the gable's
    # street slope (and the step flashing at the shed wall), and off the seam on the rear slope
    row = sk[1] if sk else 520.0
    vtrs = [(895.0, 320.0, "VTR-1", "VTR-1: guest ensuite (its own vent, on the street slope,\nout of the PV area; west of the shed's rake overhang)", "left"),
            (sk[0] + 76 if sk else 944.0, row, "VTR-2", "", None),
            (590.0, 612.0, "VTR-3", "VTR-3: kitchen sink (in the peninsula), its vent up the rear wall where\n"
             "the peninsula meets it, off the line below the range hood cap", "below")]
    caps = [(935.0, 320.0, "EXH", "EXHAUST CAP: guest ensuite fan, up through the\nceiling (ember-resistant, damper)", "right"),
            ((sk[0] + 38 if sk else 906.0), row, "EXH", "", None),
            ((sk[0] + 114 if sk else 982.0), row, "EXH-P", "", None)]
    for ex, ey, tag, lab, side in caps:
        ax.add_patch(Rectangle((ex - 6, ey - 6), 12, 12, fc="white", ec=INK, lw=1.2, zorder=5))
        ax.plot([ex - 6, ex + 6], [ey - 6, ey + 6], color=INK, lw=0.8, zorder=6)
    for vx, vy, tag, lab, side in vtrs:
        ax.add_patch(Circle((vx, vy), 6, fc="white", ec=INK, lw=1.2, zorder=5))
        ax.plot([vx - 6, vx + 6], [vy] * 2, color=INK, lw=0.8, zorder=6)
    lbl = dict(fontsize=5.5, zorder=6, bbox=dict(fc="white", ec="none", alpha=0.85, pad=1))
    for x, y, tag, lab, side in vtrs + caps:
        if side == "left":
            ax.text(x - 10, y + 4, lab, va="bottom", ha="right", **lbl)
        elif side == "right":
            ax.text(x + 10, y + 4, lab, va="bottom", **lbl)
        elif side == "below":
            ax.text(x + 10, y - 8, lab, va="top", **lbl)
        else:
            ax.text(x, y - 10, tag, fontsize=4.5, ha="center", va="top")
    if sk:
        ax.text(sk[0], sk[1] - 10, "SK", fontsize=4.5, ha="center", va="top")
        ax.text(sk[0] + 128, row + 4, "REAR-SLOPE ROW, one height, about 2' between flashings, nothing upslope or downslope\n"
                "of another; at the gable's east end, so the rear slope west of it stays clear for PV:\n"
                "EXH = common bath fan (the continuous whole-house fan); SK = 10\" tubular skylight (Class A),\n"
                "straight up from the bath; VTR-2 = common bath, laundry and primary bath (combined in the attic);\n"
                "EXH-P = primary bath fan (a short duct from the bath).\n"
                "Kept 3'+ west of the shed / gable transition", va="bottom", **lbl)
    ax.text(X1 - 40, S.N + 4, "PLUMBING VENTS (APPROX., FINAL PER PLUMBER): each\n6\" min. above the roof and 10' from or 3' above\n"
            "openable windows and air intakes", fontsize=5.5,
            ha="right", va="bottom")
    ax.text((X0 + wx) / 2, Y0 + 8, f"SHED'S HIGH EDGE AT THE STREET: TOP ~{ftin(Z.TOP)} ABOVE FINISHED FLOOR",
            fontsize=7, ha="center")
    ax.text(wx + 40, ry - 14, f"GABLE RIDGE: TOP ~{ftin(Z.RIDGE_TOP)}", fontsize=7, ha="left", va="center")
    ax.text((X0 + X1) / 2, Y1 - 24, f"LOW EDGE AT THE REAR: TOP OF ROOF ~{ftin(Z.REAR_TOP)} ABOVE FINISHED FLOOR",
            fontsize=7, ha="center")
    dim_string(ax, [X0, S.E, S.W, X1], Y0 - 30)
    dim_string(ax, [Y0, S.N, S.S, Y1], X1 + 40, horiz=False)
    ax.text((X0 + X1) / 2, y0 + 8, "ROOF PLAN   1/4\" = 1'-0\"", fontsize=12, weight="bold", ha="center")
    ax.text(X0, Y0 - 70, "STREET (PLAN NORTH)", fontsize=8, weight="bold")
    notes = ("ROOF NOTES\n"
             "1. Main roof at 2:12: a shed from the porch into the bedroom wing,\n"
             "   high at the street, and a gable over the rest of the wing.\n"
             "   Standing-seam metal roof panels, 24-gauge steel, double-lock\n"
             "   (mechanically seamed), concealed clips, dark gray (CRRC-rated\n"
             "   color), Class A listed assembly (CRC R905.10), over\n"
             "   high-temperature self-adhered underlayment, full deck.\n"
             "2. Sealed (unvented) attic, CRC R806.5: insulation at the roof deck;\n"
             "   NO attic or eave vents.\n"
             "3. Eaves 2'-6\" (the rear 2'-0\"), enclosed; dark metal fascia, drip edge.\n"
             "   See A-6 for fire-zone details (CRC R337).\n"
             "4. Rear gutter with noncombustible gutter guards (CRC R337.5.4);\n"
             "   downspouts DS-1 to DS-3, sizes and discharge on A-4. No gutter\n"
             "   on the wing's street eave: drip edge over a gravel drip trench.\n"
             "5. Roof framing, sheathing and connections per structural.\n"
             "6. Roof penetrations flashed per the panel maker (curbs or boots\n"
             "   between seams, diverters upslope), all outside the first PV array. Plumbing vents\n"
             "   (VTR): the guest ensuite's on the wing's street slope; the\n"
             "   kitchen's at the rear wall line; the baths and laundry on the\n"
             "   wing's rear slope. The hall has two skylights: the west one's\n"
             "   dome is on the street slope, the east one's on the shed.\n"
             "   Exhaust caps metal, ember-resistant, with dampers: the\n"
             "   range hood and all three bath fans through the roof (the common\n"
             "   bath's is the continuous whole-house fan, apart from its\n"
             "   skylight; the primary bath's straight up from the bath). No\n"
             "   wall caps. No dryer vent (ventless dryer).\n"
             "   Penetrations side by side across the slope, never one directly\n"
             "   upslope of another; about 2' between flashings; clear of the\n"
             "   eaves, ridge, the shed / gable transition and the shed's\n"
             "   rake overhang above the gable.\n"
             "7. Carport: attached open carport, its own roof at 1/2\":12 in\n"
             "   double-lock standing seam (Class A assembly, uplift-rated),\n"
             "   gutter on its east edge, downspout DS-4 (A-4).\n"
             "8. Solar: first array (about 10 kW) on the shed, footprint shown;\n"
             "   layout by the solar provider, separate permit. Mounted with\n"
             "   clamps on the standing seams (no roof penetrations).\n"
             "   Its conduit enters through the roof into the attic and\n"
             "   runs inside to the panel: none on the roof surface or\n"
             "   the exterior walls.\n"
             "9. Wind: severe downslope winds from the north / northeast\n"
             "   strike the shed's high street edge. Panel assembly uplift-\n"
             "   rated for the design wind speed, clip spacing per the maker\n"
             "   (closer at the eaves, rakes and corners); eave and carport\n"
             "   tie-downs per structural.")
    fig.text(27.0 / W_IN, 22.9 / H_IN, notes, fontsize=8.5, va="top", linespacing=1.35)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-3-roof-plan.png", dpi=80); plt.close(fig)


# ---- A-4 elevations ------------------------------------------------------------------------
MATERIALS = ("EXTERIOR MATERIALS AND COLORS\n"
             "1. Walls: 3-coat stucco (noncombustible), smooth\n"
             "   finish, color: warm off-white.\n"
             "2. Roof: standing-seam metal, Class A (A-3), color:\n"
             "   dark gray, the house and carport roofs matching.\n"
             "3. Fascia, drip edge, canopies, carport posts and\n"
             "   beam, fences and gates: metal, color: matte black.\n"
             "4. Porch walls and ceiling: wood-look fiber cement or\n"
             "   porcelain (noncombustible / ignition-resistant),\n"
             "   color: warm mid-brown wood tone. Front door: orange.\n"
             "   Window frames: black. Fences: aluminum privacy\n   fence (posts and panels), detail this sheet.\n"
             "5. Windows: dual-pane, one pane tempered (CRC R337.8);\n"
             "   punched street windows recessed 6\" (clerestory\n   band flush). See A-2 schedule.\n"
             "6. Eave soffits enclosed, no vents (A-6).\n"
             "7. Existing grade (dashed) is approximate, from the\n"
             "   survey with an assumed finished floor; finished\n"
             "   grades and floor elevation per civil.")


def grade_line(ax, side, ff):
    _, z, _ = survey()
    import numpy as np
    if side in ("north", "south"):
        y = S.N - 12 if side == "north" else S.S + 12
        us = np.arange(S.E - 60, S.W + 61, 12)
        h = (lambda u: u) if side == "north" else (lambda u: -u)
        pts = [(h(u), (z(u, y) - ff) * 12) for u in us]
    else:
        x = S.E - 12 if side == "east" else S.W + 12
        us = np.arange(S.N - 60, S.S + 61, 12)
        h = (lambda u: u) if side == "west" else (lambda u: -u)
        pts = [(h(u), (z(x, u) - ff) * 12) for u in us]
    pts.sort()
    lo = min(p[1] for p in pts)
    if ax is None:
        return lo
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#9a7b4f", lw=1.0, ls="--")
    ax.text(pts[0][0], pts[0][1] + 4, "EXIST. GRADE (APPROX.)", fontsize=5.5, color="#9a7b4f", va="bottom")
    if side in ("north", "south"):                                       # spot elevations at the wall ends
        spots = [(S.E, y), (S.W, y)]
    else:
        spots = [(x, S.N), (x, S.S)]
    for sx, sy in spots:
        u = h(sx) if side in ("north", "south") else h(sy)
        e = z(sx, sy)
        d = (e - ff) * 12
        ft, inch = divmod(round(abs(d)), 12)
        ax.plot([u], [d], marker="v", ms=4, color="#9a7b4f")
        ax.text(u, d - 5, f"EG {e:.1f}'\n({'-' if d < 0 else '+'}{ft}'-{inch}\")", fontsize=5, color="#9a7b4f",
                ha="center", va="top")
    return lo


FENCE_C = "#2b2d30"                                   # fences: matte black aluminum, like the carport


ELEV_DS = {"north": (), "south": (("DS-1", 4.0, 7), ("DS-2", 3.0, 7), ("DS-3", 3.0, 7), ("DS-4", 3.0, 7)),
           "east": (("DS-1", 4.0, -7), ("DS-4", 3.0, 7)), "west": (("DS-3", 3.0, 7),)}   # (tag, diameter, label offset)


def site_elements(ax, side, ff):
    """On an elevation: the finished grade at the walls and the 9' ceiling line (the fences, gates and walls
    are in the typical detail, fence_detail; the existing east-line retaining wall noted on the east)."""
    _, z, _ = survey()
    h = {"north": lambda x, y: x, "south": lambda x, y: -x, "east": lambda x, y: -y, "west": lambda x, y: y}[side]
    a, b = ((S.E, S.N), (S.W, S.N)) if side in ("north", "south") else ((S.E, S.N), (S.E, S.S))
    u0, u1 = sorted((h(*a), h(*b)))
    import site_grade as G                                               # finished grade 8" off the wall: the owner's
    q = {"north": lambda t: (t, S.N - 8), "south": lambda t: (t, S.S + 8), "east": lambda t: (S.E - 8, t),
         "west": lambda t: (S.W + 8, t)}[side]                           # target grades (L-1), the civil's to finalize
    t0, t1 = (S.E, S.W) if side in ("north", "south") else (S.N, S.S)
    fgp = sorted((h(t, t), (G.fg(*q(t)) - ff) * 12) for t in [t0 + 2 + i * (t1 - t0 - 4) / 90 for i in range(91)])
    ax.plot([p[0] for p in fgp], [p[1] for p in fgp], color="#9a7b4f", lw=1.6)
    ax.text(u1 + (18 if side == "west" else 6), fgp[-1][1] - 1, "FIN. GRADE AT THE WALL\n(TARGET; CIVIL GOVERNS)", fontsize=5, color="#9a7b4f", va="top")
    for nm, w, us in ELEV_DS[side]:                                      # gutters and downspouts
        dx, dy = S.DOWNSPOUTS[nm]
        top = 108.0 if nm == "DS-4" else Z.UNDER(S.S + X.EAVE_REAR) + 1
        foot = (G.fg(dx, dy) - ff) * 12
        u = h(dx, dy)
        if side == "south" and nm != "DS-4":                             # offset from the gutter back to the wall
            ax.add_patch(Rectangle((u - w / 2, foot), w, top - foot, fc="#2b2d30", ec=INK, lw=0.5, zorder=6))
        else:                                                            # seen edge-on, past the wall's corner
            ax.add_patch(Rectangle((u - w / 2, foot), w, top - foot, fc="#2b2d30", ec=INK, lw=0.5, zorder=6))
        ax.add_patch(Rectangle((u - w / 2 - 1.5, foot - 6), w + 3, 6, fc="#777", ec=INK, lw=0.6, zorder=6))   # boot
        ax.text(u + us, foot + (40 if side == "east" and nm == "DS-1" else 14), f"{nm}, {w:.0f}\" DIA.", fontsize=5.5, weight="bold", color=INK, zorder=7,
                ha="left" if us > 0 else "right", va="center", bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.9))
    if side == "south":
        zg = Z.UNDER(S.S + X.EAVE_REAR)
        ax.add_patch(Rectangle((h(S.W + X.EAVE, 0), zg), S.W - S.E + 2 * X.EAVE, 5, fc="#2b2d30", ec=INK, lw=0.6, zorder=5))
        ax.text(h(S.W - 60, 0), zg + 22, "6\" GUTTER WITH NONCOMBUSTIBLE GUARD", fontsize=5.5, ha="left", va="bottom")
    ax.plot([u0, u1], [M_CEIL, M_CEIL], color="#777", lw=0.6, ls=(0, (6, 4)))       # interior ceiling
    ax.text(u0 + 6, M_CEIL - 3, "INTERIOR CLG 9'-0\" (FLAT AREAS; SEE NOTES)", fontsize=4.5, color="#777", va="top")

    if side == "east":
        ax.text(h(0, S.S) - 40, -75, "The existing retaining wall at the east property line (A-1) is in the "
                "foreground of this view and not drawn: it remains.", fontsize=5.5, color="#555", va="top")


def fence_detail(fig, left_in, bottom_in):
    """Typical fence, gates and seat wall, in elevation at 1/4" = 1'-0" (locations on A-1)."""
    ax = scaled_axes(fig, left_in, bottom_in, -20, -40, 300, 270, scale=0.25)
    c, lw = FENCE_C, 0.8

    def slats(x0, x1, y0, h):                                            # solid aluminum privacy panels
        ax.add_patch(Rectangle((x0, y0), x1 - x0, h, fc="#55595e", ec="none", zorder=0))
    def post(x, y0, h):
        ax.add_patch(Rectangle((x - 2, y0), 4, h + 2, fc="#111", ec="#111"))
    def ground(x0, x1, y):
        ax.plot([x0 - 8, x1 + 8], [y, y], color=INK, lw=1.0)
    def title(x, y, s):
        ax.text(x, y - 8, s, fontsize=6, weight="bold", ha="center", va="top")
    y = 170.0                                                            # 6' fence run and the 4' side gate
    ground(0, 230, y)
    ax.add_patch(Rectangle((0, y), 144, 72, fc="none", ec=c, lw=lw)); slats(0, 144, y, 72)
    for x in (0, 72, 144):
        post(x, y, 72)
    title(72, y, "6' FENCE (TYP.), ALUMINUM POSTS 6' O.C. MAX")
    Z.dim(ax, (-12, y), (-12, y + 72), "6'-0\"", fs=5.5, rot=90)
    ax.add_patch(Rectangle((176, y + 2), 48, 70, fc="none", ec=c, lw=lw)); slats(176, 224, y + 2, 70)
    post(172, y, 72); post(228, y, 72)
    title(200, y, "4' GATE (WEST SIDE YARD)")
    y = 30.0                                                             # 14' carport gate and the seat wall
    ground(0, 290, y)
    post(-4, y, 76)
    ax.add_patch(Rectangle((0, y + 3), 168, 69, fc="none", ec=c, lw=lw)); slats(0, 168, y + 3, 69)
    ax.plot([4, 164], [y + 68, y + 9], color="white", lw=0.7, ls=(0, (4, 2)))   # cable brace, hinge top to latch bottom
    ax.add_patch(Circle((160, y + 2), 2.5, fc="white", ec=c, lw=0.8))   # wheel
    ax.text(-10, y + 40, "HINGE\nPOST", fontsize=4.5, ha="right", va="center", color=c)
    title(84, y, "14' CARPORT GATE: OWN HINGE POST, CABLE BRACE, WHEEL")
    ax.add_patch(Rectangle((196, y), 96, 22, fc="#ddd", ec=INK, lw=lw))
    ax.add_patch(Rectangle((194, y + 22), 100, 2, fc="#bbb", ec=INK, lw=lw))
    title(244, y, "24\" SEAT WALL (ENTRY COURT)")
    ax.text(-20, 268, "FENCES, GATES AND WALLS (TYPICAL)   1/4\" = 1'-0\"", fontsize=8.5, weight="bold", va="top")
    fig.text(left_in / W_IN, (bottom_in - 0.15) / H_IN,
             "Locations and heights on A-1. Fences and gates 6' above finished grade: aluminum privacy fence, "
             "aluminum posts and\nsolid panels, matte black to match the carport (noncombustible: they meet the house "
             "in the fire zone); posts and\nfootings sized for wind on a solid fence. The carport gate opens flat "
             "against the house wall on its own post, not hung\nfrom the stucco. Seat wall: concrete or block with a "
             "smooth cap, stucco to match the house.", fontsize=6.5, va="top")


def elevations(pdf):
    fig = sheet("A-4", "EXTERIOR\nELEVATIONS")
    ff = ff_elev()
    tmp = plt.figure()
    lims = {}
    for side in ("north", "south", "east", "west"):
        a = tmp.add_subplot()
        Z.elevation(a, side)
        lims[side] = (a.get_xlim(), a.get_ylim())
        a.remove()
    plt.close(tmp)
    slots = {"north": (0.9, 17.6), "south": (0.9, 11.4), "east": (0.9, 4.2), "west": (13.4, 4.2)}
    for side, (lx, by) in slots.items():
        (a0, a1), (b0, b1) = lims[side]
        row = ("east", "west") if side in ("east", "west") else (side,)    # side-by-side views share a bottom
        b0 = min([-70.0] + [grade_line(None, s, ff) - 30 for s in row])
        ax = scaled_axes(fig, lx, by, a0, b0, a1, b1, scale=3 / 16)
        Z.elevation(ax, side)
        ax.set_ylim(b0, b1)
        grade_line(ax, side, ff)
        site_elements(ax, side, ff)
    fence_detail(fig, 25.6, 2.2)
    fig.text(26.0 / W_IN, 22.9 / H_IN, MATERIALS, fontsize=8.5, va="top", linespacing=1.35)
    under = X.shed_vault_under(2 / 12)
    fig.text(26.0 / W_IN, 17.4 / H_IN, f"Heights are above finished floor (0'-0\").\nFinished floor: {ff:.2f}' "
             "(per the civil set, C-3).\nScale: 3/16\" = 1'-0\"\n\n"
             "CEILING HEIGHTS\n"
             "Flat ceilings 9'-0\" (bedroom wing, baths, hall,\nlaundry, pantry, reading nook, foyer); porch 9'-0\".\n"
             f"Great room (lounge, dining, kitchen) vaulted\nunder the roof, from about {ftin(under(S.S_IN))} at the rear\n"
             f"wall to about {ftin(under(S.N_IN))} at the street wall (A-5).\n\n"
             "GRADING (PER CIVIL)\n"
             "1. Finished floor, pad and site grading per the civil\n   sheets (C-3) and the soils report.\n"
             "2. Finished grade at the walls (solid tan line): the\n   owner's target grades; the civil sheets govern,\n   sloping away from the house (CRC R401.3). Weep\n   screed 4\" min. above earth, 2\" above paving.\n"
             "3. Pad: engineered fill (approx. 215 cu yd per civil);\n   compaction observed by the soils engineer.\n"
             "4. Site retaining walls W1 and W2 per A-1 and civil.\n"
             "5. Burned house's retaining wall and chimney removed;\n   east-line retaining wall to remain.", fontsize=8.5, va="top")
    X0, X1, Y0, Y1 = S.E - X.EAVE, S.W + X.EAVE, S.N - X.EAVE, S.S + X.EAVE_REAR      # roof area each one drains
    c0, d0, c1, d1 = S.CARPORT_ROOF
    shed, wing, car = (X.WING_X - X0) * (Y1 - Y0) / 144, (X1 - X.WING_X) * (Y1 - X.RIDGE_Y) / 144, (c1 - c0) * (d1 - d0) / 144
    boot = "Boot with cleanout at grade into 4\" solid pipe, to the {} drain line per the civil sheets"
    rows = [("DS-1", "Shed roof (rear gutter)", f"{shed:,.0f} sq ft", "4\" dia.", boot.format("rear")),
            ("DS-2", "Bedroom wing, rear slope", f"{wing / 2:,.0f} sq ft", "3\" dia.", boot.format("rear")),
            ("DS-3", "Bedroom wing, rear slope", f"{wing / 2:,.0f} sq ft", "3\" dia.", boot.format("rear")),
            ("DS-4", "Carport roof (east gutter)", f"{car:,.0f} sq ft", "3\" dia.", boot.format("courtyard"))]
    table(fig, 0.9, 3.5, "DOWNSPOUT SCHEDULE", ("TAG", "SERVES", "ROOF AREA", "SIZE", "TERMINATION"),
          (0.6, 2.3, 1.2, 0.9, 6.6), rows, fs=7.5)
    fig.text(0.9 / W_IN, 2.15 / H_IN, "Roof areas in plan, eaves included. Sized for about 3 in/hr of rain; the civil engineer confirms the rate, the sizes and "
             "the outlet. Metal gutters and downspouts, matte black.\nThe bedroom wing's street eave has no gutter: it drips onto a gravel strip (A-3).",
             fontsize=7.5, va="top", linespacing=1.35)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-4-elevations.png", dpi=80); plt.close(fig)


# ---- A-5 sections --------------------------------------------------------------------------
ASSEMBLIES = ("ASSEMBLIES (insulation values per the Title 24 report)\n"
              "R1 ROOF: standing-seam metal (Class A listed assembly) on\n"
              "   high-temperature self-adhered underlayment (2:12),\n"
              "   roof sheathing, framing per structural; R-19 min. spray\n"
              "   foam at the underside of the deck (unvented, CRC R806.5);\n"
              "   ignition barrier / thermal barrier where the attic is used.\n"
              "R2 VAULT: as R1 above the deck; R-30 in the rafter bays,\n"
              "   gypsum board on the framing (no attic).\n"
              "C1 CEILING (9'-0\"): 5/8\" gypsum board; sealed attic above.\n"
              "W1 EXTERIOR WALL: 7/8\" 3-coat stucco, weather barrier,\n"
              "   sheathing, 2x6 studs with R-19 min. cavity\n"
              "   insulation, 1/2\" gypsum board.\n"
              "W2 INTERIOR WALL: 2x4 (plumbing walls 2x6), gypsum both\n"
              "   sides; mineral wool sound insulation throughout.\n"
              "F1 FLOOR: concrete slab on grade over vapor retarder and\n"
              "   capillary break (CALGreen 4.505.2); foundation, slab\n"
              "   and footings per structural; floor level per civil.")


def o_head(o):
    """Head height of an opening (a door, or a cased opening with its dropped header)."""
    return o[5] if o[3] == "cased" and len(o) > 5 else (o[6] if len(o) > 6 else DOOR_H)


def section_cut(ax, cut, at, ff):
    """Section through the house: cut 'x' (plan x = at, looking east-west across y) or 'y'."""
    roof = X.roof_under(2 / 12)
    THK, OV, P, C = X.THK, X.EAVE, X.PLATE, M_CEIL
    OVB = X.EAVE_REAR if cut == "x" else OV                         # the far end: the rear eave on 'x' cuts
    if cut == "x":
        a, b = S.N, S.S
        und = lambda u: roof(at, u)                                     # noqa: E731
        brk = X.RIDGE_Y
    else:
        a, b = S.E, S.W
        und = lambda u: roof(u, at)                                     # noqa: E731
        brk = X.WING_X
    us = [a - OV, brk, b + OVB]
    ax.fill_between(us, [und(u) for u in us], [und(u) + THK for u in us], color="#555")       # roof
    for w0, w1 in ((a, a + S.EXT), (b - S.EXT, b)):                                         # exterior walls
        top = und(w0 if w0 == a else w1)
        ax.add_patch(Rectangle((w0, 0), S.EXT, top, fc="#bbb", ec=INK, lw=0.8))
    ax.add_patch(Rectangle((a - 12, -16), b - a + 24, 16, fc="#ddd", ec=INK, lw=0.8))        # slab + footings
    for f in (a, b - 12):
        ax.add_patch(Rectangle((f - 6, -40), 24, 24, fc="#ddd", ec=INK, lw=0.6, ls="--"))
    ax.text((a + b) / 2, -10, "SLAB ON GRADE (F1); FOUNDATION PER STRUCTURAL", fontsize=5.5, ha="center", va="center")
    vault = X.great_room_vault(to_outside=False)
    from shapely.geometry import Point as P_
    us_in = [u for u in range(int(a + S.EXT) + 3, int(b - S.EXT) - 2, 6)]
    def vaulted(u):
        pt = P_(at, u) if cut == "x" else P_(u, at)
        return vault.contains(pt)
    segs, cur = [], None
    for u in us_in:
        v = vaulted(u)
        if cur is None or cur[0] != v:
            cur = [v, u, u]; segs.append(cur)
        cur[2] = u
    for v, s0, s1 in segs:
        if v:
            ax.plot([s0, s1], [und(s0) - 1, und(s1) - 1], color=RED, lw=1.5)
            ax.text((s0 + s1) / 2, und((s0 + s1) / 2) - 14, "VAULTED CEILING (R2)", fontsize=5.5, ha="center",
                    color=RED, va="top")
        else:
            ax.plot([s0, s1], [C, C], color=INK, lw=1.5)
            att = [(u, und(u)) for u in range(int(s0), int(s1) + 1, 6)]
            ax.fill_between([p[0] for p in att], [C + 10] * len(att), [p[1] for p in att], color="#f3d9a6", alpha=.7)
            ax.text((s0 + s1) / 2, C + 14, "SEALED ATTIC", fontsize=5.5, ha="center", va="bottom")
            ax.text((s0 + s1) / 2, C - 6, "9'-0\" CLG (C1)", fontsize=5.5, ha="center", va="top")
    # interior walls cut by the section, and the glass in the exterior walls at the cut
    for name, axis, c, w0, w1, t in S.WALLS:
        if (axis == "x") == (cut == "x") and min(w0, w1) <= at <= max(w0, w1):
            v = vaulted(c + t)
            op = next((o for o in S.OPENINGS if o[0] == name and o[1] <= at <= o[2]), None)   # cut through an opening:
            z0 = 0 if op is None else (o_head(op))                                             # only its header
            ax.add_patch(Rectangle((c - t / 2, z0), t, ((und(c) - 1) if v else C) - z0, fc="#bbb", ec=INK, lw=0.6))
    walls = ("north", "south") if cut == "x" else ("east", "west")
    for o in S.OPENINGS:
        if o[0] in walls and o[1] <= at <= o[2] and o[3] in ("window", "slider", "door", "transom"):
            if o[3] in ("window", "transom"):
                sill, head = (o[4], o[5]) if len(o) > 4 else (30.0, 96.0)
            else:
                sill, head = 0.0, 96.0
            u0 = a if o[0] in ("north", "east") else b - S.EXT
            ax.add_patch(Rectangle((u0, sill), S.EXT, head - sill, fc="#bfe3f2", ec=INK, lw=0.6))
    lx0, lx1 = X.CLERESTORY_X
    if cut == "x" and lx0 <= at <= lx1:
        ax.add_patch(Rectangle((a, X.CLERESTORY_SILL), S.EXT, 36, fc="#bfe3f2", ec=INK, lw=0.6))
        ax.text(a + S.EXT + 4, X.CLERESTORY_SILL + 18, "CLERESTORY", fontsize=5.5, va="center")
    ax.plot([a - OV - 40, b + OVB + 40], [0, 0], color=INK, lw=1.2)
    ax.text(b + OVB + 45, 0, "FIN. FLOOR 0'-0\"", fontsize=6, va="center")
    ax.text(b + OVB + 45, P, f"PLATE {ftin(P)}", fontsize=6, va="center")
    if cut == "x":
        ax.text(a - OV - 40, und(a) + THK + 8, "STREET", fontsize=7, weight="bold")
        ax.text(b + OVB - 60, und(b) + THK + 8, "REAR", fontsize=7, weight="bold")
    _, z, _ = survey()
    gu = list(range(int(a - OV - 40), int(b + OVB + 41), 12))
    gz = [(z(at, u) if cut == "x" else z(u, at)) - ff for u in gu]
    ax.plot(gu, [g * 12 for g in gz], color="#9a7b4f", lw=1.0, ls="--")
    ax.text(gu[0], gz[0] * 12 + 4, "EXIST. GRADE (APPROX.)", fontsize=5.5, color="#9a7b4f", va="bottom")
    for tag, (u, zz) in {"R1": ((a + b) / 2 + 40, und((a + b) / 2 + 40) + THK + 6),
                         "W1": (a - 26, 50), "F1": ((a + b) / 2 - 120, -26)}.items():
        ax.text(u, zz, tag, fontsize=7, weight="bold", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=INK, lw=0.6))


M_CEIL = 108.0
SECTION_CUTS = [("A", "x", 600.0, "SECTION A: THROUGH THE LOUNGE AND KITCHEN (VAULTED)", (0.9, 16.4)),
                ("B", "x", 1010.0, "SECTION B: THROUGH THE GUEST ROOM, LOBBY AND DRESSING ROOM (GABLE)", (13.6, 16.4)),
                ("C", "y", 432.0, "SECTION C: ALONG THE LOBBY, LOOKING SOUTH", (0.9, 4.0))]   # also marked on A-2


def sections(pdf):
    fig = sheet("A-5", "BUILDING\nSECTIONS")
    ff = ff_elev()
    top = X.shed_vault_under(2 / 12)(S.N - X.EAVE) + X.THK + 30
    cuts = SECTION_CUTS
    for tag, cut, at, title, (lx, by) in cuts:
        a, b = (S.N, S.S) if cut == "x" else (S.E, S.W)
        ax = scaled_axes(fig, lx, by, a - X.EAVE - 50, -90, b + X.EAVE + 140, top)
        section_cut(ax, cut, at, ff)
        ax.text(a - X.EAVE - 40, -80, title + "   1/4\" = 1'-0\"", fontsize=9, weight="bold")
    fig.text(27.0 / W_IN, 22.9 / H_IN, ASSEMBLIES, fontsize=8.5, va="top", linespacing=1.35)
    fig.text(27.0 / W_IN, 15.0 / H_IN, "Section cuts: A at the lounge / kitchen, B at the guest room,\n"
             "C along the lobby (see A-2). Heights above finished floor;\nexisting grade approximate (survey, assumed "
             f"floor {ff:.1f}').", fontsize=8.5, va="top")
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-5-sections.png", dpi=80); plt.close(fig)


# ---- A-6 fire-zone details -------------------------------------------------------------------
R337 = [
    ("R337.5", "Roof", "Standing-seam metal, Class A listed assembly; eave and rake closures, ridge cap and the\n"
                       "shed / gable junction closed and sealed so embers can't get under the panels. Carport: the same."),
    ("R337.5.4", "Gutters", "Noncombustible gutter guards on all gutters."),
    ("R337.6", "Vents", "No attic or eave vents (sealed attic). Exhaust and hood terminations: listed\n"
                        "ember-resistant vents (ASTM E2886) or noncombustible 1/16\"-1/8\" mesh with dampers."),
    ("R337.7", "Exterior walls", "3-coat stucco (noncombustible). Porch cladding: noncombustible or\n"
                                 "ignition-resistant wood-look (fiber cement / porcelain)."),
    ("R337.7.5", "Eaves, soffits", "Enclosed soffits, noncombustible or ignition-resistant (fiber cement or metal);\n"
                                    "fascia dark metal. Porch ceiling the same."),
    ("R337.8.2", "Glazing", "Dual-pane, at least one tempered pane, all windows, doors, skylight, clerestory."),
    ("R337.8.3", "Exterior doors", "Noncombustible, ignition-resistant, or solid core at least 1-3/8\" thick."),
    ("R337.9", "Decks", "None. At-grade concrete landing and entry court only."),
    ("R337.10", "Carport, fences", "Carport roof Class A; framing within 5' of the house noncombustible\n"
                                    "or ignition-resistant. Fences and gates within 5' of the house noncombustible."),
    ("--", "Zone 0 (0-5')", "Noncombustible ground cover (gravel, pavers, concrete) within 5' of the house;\n"
                             "no bark mulch or plants against the walls."),
]

VH_NOTES = ("VERY HIGH FIRE HAZARD SEVERITY ZONE NOTES\n"
            "1. The use of paints, coatings, stains or other surface treatments is not an approved method of protection.\n"
            "2. Additional products approved for use in the Very High Fire Hazard Severity Zone are listed by the State Fire Marshal's\n"
            "   Building Materials Listing Program: https://www.fire.ca.gov/\n"
            "3. The County's Standard Construction Notes for the Very High Fire Hazard Severity Zone are part of these plans (sheet GN).\n"
            "   Nothing on these plans shall be construed as contrary to those notes or to CRC R337; where they differ, the notes\n"
            "   and the code govern.\n"
            "4. Every exterior product (roofing, vents, wall and soffit materials, glazing, doors) carries the listing or label the\n"
            "   code requires; keep the listings on site for the inspector.")


def detail_box(fig, left, bottom, w, h, title):
    ax = fig.add_axes([left / W_IN, bottom / H_IN, w / W_IN, h / H_IN])
    ax.set_xlim(0, w * 12); ax.set_ylim(0, h * 12); ax.set_aspect("equal"); ax.axis("off")
    ax.add_patch(Rectangle((0.5, 0.5), w * 12 - 1, h * 12 - 1, fill=False, ec=INK, lw=0.8))
    ax.text(4, 4, title, fontsize=8, weight="bold")
    return ax


def details(pdf):
    fig = sheet("A-6", "FIRE-ZONE\nDETAILS\n(CRC R337)")
    # 1. enclosed eave at the street wall (schematic, not to scale)
    ax = detail_box(fig, 0.9, 13.0, 7.5, 9.8, "1  ENCLOSED EAVE (NO VENTS)   NTS")
    ax.add_patch(Rectangle((60, 6), 9, 82, fc="#ccc", ec=INK))                       # wall up to the soffit
    ax.add_patch(MPoly([(10, 82), (69, 92), (69, 100), (10, 90)], closed=True, fc="#666", ec=INK))   # roof slab
    ax.add_patch(MPoly([(10, 82), (60, 90.5), (60, 88), (14, 80.5)], closed=True, fc="#e8d5b5", ec=INK))  # soffit
    ax.add_patch(Rectangle((8, 78), 4, 13, fc="#222", ec=INK))                        # fascia
    for txt, (x, y) in {"Standing-seam metal on\nself-adhered underlayment": (30, 104),
                        "Dark metal fascia\n+ drip edge": (2, 64), "Enclosed soffit, fiber cement\nor metal: NO VENTS": (14, 70),
                        "Stucco to the soffit,\nsealed at the joint": (72, 70), "Spray foam at the deck\n(sealed attic)": (72, 92)}.items():
        ax.text(x, y, txt, fontsize=7, va="top")
    # 2. wall base
    ax = detail_box(fig, 9.0, 13.0, 7.5, 9.8, "2  WALL BASE / WEEP SCREED   NTS")
    ax.add_patch(Rectangle((40, 30), 9, 70, fc="#ccc", ec=INK))
    ax.add_patch(Rectangle((10, 10), 70, 18, fc="#ddd", ec=INK))
    ax.plot([0, 40], [26, 26], color="#9a7b4f", lw=1.5)
    ax.plot([49, 90], [28, 28], color="#777", lw=3)
    for txt, (x, y) in {"Stucco on weather barrier": (52, 80), "Weep screed 4\" min. above earth,\n2\" min. above paving (CRC R703.7.2.1)": (52, 46),
                        "Gravel / pavers: noncombustible\n0-5' from the house": (2, 22), "Slab and footing\nper structural": (12, 18)}.items():
        ax.text(x, y, txt, fontsize=7, va="top")
    # 3. gutter
    ax = detail_box(fig, 17.1, 13.0, 7.5, 9.8, "3  REAR GUTTER   NTS")
    ax.add_patch(MPoly([(10, 70), (70, 80), (70, 86), (10, 76)], closed=True, fc="#666", ec=INK))
    ax.add_patch(Rectangle((60, 20), 9, 58, fc="#ccc", ec=INK))
    ax.add_patch(MPoly([(0, 60), (14, 60), (14, 72), (0, 72)], closed=True, fill=False, ec=INK, lw=1.4))
    ax.plot([0, 14], [74, 74], color=INK, lw=1, ls=":")
    for txt, (x, y) in {"Noncombustible gutter guard\n(CRC R337.5.4)": (2, 96), "Metal gutter + drip edge": (16, 62),
                        "Downspout into a boot at grade and\nsolid pipe (schedule on A-4)": (2, 50)}.items():
        ax.text(x, y, txt, fontsize=7, va="top")
    # 4. exhaust terminations: roof caps (range hood, bath fans); no wall caps
    ax = detail_box(fig, 25.2, 13.0, 7.3, 9.8, "4  EXHAUST TERMINATIONS   NTS")
    ax.text(4, 112, "4a ROOF CAP: range hood and all bath fans\n(common bath = continuous fan)", fontsize=7, va="top")
    ax.add_patch(MPoly([(4, 66), (84, 80), (84, 86), (4, 72)], closed=True, fc="#666", ec=INK))     # roof slab
    ax.add_patch(Rectangle((40, 40), 6, 44, fc="white", ec=INK, zorder=3))                          # duct through
    ax.add_patch(MPoly([(33, 84), (53, 84), (53, 91), (33, 91)], closed=True, fc="#999", ec=INK, zorder=4))  # cap
    ax.add_patch(MPoly([(34, 77.5), (52, 80.6), (52, 82), (34, 79)], closed=True, fc="#222", ec=INK, zorder=4))  # flashing
    ax.text(55, 92, "Listed ember-resistant roof cap\nwith back-draft damper\n(ASTM E2886)", fontsize=6.5, va="bottom")
    ax.annotate("Flashing", (36, 78.5), (8, 96), fontsize=6.5, arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.text(48, 46, "Duct up from the\nhood or fan", fontsize=6.5, va="center")
    ax.plot([2, 86], [36, 36], color=INK, lw=0.5, ls=":")
    ax.text(4, 33, "4b PLACEMENT (A-3): no wall caps. Caps side by\nside across the slope, about 2' between\n"
            "flashings, never directly upslope or downslope\nof another penetration; 3'+ from windows\n"
            "that open; clear of eaves, ridge and the\nshed / gable transition.", fontsize=7, va="top")
    table(fig, 0.9, 11.9, "WILDLAND-URBAN INTERFACE REQUIREMENTS (VERY HIGH FIRE HAZARD SEVERITY ZONE)",
          ("CRC", "ITEM", "THIS PROJECT"), (1.0, 1.6, 9.5), [(a, b, c) for a, b, c in R337], fs=7.5)
    fig.text(14.6 / W_IN, 12.0 / H_IN, VH_NOTES, fontsize=9.5, va="top", linespacing=1.5)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-6-fire-details.png", dpi=80); plt.close(fig)


def cover_view():
    """A clean exterior view of the 3D model (no controls), for the cover; skipped without Chrome."""
    import subprocess
    chrome = Path("/mnt/c/Program Files/Google/Chrome/Application/chrome.exe")
    html, png = S.RENDERS / "3d" / "house.html", OUT / "cover-3d.png"
    if not chrome.exists() or not html.exists():
        return png if png.exists() else None
    hook = "if (location.hash === '#touchwalk') startTouchWalk();"
    (cx, cy, cz), (tx, ty, tz) = (230, -330, 64), (760, 330, 80)
    src = html.read_text().replace(hook, hook + (
        "setTimeout(()=>{orbit.enabled=false;groups.labels.visible=false;gridGroup.visible=false;EDGE.visible=false;"
        "scene.traverse(o=>{if(o.isSprite||o.type==='ArrowHelper')o.visible=false;});"
        "document.getElementById('ui').style.display='none';document.getElementById('help').style.display='none';"
        "document.getElementById('day').value='80';document.getElementById('hour').value='16.5';placeSun();"
        f"camera.position.set({cx}*IN,{cz}*IN,{-cy}*IN);orbit.target.set({tx}*IN,{tz}*IN,{-ty}*IN);"
        f"camera.lookAt({tx}*IN,{tz}*IN,{-ty}*IN);}},50);"))
    tmp = html.with_name("_cover.html")
    tmp.write_text(src)
    win = lambda p: subprocess.run(["wslpath", "-w", str(p)], capture_output=True, text=True).stdout.strip()  # noqa: E731
    subprocess.run([str(chrome), "--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                    "--window-size=1600,900", "--force-device-scale-factor=2", "--virtual-time-budget=15000", f"--screenshot={win(png)}",
                    "file:///" + win(tmp).replace("\\", "/") + "#roof"], capture_output=True)
    tmp.unlink()
    return png if png.exists() else None


# ---- A-7 attic and loads plan ---------------------------------------------------------------
RING_GAP = 20.0                                       # gym rings: 20" apart, side by side across the swing
RING_OFF = 36.0                                       # their centre 3' off the west wall (outer ring ~2'-2" from it)
WHITE = dict(fc="white", ec="none", alpha=0.85, pad=1.5)   # label backing over the A-7 highlights
STORE_H = 48.0                                        # attic storage: at least 4' from the 9' ceiling to the roof's underside


def loads():
    """Where the special loads sit (plan inches): ring points, storage strip, air handler platform, PV."""
    gx0, gx1 = S.face("lounge|gym", +1), S.face("gym|ensuite", -1)
    gy0, gy1 = S.N_IN, S.face("bedroom hall wall", -1)
    cx = gx1 - RING_OFF                                 # a ring lane along the west (ensuite) wall, leaving the
    cy = gy0 + 68.0                                     # east side clear for a rack; a little toward the street so
                                                        # the swing (about 3'-6" each way) stays clear of the door
    rings = [(cx - RING_GAP / 2, cy), (cx + RING_GAP / 2, cy)]
    wy0 = S.face("south hall wall", +1)
    dx = S.face("bath|wic", +1)
    ahu = (dx, wy0, dx + 75.0, wy0 + 41.0)                  # platform over the primary dressing room, beside the
                                                        # hatch, near the gable's ridge (the wing's tallest attic):
                                                        # short line set to the rear condenser, quiet over a closet
    # decked storage where the attic is at least STORE_H above the ceiling (about 3' clear after the framing and
    # the deck's foam): under the shed, the gym's band from 2' off the street wall south across the hall; under
    # the gable, a strip along the ridge for the wing's length
    sy1 = X.Sth - (STORE_H + 108.0 - X.PLATE) / (2 / 12)
    store = (gx0, S.N_IN + 24.0, gx1, sy1)
    rh = (X.Sth - X.N) / 2 - (STORE_H + 108.0 - X.PLATE) / (2 / 12)
    ridge = (X.WING_X, X.RIDGE_Y - rh, S.W_IN, X.RIDGE_Y + rh)
    foyer = (S.E_IN, S.PORCH_Y + S.EXT, S.face("foyer wall", -1), S.FOYER_WALL_END)
    return dict(gym=(gx0, gy0, gx1, gy1), rings=rings, ahu=ahu, store=store, ridge=ridge, pv=pv_area(), foyer=foyer)


PV_PANEL = (44.6, 67.8 * 12 / (12 ** 2 + 2 ** 2) ** 0.5)   # a ~430 W panel, portrait: width; length in plan
PV_BLOCK = (6, 4)                                          # the first array: columns x rows (24 panels, ~10 kW)


def pv_area():
    """Outline of the potential PV area (plan inches): the south-facing planes, clear of the shed's high-edge
    setback, the ridge setback and the pathways at both ends."""
    X0, X1, Y1 = S.E - X.EAVE + 36, S.W + X.EAVE - 36, S.S + X.EAVE_REAR
    return [(X0, S.N + 24), (X.WING_X, S.N + 24), (X.WING_X, X.RIDGE_Y + 18), (X1, X.RIDGE_Y + 18), (X1, Y1), (X0, Y1)]


def loads_plan(pdf):
    fig = sheet("A-7", "ATTIC AND\nSTRUCTURAL\nLOADS PLAN")
    sh = build_doc()
    x0, y0, x1, y1 = S.CARPORT[0] - 20, S.N - 120, S.W + 125, S.S + 110
    ax = scaled_axes(fig, 0.9, 9.6, x0, y0, x1, y1)
    Z.draw_dxf(ax, sh.doc, x0, y0, x1, y1)
    for art in ax.lines + ax.collections + ax.patches + ax.texts:      # plan as a faint background
        try:
            art.set_alpha(0.25)
        except Exception:
            pass
    L = loads()
    sx0, sy0, sx1, sy1 = L["store"]
    ax.add_patch(Rectangle((sx0, sy0), sx1 - sx0, sy1 - sy0, fc="#f3d9a6", ec="#b07a2a", lw=1.2, alpha=0.6, hatch="..",
                           zorder=4))
    rx0, ry0, rx1, ry1 = L["ridge"]
    ax.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fc="#f3d9a6", ec="#b07a2a", lw=1.2, alpha=0.6, hatch="..",
                           zorder=4))
    ax.text((sx0 + sx1) / 2, S.N - 30, "ATTIC STORAGE (hatched): 20 PSF LIVE LOAD, PLYWOOD DECKED (note 2)\n"
            f"under the shed: over the gym from {ftin(sy0 - S.N_IN)} off the street wall and across the hall;\n"
            f"under the gable: a {ftin(ry1 - ry0)} strip along the ridge (clear of the air handler, hatch, walkway and skylight tubes)",
            fontsize=7, ha="center", zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8))
    fx0, fy0, fx1, fy1 = L["foyer"]                                     # storage over the foyer's flat ceiling
    ax.add_patch(Rectangle((fx0, fy0), fx1 - fx0, fy1 - fy0, fc="#f3d9a6", ec="#b07a2a", lw=1.2, alpha=0.6, hatch="..",
                           zorder=4))
    ax.text((fx0 + fx1) / 2, fy1 + 4, "FOYER STORAGE\nABOVE 9' CLG\n(note 6)", fontsize=5.5, ha="center", va="bottom",
            zorder=6, bbox=WHITE)
    a0, b0, a1, b1 = L["ahu"]
    ax.add_patch(Rectangle((a0, b0), a1 - a0, b1 - b0, fc="#cfe0f3", ec="#1f5e9e", lw=1.4, zorder=5))
    ax.text((a0 + a1) / 2, (b0 + b1) / 2, "AIR HANDLERS\nON PLATFORM\n~330 LB", fontsize=6, ha="center", va="center",
            zorder=6)
    hx0, hy = S.HATCH_X, (S.face("bedroom hall wall", +1) + S.face("south hall wall", -1)) / 2
    ax.plot([S.face("lounge|gym", +1), S.W_IN], [hy, hy], color="#8e44ad", lw=1.4, ls=(0, (8, 4)), zorder=5)
    ax.text(S.face("lounge|gym", +1) + 6, hy + 4, "HALL CENTRELINE: KEEP CLEAR FOR RECESSED LIGHTS (note 7)",
            fontsize=6, color="#8e44ad", va="bottom", zorder=6, bbox=WHITE)
    ax.add_patch(Rectangle((hx0, hy - 15), 54, 30, fill=False, ec=INK, lw=1.2, ls="--", zorder=5))
    ax.text(hx0 + 27, hy - 18, "ATTIC LADDER (30\" x 54\")", fontsize=6, ha="center", va="top", zorder=6, bbox=WHITE)
    ax.add_patch(Circle((S.HALL_TUBE, S.HALL_TUBE_Y), 8, fill=False, ec=INK, lw=1.2, ls="--", zorder=5))
    ax.text(S.HALL_TUBE, S.HALL_TUBE_Y - 12, "14\" SKYLIGHT TUBE (insulated;\njogs 3' toward the street to its dome)", fontsize=5.5, ha="center",
            va="top", zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8))
    ax.add_patch(Circle((S.HALL_TUBE_1, S.HALL_TUBE_Y), 8, fill=False, ec=INK, lw=1.2, ls="--", zorder=5))
    ax.text(S.HALL_TUBE_1, S.HALL_TUBE_Y - 12, "14\" SKYLIGHT TUBE\n(insulated; straight up)", fontsize=5.5, ha="center",
            va="top", zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8))
    for rx, ry in L["rings"]:
        ax.add_patch(Circle((rx, ry), 5, fc=RED, ec=INK, lw=0.8, zorder=7))
    (r0x, r0y), (r1x, r1y) = L["rings"]
    gx0, gy0, gx1, gy1 = L["gym"]
    ax.text((r0x + r1x) / 2, r0y - 12, "2 GYM RING POINTS\n500 LB EACH (CONCENTRATED)", fontsize=6.5, ha="center",
            va="top", color=RED, zorder=7, bbox=WHITE)
    n = len(ax.texts)
    dim_string(ax, [gx0, r0x, r1x, gx1], gy0 + 16, color=RED, fs=6)
    dim_string(ax, [gy0, r0y, gy1], gx0 + 16, horiz=False, color=RED, fs=6)
    for t in ax.texts[n:]:                                              # legible over the storage hatch
        t.set_bbox(WHITE); t.set_zorder(7)
    pv = L["pv"]
    ax.add_patch(MPoly(pv, closed=True, fill=False, ec="#2e7d32", lw=1.2, ls="-.", zorder=4))
    ax.text(pv[0][0] + 8, pv[-1][1] - 10, "FUTURE SOLAR PV AREA ON THE ROOF (dash-dot): allow ~3-4 PSF dead load", fontsize=6.5,
            color="#2e7d32", va="top", zorder=6)
    mx = [o for o in S.OPENINGS if o[0] == "pantry|laundry" and o[3] == "bifold"]
    ax.text(712, 585, "HEAT PUMP WATER\nHEATER, 80 GAL\n(~900 LB FULL, ON SLAB)", fontsize=5.5, ha="center", va="center",
            zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8))
    ax.text((S.E + S.W) / 2, y0 + 8, "ATTIC AND LOADS PLAN   1/4\" = 1'-0\"", fontsize=12, weight="bold", ha="center")
    notes = ("LOAD NOTES (for the structural engineer and truss designer)\n"
             "1. Gym ring points: two eye bolts 20\" apart, about 3' off the west\n"
             "   (ensuite) wall, a little toward the street; rings swinging street-\n"
             "   to-hall. The east side of the room stays clear for a rack.\n"
             "   The pair may shift toward the street or the hall to suit the\n"
             "   framing, keeping: 20\" apart (centre to centre); their centre\n"
             "   at least 3' off the west wall; at least 4'-6\" from the street\n"
             "   wall; and the swing clear of the gym door.\n"
             "   500 lb concentrated at each, dynamic: blocking across several\n"
             "   trusses or joists with framing connectors; through-bolted forged\n"
             "   eye bolts with plate washers.\n"
             "2. Attic storage: 20 psf live load on the decked areas shown\n"
             "   (hatched), wherever the roof's underside is at least 4' above\n"
             "   the ceiling: under the shed (over the gym and across the\n"
             "   hall) and a strip along the gable's ridge, over the hall.\n"
             "   Light storage only. Open-web (or attic-frame) trusses there,\n"
             "   so the storage runs continuously rather than in 2' bays.\n"
             "3. Air handlers (main + primary suite): on a platform beside\n"
             "   the attic hatch, near the ridge, over the primary dressing\n"
             "   room (short line sets to the rear outdoor unit; condensate\n"
             "   to the laundry's drains), with a 30\" walkway, light and\n"
             "   outlet (mechanical code).\n"
             "4. Future solar: on the roof plane, clear of the fire setbacks\n"
             "   (A-3); include its dead load in the roof design.\n"
             "5. Heat pump water heater: Rheem ProTerra 80 gal (XE80T10HS45U1)\n   or equal, per the Title 24 report; on the slab in\n   the mechanical closet.\n"
             "6. Vaulted great room: no attic and no loads above the ceiling,\n"
             "   except the foyer: a flat 9' ceiling (joists spanning east wall\n"
             "   to foyer wall) with a decked storage space above it, 20 psf\n"
             "   live load, about 4'-0\" to 5'-6\" clear to the roof's underside;\n"
             "   reached by a flush access panel in the drywall face above the\n"
             "   foyer's open (dining-room) end.\n"
             "7. Bedroom hall ceiling: keep the hall's centreline free of\n"
             "   blocking, strongbacks, ducts and pipes, so recessed lights\n"
             "   fit between the trusses along it (clear of the hatch, smoke\n"
             "   alarm and return grille). Run the duct trunk to one side.\n"
             "   Two 14\" skylights sit on it: one mid-way along the first\n"
             "   stretch, its tube straight up through the shed roof (keep\n"
             "   the storage decking clear of it), and one in the last spot,\n"
             "   near the end, its tube jogging toward the street in the\n"
             "   attic (two elbows) to its dome.")
    fig.text(27.0 / W_IN, 22.9 / H_IN, notes, fontsize=8.5, va="top", linespacing=1.35)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-7-attic-loads.png", dpi=80); plt.close(fig)


# ---- A-0 cover -------------------------------------------------------------------------------
def cover(pdf):
    """Cover: the 3D street view top left with three columns under it (sheet index; scope and project team;
    deferred submittals), and a right column for the site and the code (location map, project data, code
    analysis, general notes)."""
    fig = sheet("A-0", "COVER SHEET,\nPROJECT DATA,\nCODE ANALYSIS")
    fig.text(0.9 / W_IN, 23.0 / H_IN, "ACOSTA RESIDENCE", fontsize=30, weight="bold", va="top")
    fig.text(0.9 / W_IN, 22.0 / H_IN, "New single-family residence, Eaton Fire rebuild  ·  220 Laurel Dr, Altadena CA 91001",
             fontsize=13, va="top")
    img = cover_view()
    if img:
        a = fig.add_axes([0.9 / W_IN, 9.2 / H_IN, 20.6 / W_IN, 11.6 / H_IN]); a.axis("off")
        a.imshow(plt.imread(img)); a.set_title("3D massing, from the street (for reference)", fontsize=8, loc="left")
    # under the view: sheet index | scope of work and project team | deferred submittals
    sheets = [("A-0", "Cover, vicinity map, project data,\ncode analysis"), ("A-1", "Site plan"),
              ("A-2", "Floor plan, door and window schedules"), ("A-3", "Roof plan"), ("A-4", "Exterior elevations"),
              ("A-5", "Building sections"), ("A-6", "Fire-zone details (CRC R337)"),
              ("A-7", "Attic and structural loads plan"),
              ("A-8", "Aging-in-place details"),
              ("GN", "County standard construction notes and\nVHFHSZ requirements"),
              ("S-", "Structural (by the structural engineer)"), ("C-", "Grading, drainage, parkway (by the civil)"),
              ("T-24", "Energy compliance (CF1R), solar-ready"), ("CALGreen", "Green building checklist")]
    table(fig, 0.9, 8.2, "SHEET INDEX", ("SHEET", "TITLE"), (1.1, 5.6), sheets, fs=8)
    scope = ("SCOPE OF WORK\n"
             "New one-story, all-electric single-family residence\n(4 bedrooms, 3 baths) with an attached open carport,\n"
             "replacing the house destroyed in the Eaton Fire.\nDemolition of the remaining retaining wall and\n"
             "chimney, grading and drainage per civil, new\ndriveway, utilities (water, sewer, electric; no gas).\n"
             "Fire sprinklers throughout.")
    fig.text(8.1 / W_IN, 8.3 / H_IN, scope, fontsize=9, va="top", linespacing=1.4)
    team = ("PROJECT TEAM\n"
            "Owner: Richard Acosta\n"
            "Plans prepared by: Richard Acosta, owner\n"
            "Structural engineer: ____________________\n"
            "Civil engineer: ____________________\n"
            "Energy consultant: ____________________\n"
            "Fire sprinkler designer: ____________________")
    fig.text(8.1 / W_IN, 4.4 / H_IN, team, fontsize=9, va="top", linespacing=1.5)
    deferred = [("1", "Fire sprinkler plans and calculations\n(NFPA 13D), before the final foundation\ninspection"),
                ("2", "Roof truss drawings and calculations\n(truss manufacturer), reviewed by the\nengineer of record"),
                ("3", "Solar PV (future, separate permit): not\nrequired for fire rebuilds (EO N-29-25);\nthe house is solar-ready (Energy Code 110.10)")]
    table(fig, 15.3, 8.2, "DEFERRED SUBMITTALS", ("#", "ITEM"), (0.4, 5.8), deferred, fs=8)
    # right column: the site and the code
    vicinity_map(fig, 22.1, 22.6, 10.3, 6.6)
    data = [("Address / APN", "220 Laurel Dr, Altadena CA 91001 · APN 5832-003-027 (lot 27)"),
            ("Zoning", "R-1-7500 · Altadena CSD · Disaster Recovery Permit (non-like-for-like)"),
            ("Fire zone", "Very High Fire Hazard Severity Zone"),
            ("Lot", f"{Z.LOT_W_FT:.2f}' x {Z.LOT_D_FT:.2f}' = {Z.LOT_AREA:,.0f} sq ft"),
            ("Floor area", f"{Z.HOUSE:,.0f} sq ft (to outside of walls)"),
            ("Porch / carport", f"{Z.PORCH:,.0f} / {Z.CARPORT:,.0f} sq ft"),
            ("Lot coverage", f"{Z.COVER:,.0f} sq ft ({Z.COVER / Z.LOT_AREA:.1%}); limit {Z.LIMIT:,.0f} (Altadena CSD)"),
            ("Height", f"1 story, ~{ftin(Z.TOP)} above finished floor (30' limit)"),
            ("Bedrooms / baths", "4 / 3"), ("Parking", "2 covered (carport)")]
    y = table(fig, 22.1, 15.3, "PROJECT DATA", ("ITEM", "PROJECT"), (1.9, 8.4), data, fs=8)
    code = [("Codes", "2025 California Residential, Building, Electrical, Mechanical,\nPlumbing, Energy, Fire and "
                      "Green Building Standards Codes, with the solar/battery\nexemption for fire rebuilds "
                      "(Executive Order N-29-25); LA County Title 26"),
            ("Occupancy", "R-3 single-family dwelling; U open carport (attached)"),
            ("Construction", "Type V-B; automatic fire sprinklers throughout (NFPA 13D)"),
            ("Fire zone", "VHFHSZ: wildland-urban interface construction, CRC R337 (A-6)"),
            ("Energy", "All-electric; Title 24 Part 6 by the energy consultant; solar PV and battery\nnot required for fire rebuilds (EO N-29-25): solar-ready (110.10), mounting\nattachments installed with the roof, panels later (separate permit)"),
            ("Green building", "CALGreen mandatory measures (checklist)")]
    y = table(fig, 22.1, y - 0.6, "CODE ANALYSIS", ("ITEM", "PROJECT"), (1.9, 8.4), code, fs=8)
    gen = ("GENERAL NOTES\n"
           "1. Work shall comply with the codes listed and the conditions of approval.\n"
           "2. Do not scale drawings; dimensions govern. Verify on site.\n"
           "3. Structural, civil and energy documents govern their own scope.\n"
           "4. Special inspections and structural observation per the structural engineer.\n"
           "5. Smoke and CO alarms per A-2; fire sprinklers per the deferred submittal.")
    fig.text(22.1 / W_IN, (y - 0.5) / H_IN, gen, fontsize=9, va="top", linespacing=1.5)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-0-cover.png", dpi=80); plt.close(fig)


VICINITY = Path(__file__).resolve().parent / "vicinity_roads.json"   # OpenStreetMap streets around the site
SITE_LL = (34.20121, -118.14921)                                      # 220 Laurel Dr (lat, lon)
VIC_LABELS = {"Lincoln Avenue": "LINCOLN AVE", "Fair Oaks Avenue": "FAIR OAKS AVE",
              "North Lake Avenue": "LAKE AVE", "West Altadena Drive": "ALTADENA DR",
              "West Loma Alta Drive": "LOMA ALTA DR", "East Mariposa Street": "MARIPOSA ST",
              "West Laurel Drive": "LAUREL DR", "Glenrose Avenue": "GLENROSE AVE", "Olive Avenue": "OLIVE AVE",
              "West Las Flores Drive": "LAS FLORES DR", "North Marengo Avenue": "MARENGO AVE"}
VIC_ANCHORS = {"LAUREL DR": (-150.0, 75.0), "LAS FLORES DR": (-170.0, -20.0),   # the site's own streets are
               "GLENROSE AVE": (120.0, 40.0), "OLIVE AVE": (-215.0, -40.0)}     # labelled near it (metres)


def vicinity_map(fig, left_in, top_in, width_in, height_in):
    """Street-level vicinity map (true north up), the site starred; streets from OpenStreetMap."""
    import json
    import math
    data = json.loads(VICINITY.read_text())
    lat0, lon0 = SITE_LL
    kx, ky = 111320 * math.cos(math.radians(lat0)), 111320.0
    xy = lambda la, lo: ((lo - lon0) * kx, (la - lat0) * ky)  # noqa: E731
    a = fig.add_axes([left_in / W_IN, (top_in - height_in) / H_IN, width_in / W_IN, height_in / H_IN])
    hw = 950.0                                                           # half-width shown, metres
    hh = hw * height_in / width_in
    a.set_xlim(-hw, hw); a.set_ylim(-hh, hh); a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
    for s in a.spines.values():
        s.set_color(INK); s.set_linewidth(0.8)
    best, segs = {}, {}
    for name, cls, pts in data["ways"]:
        q = [xy(la, lo) for la, lo in pts]
        major = cls != "residential"
        a.plot([p[0] for p in q], [p[1] for p in q], color="#444" if major else "#aaa", lw=1.6 if major else 0.6,
               solid_capstyle="round", zorder=2 if major else 1)
        lab = VIC_LABELS.get(name)
        if lab in VIC_ANCHORS:
            segs.setdefault(lab, []).extend(zip(q, q[1:]))
        elif lab:                                                        # label each named street once, on its
            inside = [p for p in q if abs(p[0]) < hw * 0.97 and abs(p[1]) < hh * 0.85]   # longest visible piece
            if len(inside) >= 2:
                ln = sum(math.dist(u, v) for u, v in zip(inside, inside[1:]))
                if ln > best.get(lab, (0,))[0]:
                    best[lab] = (ln, inside)
    places = [(lab, q[len(q) // 2 - 1], q[len(q) // 2]) for lab, (_, q) in best.items()]
    for lab, ss in segs.items():                                         # local streets: the piece nearest
        ax_, ay_ = VIC_ANCHORS[lab]                                      # their anchor
        u, v = min(ss, key=lambda s: math.dist(((s[0][0] + s[1][0]) / 2, (s[0][1] + s[1][1]) / 2), (ax_, ay_)))
        places.append((lab, u, v))
    for lab, u, v in places:
        ang = math.degrees(math.atan2(v[1] - u[1], v[0] - u[0]))
        ang = ang - 180 if ang > 90 else ang + 180 if ang < -90 else ang
        a.text((u[0] + v[0]) / 2, (u[1] + v[1]) / 2, lab, fontsize=7,
               rotation=ang, rotation_mode="anchor", ha="center", va="center", color=INK, zorder=4,
               weight="bold" if lab == "LAUREL DR" else "normal", bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.85))
    a.plot([0], [0], marker="*", ms=16, color=RED, mec="white", mew=0.8, zorder=5)
    a.annotate("SITE\n220 LAUREL DR", (0, 0), (-470, -270), color=RED, fontsize=7.5, weight="bold", zorder=6,
               arrowprops=dict(arrowstyle="-", color=RED, lw=0.8), bbox=dict(fc="white", ec="none", pad=1))
    nx, ny = hw - 110, hh - 260                                          # true-north arrow
    a.annotate("", (nx, ny + 170), (nx, ny), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2), zorder=6)
    a.text(nx, ny + 185, "N", ha="center", va="bottom", fontsize=8, weight="bold", zorder=6)
    a.plot([hw - 80 - 402.3, hw - 80], [-hh + 90] * 2, color=INK, lw=2, zorder=6)   # 1/4 mile scale bar
    a.text(hw - 80 - 201, -hh + 120, "1/4 MILE", ha="center", va="bottom", fontsize=6, zorder=6,
           bbox=dict(fc="white", ec="none", pad=0.6))
    fig.text(left_in / W_IN, (top_in + 0.1) / H_IN, "VICINITY MAP", fontsize=10, weight="bold")
    fig.text(left_in / W_IN, (top_in - height_in - 0.08) / H_IN,
             "Altadena, unincorporated Los Angeles County. Streets " + data["source"].split(",")[0] + ".",
             fontsize=6.5, va="top")


EQUIPMENT = [
    ("EQ-1", "Heat pump water heater", "Mechanical closet, on the slab", "80 gal; about 24\" dia. x 6'-3\";\n240V, 30A circuit",
     "Rheem ProTerra XE80T10HS45U1 or equal (NEEA Tier 4, JA13);\nseismic straps, pan and drain, T&P relief piped per code"),
    ("EQ-2", "Heat pump, outdoor unit", "Rear yard, on a pad at the\nrear wall", "36,000 Btu/h (3 tons) nominal\nat 47\u00b0F",
     "Make and model: ____________________\nMin. SEER2 14.3, EER2 10.5, HSPF2 7.5"),
    ("EQ-3", "Air handler, main house", "Sealed attic, on a platform by\nthe attic ladder", "Matched to EQ-2 per\nManual S",
     "Make and model: ____________________\nMERV 13 filter; drain pan with float switch"),
    ("EQ-4", "Air handler, primary suite", "Same platform", "Slim ducted, matched to EQ-2",
     "Make and model: ____________________\nDrain pan with float switch"),
    ("EQ-5", "Whole-house exhaust fan", "Common bath ceiling", "105 cfm, continuous", "Continuous-rated, 1.0 sone max., HVI-listed"),
]


# ---- A-2 floor plan --------------------------------------------------------------------------
def floor_plan(pdf):
    fig = sheet("A-2", "FLOOR PLAN,\nDOOR & WINDOW\nSCHEDULES")
    sh = build_doc()
    rms = rooms(sh)
    x0, y0, x1, y1 = S.CARPORT[0] - 20, S.N - 150, S.W + 135, S.S + 145
    ax = scaled_axes(fig, 0.9, 9.4, x0, y0, x1, y1)
    Z.draw_dxf(ax, sh.doc, x0, y0, x1, y1)

    # dimension strings: openings, walls, overall (north and south); walls and overall (west, east)
    for pts, at, horiz, _ in S.plan_dim_strings():
        dim_string(ax, pts, at, horiz=horiz)

    # door tags (circles) on the side the door doesn't swing to; window tags (hexagons) outside
    dsched = []
    placed = [(S.HALL_TUBE, S.HALL_TUBE_Y), (S.HALL_TUBE_1, S.HALL_TUBE_Y)]   # keep tags off the hall skylights
    for i, o in enumerate(doors(), 1):
        minus, plus = sides(o)
        a, b = room_at(rms, *minus), room_at(rms, *plus)
        if o[0] in S.EXT_WALLS:
            pt = plus if outward(o[0]) > 0 else minus
            pt = (pt[0] + (pt[0] - (o[1] + o[2]) / 2 if S.wall_info(o[0])[0] == "y" else 0) * 0, pt[1])
        else:
            swing = o[5] if len(o) > 5 else 1
            pt = minus if swing > 0 else plus
        along_x = S.wall_info(o[0])[0] == "x"
        other = plus if pt == minus else minus           # clear of other tags: this side, then the other side
        tries = [pt, other] + [(pt[0] + d, pt[1]) if along_x else (pt[0], pt[1] + d)   # then 20" steps either way
                               for n in range(1, 8) for d in (20 * n, -20 * n)]
        pt = next(p for p in tries if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 >= 18 ** 2 for q in placed))
        placed.append(pt)
        ax.add_patch(Circle(pt, 8, fc="white", ec=INK, lw=0.8, zorder=5))
        ax.text(*pt, str(i), fontsize=6.5, ha="center", va="center", zorder=6)
        w = 36.0 if o[0] == "porch front" else o[2] - o[1]    # front door 3'-0" in its opening
        ext = o[0] in S.EXT_WALLS
        if o[3] == "slider":
            h, typ = 96.0, "Sliding glass door"
        elif o[3] == "bifold":
            h, typ = (o[6] if len(o) > 6 else DOOR_H), "Bifold"
        elif o[3] == "pocket":
            h, typ = DOOR_H, "Pocket"
        elif o[3] == "pair":
            h, typ = (o[6] if len(o) > 6 else DOOR_H), "Pair, hinged"
        else:
            h, typ = DOOR_H, "Hinged"
        names = " / ".join(dict.fromkeys(n for n in (a, b) if n != "EXTERIOR")) or "-"
        if names == "LOBBY" and o[3] == "bifold":
            names = "LOBBY / LINEN CLOSET"
        if ext:
            names += " (exterior)"
        notes = []
        if o[3] == "slider":
            notes.append("Dual-pane tempered glazing (CRC R308.4.1, R337.8.2); weatherstripped")
        elif ext:
            notes.append("Solid core 1-3/8\"+ or noncombustible (CRC R337.8.3); weatherstripped")
            if o[0] == "porch front":
                notes.append("glass lite, if any, dual-pane tempered")
        if o[3] == "pocket" and "PANTRY" in names:
            notes.append("Pocket frame; its pocket runs past the pantry | laundry wall, which stops at the frame (no tee)")
        if "MECH" in names:
            typ += ", louvered"
            notes.append("Free area per the water heater maker; 6'-8\" leaf, drywall above")
        dsched.append((str(i), names, f"{ftin(w)} x {ftin(h)}", typ, textwrap.fill("; ".join(notes), 95)))

    groups = {}
    for wall, a, b, sill, head, kind in windows():
        key = (round(b - a, 1), round(head - sill, 1), round(sill, 1), kind)
        groups.setdefault(key, []).append((wall, a, b, sill, head, kind))
    letters = iter("ABCDEFGHJKLMNP")
    wsched = []
    for key, items in groups.items():
        L = next(letters)
        rms_here = []
        for wall, a, b, sill, head, kind in items:
            o = (wall, a, b)
            minus, plus = sides(o)
            out = outward(wall) if wall in S.EXT_WALLS else 1
            inside = minus if out > 0 else plus
            outside = plus if out > 0 else minus
            rm = room_at(rms, *inside) if kind != "clerestory" else "LOUNGE"
            if kind == "interior":
                rm = f"{room_at(rms, *minus)} / {room_at(rms, *plus)}"
            rms_here.append(rm)
            if kind == "clerestory":
                outside = ((a + b) / 2 + 40, outside[1])
            elif any(d[0] == wall and d[1] < b and a < d[2] for d in doors()):   # transom over a door:
                along = 30.0                                                     # beside the door's tag
                outside = (outside[0], outside[1] + along) if S.wall_info(wall)[0] == "y" else (outside[0] + along, outside[1])
            pts = [(outside[0] + 9 * dx, outside[1] + 9 * dy) for dx, dy in
                   ((1, 0), (0.5, 0.87), (-0.5, 0.87), (-1, 0), (-0.5, -0.87), (0.5, -0.87))]
            ax.add_patch(MPoly(pts, closed=True, fc="white", ec=INK, lw=0.8, zorder=5))
            ax.text(*outside, L, fontsize=6.5, ha="center", va="center", zorder=6)
        w, h, sill, kind = key
        op, note = window_type(rms_here[0], w, h, sill, kind)
        where = ", ".join(dict.fromkeys(r.title() for r in rms_here))
        wsched.append((L, str(len(items)), where, f"{ftin(w)} x {ftin(h)}", ftin(sill), op, note))

    # smoke (SD) and combination smoke / carbon monoxide (SD/CO) alarms
    def alarm(x, y, lab):
        ax.add_patch(Circle((x, y), 7, fc="white", ec=RED, lw=1.0, zorder=5))
        ax.text(x, y, lab, fontsize=4.5, ha="center", va="center", color=RED, zorder=6)
    hall_y = (S.face("bedroom hall wall", +1) + S.face("south hall wall", -1)) / 2
    # bedroom alarms on the ceiling just inside each door, 30" in, over the latch-side jamb: over 3' from a
    # ceiling fan's blade tips and from the supplies (by the windows); the guest's over 3' from the ensuite door
    hn, hs = S.face("bedroom hall wall", -1) - 30, S.face("south hall wall", +1) + 30
    for x, y in ((778.5, hn), (939.5, hn), (1103.0, hn), (1128.0, hs + 12)): # gym, guest, office, primary (by the nook)
        alarm(x, y, "SD")
    alarm(S.HATCH_X - 10, hall_y - 15, "SD/\nCO")           # one, mid-lobby: within 21' of every bedroom door;
                                                             # off the centreline, clear of its lights
    ax.text(S.HATCH_X + 27, hall_y + 15, "EQ-3, EQ-4: AIR HANDLERS ABOVE (SEALED ATTIC)", fontsize=5,
            ha="center", va="bottom", color=INK)
    for x, y in ((560, 360), (430, 560), (610, 470)):
        pass
    for tag, cut, at, _, _ in SECTION_CUTS:                             # section cuts (A-5)
        # bubbles out past the dimension strings; the line through the house only, so it never crosses their text
        if cut == "x":
            p0, p1, a0, a1 = (at, S.N - 131), (at, S.S + 131), (at, S.N), (at, S.S)
        else:
            p0, p1, a0, a1 = (S.E - 62, at), (S.W + 118, at), (S.E, at), (S.W, at)
        ax.plot([a0[0], a1[0]], [a0[1], a1[1]], color=INK, lw=0.7, ls=(0, (14, 4, 3, 4)), zorder=4)
        for q in (p0, p1):
            ax.add_patch(Circle(q, 11, fc="white", ec=INK, lw=0.9, zorder=6))
            ax.text(q[0], q[1] + 3, tag, fontsize=6.5, weight="bold", ha="center", va="center", zorder=7)
            ax.text(q[0], q[1] - 5, "A-5", fontsize=4.5, ha="center", va="center", zorder=7)
    hx = sum(next(w[3:5] for w in S.WALLS if w[0] == "bath|storage")) / 2
    for tag, x, y in (("EQ-1", 689.25, 583.0), ("EQ-2", hx, S.S + 40), ("EQ-5", 849.0, 513.0)):
        ax.text(x, y, tag, fontsize=5, weight="bold", ha="center", va="center", zorder=8,
                bbox=dict(boxstyle="square,pad=0.25", fc="white", ec=INK, lw=0.7))
    ax.text(585, 445, "VAULTED CEILING\n(LOUNGE, DINING, KITCHEN)", fontsize=6, ha="center", color="#555")
    ax.text((S.E_IN + S.face("foyer wall", -1)) / 2, S.FOYER_WALL_END - 8, "9'-0\" FLAT CLG,\nSTORAGE ABOVE",
            fontsize=4.5, ha="center", va="top", color="#555")
    ax.text((S.E + S.W) / 2, y0 + 6, "FLOOR PLAN   1/4\" = 1'-0\"", fontsize=12, weight="bold", ha="center")
    ax.annotate("", (S.W + 40, S.N - 110), (S.W + 40, S.N - 60), arrowprops=dict(arrowstyle="->", lw=1.5))
    ax.text(S.W + 48, S.N - 85, "PLAN\nNORTH\n(STREET)", fontsize=7, va="center")

    # notes and legend (right of the plan)
    notes = (
        "GENERAL NOTES\n"
        "1. Dimensions are to wall centrelines; exterior walls to\n   the outside face of framing + finish (8\" walls).\n"
        "2. Walls: exterior 2x6 with sheathing and stucco;\n   interior 2x4; plumbing walls 2x6.\n"
        "3. Ceilings 9'-0\" unless noted. The lounge, dining and\n   kitchen are vaulted under the roof (see sections); the foyer\n   has a flat 9'-0\" ceiling with storage above (A-7).\n"
        "4. Doors 8'-0\" high unless noted; interior doors solid\n   core. Exterior doors and glazing per CRC R337 (VHFHSZ).\n"
        "5. All exterior glazing dual-pane with at least one tempered\n   pane (CRC R337.8.2.1). Fully tempered where noted\n   (CRC R308.4).\n"
        "6. Bedroom windows meet emergency escape: 5.7 sq ft net\n   clear, 20\" min width, 24\" min height, sill 44\" max\n   (CRC R310).\n"
        "7. Smoke alarms: hard-wired, interconnected, battery\n   backup, at least 3' from bathroom doors (CRC R314),\n   supply registers and ceiling fan blade tips (NFPA 72).\n   Combination smoke / CO alarms outside the sleeping areas.\n"
        "8. All-electric: heat pump HVAC (air handlers in the sealed\n   attic; outdoor unit at the rear wall), heat pump water\n   heater (HPWH) in the mechanical closet. Whole-house\n   ventilation by a continuous exhaust fan. Sizes and\n   models: equipment schedule (EQ tags).\n"
        "9. Fire sprinklers throughout (NFPA 13D); plans by the\n   sprinkler designer (deferred submittal).\n"
        "10. Attic access in the hall: insulated, gasketed pull-down\n   ladder, 30\" x 54\" opening (passes the air handler), 30\" min\n   headroom above (CRC R807.1).\n"
        "11. Furniture not shown; closets, cabinets and fixtures\n   shown for reference.\n"
        "12. Primary bath and primary bedroom: doorways 32\" min net\n   clear with the door at 90 degrees; blocking for grab bars\n   at the primary bath's toilet and shower (CRC aging-in-place\n   provisions). Details on A-8.\n")
    fig.text(27.0 / W_IN, 22.9 / H_IN, notes, fontsize=8.5, va="top", linespacing=1.35)
    lg = fig.add_axes([27.0 / W_IN, 6.3 / H_IN, 5.5 / W_IN, 3.0 / H_IN]); lg.axis("off")
    lg.set_xlim(0, 55); lg.set_ylim(-6, 24)
    lg.text(0, 23, "LEGEND", fontsize=9, weight="bold", va="top")
    lg.add_patch(Circle((3, 16), 1.6, fc="white", ec=INK)); lg.text(3, 16, "1", fontsize=6, ha="center", va="center")
    lg.text(7, 16, "Door tag (see door schedule)", fontsize=8, va="center")
    hx = [(3 + 1.8 * dx, 11 + 1.8 * dy) for dx, dy in ((1, 0), (0.5, .87), (-.5, .87), (-1, 0), (-.5, -.87), (.5, -.87))]
    lg.add_patch(MPoly(hx, closed=True, fc="white", ec=INK)); lg.text(3, 11, "A", fontsize=6, ha="center", va="center")
    lg.text(7, 11, "Window tag (see window schedule)", fontsize=8, va="center")
    lg.add_patch(Circle((3, 6), 1.6, fc="white", ec=RED)); lg.text(3, 6, "SD", fontsize=4.5, ha="center", va="center", color=RED)
    lg.text(7, 6, "Smoke alarm (SD), smoke / CO alarm (SD/CO)", fontsize=8, va="center")
    lg.plot([0.5, 5.5], [1.5, 1.5], ls="--", color=INK, lw=0.8)
    lg.text(7, 1.5, "Overhead: canopy, attic hatch, skylights", fontsize=8, va="center")
    lg.plot([0.5, 5.5], [-3.5, -3.5], ls=(0, (6, 2, 1, 2)), color=INK, lw=0.8)
    lg.add_patch(Circle((5.5, -3.5), 1.4, fc="white", ec=INK, clip_on=False))
    lg.text(5.5, -3.5, "A", fontsize=5, ha="center", va="center", weight="bold")
    lg.text(9, -3.5, "Section cut (sections on A-5)", fontsize=8, va="center")

    # schedules (below the plan)
    import json                                                          # the same rows, for the plan DXF's schedules
    (OUT / "schedules.json").write_text(json.dumps({"doors": dsched, "windows": wsched}, indent=1, ensure_ascii=False)
                                        + "\n", encoding="utf-8")
    table(fig, 0.9, 9.0, "DOOR SCHEDULE", ("TAG", "LOCATION", "SIZE (W x H)", "TYPE", "NOTES"),
          (0.45, 2.6, 1.15, 1.6, 6.2), dsched, fs=7)
    table(fig, 13.4, 9.0, "WINDOW SCHEDULE", ("TAG", "QTY", "LOCATION", "SIZE (W x H)", "SILL", "OPERATION", "NOTES"),
          (0.45, 0.45, 2.3, 1.15, 0.6, 2.0, 4.2), wsched, fs=7)
    table(fig, 13.4, 5.2, "EQUIPMENT SCHEDULE (ALL-ELECTRIC)", ("TAG", "EQUIPMENT", "LOCATION", "SIZE", "MANUFACTURER / MODEL, MINIMUM RATINGS"),
          (0.55, 2.2, 2.5, 2.5, 4.9), EQUIPMENT, fs=7)
    fig.text(13.4 / W_IN, 2.65 / H_IN, "Equipment to match the Title 24 report (CF1R); an equal must meet its ratings. Heating and cooling loads and "
             "duct design per ACCA Manuals J, S and D by the mechanical\ncontractor. Manufacturers' installation instructions on site for the inspector.",
             fontsize=7, va="top", linespacing=1.35)
    pdf.savefig(fig)
    Z.save_png(fig, OUT / "A-2-floor-plan.png", dpi=80)
    plt.close(fig)


# ---- A-8 aging-in-place details --------------------------------------------------------------
BLK, BLK_LO, BLK_HI = "#e0a050", 32.0, 39.25           # grab-bar blocking band above the floor (CRC aging in place)


def aging_in_place(pdf):
    """The code's aging-in-place provisions (CRC R327 in the 2022 / County 2023 edition, R328 in the 2025):
    the complying bath and bedroom, their doorways, the grab-bar blocking and the control heights."""
    fig = sheet("A-8", "AGING-IN-PLACE\nDETAILS")
    m0, b1 = S.face("utility|bath", +1), S.face("bath|wic", -1)
    y0, gy = S.face("south hall wall", +1), S.S_IN - S.SHOWER_D
    # 1. enlarged plan of the suite
    x0, x1, yb, yt = m0 - 14, S.W + 8, S.HALL_S - 60, S.S + 26
    ax = scaled_axes(fig, 1.0, 12.6, x0, yb, x1, yt, scale=0.5)
    Z.draw_dxf(ax, build_doc().doc, x0, yb, x1, yt)
    wy = (y0 + 60 + gy) / 2                                              # the toilet's centreline
    d, iy, hx = 3.5, gy + S.SHOWER_HALF_W, b1 - S.SHOWER_ENTRY          # half wall: its shower face and its free end
    for x, y, w, h in ((m0 - d, y0 + 60, d, gy - y0 - 60), (m0 - d, iy, d, S.S_IN - iy),          # toilet, shower walls
                       (m0, S.S_IN, b1 - m0, d), (b1, iy, d, S.S_IN - iy), (m0, gy + 0.5, hx - m0, 1.5)):   # and the half wall
        ax.add_patch(Rectangle((x, y), w, h, fc=BLK, ec=INK, lw=0.6, zorder=30))
    e0, e1 = S.SUITE_ENTRY
    for wall in ("bath|wic", "suite|primary"):
        c = next(w[2] for w in S.WALLS if w[0] == wall)
        ax.text(c, (e0 + e1) / 2, "32\" MIN\nNET CLEAR", fontsize=6.5, weight="bold", color=RED, ha="center",
                va="center", zorder=8, bbox=dict(fc="white", ec=RED, lw=0.6, pad=1.5))
    _, h0, h1 = next(o for o in S.OPENINGS if o[0] == "hall end")[:3]    # the bedroom's door, from the hall
    ax.text(S.HALL_END, (h0 + h1) / 2, "32\" MIN\nNET CLEAR", fontsize=6.5, weight="bold", color=RED, ha="center",
            va="center", zorder=8, bbox=dict(fc="white", ec=RED, lw=0.6, pad=1.5))
    hn, hs = S.face("bedroom hall wall", +1), S.face("south hall wall", -1)
    dim_string(ax, [hn, hs], S.HATCH_X - 20, horiz=False, color=RED)# the hall's clear width
    for (x, y), n in (((m0 + 34, wy - 6), "2"), ((m0 + 38, gy - 6), "3"), ((m0 + 14, iy + 12), "4"),
                      (((m0 + b1) / 2, S.S_IN - 22), "5"), ((b1 - 14, iy + 10), "6")):
        ax.add_patch(Circle((x, y), 4, fc="white", ec=INK, lw=0.9, zorder=8))
        ax.text(x, y, n, fontsize=8, weight="bold", ha="center", va="center", zorder=9)
    fig.text(1.0 / W_IN, 12.2 / H_IN, "1  PRIMARY SUITE, THE COMPLYING BATHROOM AND BEDROOM   1/2\" = 1'-0\"",
             fontsize=10, weight="bold", va="top")
    fig.text(1.0 / W_IN, 11.92 / H_IN, "Orange: solid blocking in the walls. Numbers: the elevations below. "
             "All rooms are on the entry level; no steps between them.", fontsize=8, va="top")

    # 2-6. wall elevations with the blocking band
    def wall(left, n, title, width, items, notes=(), top=108.0):
        a = scaled_axes(fig, left, 5.4, -6, -22, width + 6, S.CEIL + 14 if hasattr(S, "CEIL") else 122, scale=0.5)
        a.add_patch(Rectangle((0, 0), width, top, fc="white", ec=INK, lw=1.4))
        a.add_patch(Rectangle((0, BLK_LO), width, BLK_HI - BLK_LO, fc=BLK, ec=INK, lw=0.8, hatch="///", alpha=0.85))
        for kind, u, z, w, h, lab in items:
            a.add_patch(Rectangle((u, z), w, h, fc="#bfe3f2" if kind == "glass" else "white" if kind == "solid" else "none",
                                  ec=INK, lw=0.9, ls="--" if kind == "dash" else "-", zorder=4))
            a.text(u + w / 2, z + h / 2, lab, fontsize=6, ha="center", va="center", zorder=5)
        dim_string(a, [0, width], -14, fs=6.5)
        a.text(width / 2, 114, "9'-0\" CEILING" if top == 108 else "", fontsize=5.5, ha="center", va="center", color="#777")
        fig.text((left + 0.25) / W_IN, 5.3 / H_IN, f"{n}  {title}   1/2\" = 1'-0\"", fontsize=8.5, weight="bold", va="top")
        fig.text((left + 0.25) / W_IN, 5.05 / H_IN, "\n".join(notes), fontsize=7.5, va="top", linespacing=1.35)
    wc_w = gy - y0 - 60                                                  # vanity's end to the half wall
    wall(0.75, 2, "TOILET WALL", wc_w, [("solid", wc_w / 2 - 9, 0, 18, 30, "TOILET")],
         ("Behind the toilet, vanity", "to the half wall."))
    hw = hx - m0
    wall(3.6, 3, "HALF WALL, TOILET SIDE", hw, [("glass", 0, S.SHOWER_HALF_H, hw, 80 - S.SHOWER_HALF_H, "FIXED GLASS")],
         ("The toilet's side wall, 42\" high:", "blocking its full length."), top=S.SHOWER_HALF_H)
    dp = S.S_IN - iy
    wall(7.0, 4, "SHOWER, PLUMBING WALL", dp,
         [("solid", dp - S.SHOWER_BENCH_D, 0, S.SHOWER_BENCH_D, 18, "BENCH"), ("dash", 2, 42, 8, 8, "VALVE"),
          ("solid", dp - 22, 42, 16, 12, "NICHE")],
         ("Blocking continuous; niche and valve", "above the blocking."))
    ww = b1 - m0
    win = next(o for o in S.OPENINGS if o[0] == "south" and m0 < o[1] < b1)
    wall(10.9, 5, "SHOWER, REAR WALL", ww, [("solid", 0, 0, ww, 18, "BENCH"),
                                            ("glass", win[1] - m0, win[4], win[2] - win[1], win[5] - win[4], "WINDOW")],
         ("Blocking continuous, under the window.",))
    wall(14.7, 6, "SHOWER, DRESSING-ROOM WALL", dp,
         [("solid", 0, 0, S.SHOWER_BENCH_D, 18, "BENCH"), ("solid", 6, 42, 16, 12, "NICHE"), ("dash", dp - 10, 42, 8, 8, "VALVE")],
         ("Blocking continuous; niche and valve", "above the blocking."))

    # 6. doorway: net clear width
    leaf, thick = e1 - e0, 1.75
    a = scaled_axes(fig, 18.6, 14.6, -14, -12, leaf + 14, leaf + 14, scale=1.0)
    for u in (-12.75, leaf + 0.75):
        a.add_patch(Rectangle((u, 0), 12, 4.5, fc="#ccc", ec=INK, lw=0.8))
    a.add_patch(Rectangle((-0.75, 0), 0.75, 4.5, fc="white", ec=INK, lw=0.7)); a.add_patch(Rectangle((leaf, 0), 0.75, 4.5, fc="white", ec=INK, lw=0.7))
    a.add_patch(Rectangle((0, 4.5), thick, leaf, fc="white", ec=INK, lw=1.0))
    from matplotlib.patches import Arc
    a.add_patch(Arc((0, 4.5), 2 * leaf, 2 * leaf, theta1=0, theta2=90, ec=INK, lw=0.6, ls="--"))
    dim_string(a, [thick, leaf - 0.5], 9, color=RED, fs=7)
    a.text((leaf + 4) / 2, 14.5, "32\" MIN NET CLEAR", fontsize=8, weight="bold", color=RED, ha="center", va="bottom",
           bbox=dict(fc="white", ec="none", pad=1))
    fig.text(18.6 / W_IN, 14.4 / H_IN, "7  DOORWAY, 3'-0\" DOOR AT 90 DEGREES   1\" = 1'-0\"", fontsize=8.5, weight="bold", va="top")
    fig.text(18.6 / W_IN, 14.12 / H_IN, "Face of the door (open 90 degrees) to the stop.\nPrimary bedroom, from the hall: door 10 (A-2). "
             "Primary\nbath: door 14. Bedroom to dressing room: door 13.", fontsize=7.5, va="top", linespacing=1.35)
    # 7. outlet, switch and control heights
    a = scaled_axes(fig, 24.8, 14.6, -4, -6, 74, 62, scale=0.5)
    a.plot([-2, 72], [0, 0], color=INK, lw=1.6)
    for z, lab in ((48, "48\" MAX, TOP OF THE BOX"), (15, "15\" MIN, BOTTOM OF THE BOX")):
        a.plot([-2, 72], [z, z], color=RED, lw=0.8, ls="--"); a.text(72, z + 1.5, lab, fontsize=6, color=RED, ha="right")
    for u, z0, z1, lab in ((4, 43.5, 48, "SWITCH"), (4, 15, 19.5, "OUTLET"), (22, 43, 48, "THERMOSTAT"), (41, 42, 46, "DOORBELL\nBUTTON")):
        a.add_patch(Rectangle((u, z0), 3.2, z1 - z0, fc="white", ec=INK, lw=0.9)); a.text(u + 1.6, z0 - 1.5, lab, fontsize=6, ha="center", va="top")
    a.text(35, -1.5, "FINISHED FLOOR (doorbell: exterior landing)", fontsize=6, ha="center", va="top")
    fig.text(24.8 / W_IN, 14.4 / H_IN, "8  OUTLET, SWITCH AND CONTROL HEIGHTS   1/2\" = 1'-0\"", fontsize=8.5, weight="bold", va="top")

    notes = ("AGING-IN-PLACE NOTES\n"
             "(CRC R327 in the 2022 / LA County 2023 edition; R328 in the 2025 edition. See also the County's sheet GN.)\n"
             "1. Complying bathroom: the PRIMARY BATH. Complying bedroom: the PRIMARY BEDROOM. Both on the entry level.\n"
             "2. Doorways: 32\" min. net clear with the door at 90 degrees, face of the door to the stop: the bedroom's door from\n"
             f"   the hall and both doors on the way to the bath. Hall {ftin(hs - hn)} clear; its cased openings 3'-0\" wide.\n"
             "3. Blocking: solid lumber, 2x8 nominal min. (1-1/2\" x 7-1/4\") or equal, flush with the wall framing, between 32\" and\n"
             "   39-1/4\" above the finished floor. Continuous on all three framed shower walls.\n"
             "4. Toilet: blocking on one side wall (the half wall) and the back wall, as the code requires.\n"
             "5. Half wall: framed, 42\" high, anchored to the slab and to the plumbing wall, with a solid post at its free end, stiff\n"
             "   enough for a grab bar. Waterproofing continuous over it and the other shower walls. The glass carries no grab bar.\n"
             "6. Outlets, switches and controls (including heating, cooling and ventilation) used by the occupants: 48\" max. to the\n"
             "   top of the box, 15\" min. to the bottom of the box, above the finished floor (code exceptions apply).\n"
             "7. Doorbell button or control: 48\" max. above the exterior floor or landing, to the top of the button assembly.\n"
             "8. The builder records the blocking's locations (photos before drywall) and gives them to the owner with the\n"
             "   operation and maintenance manual.")
    fig.text(18.6 / W_IN, 12.2 / H_IN, notes, fontsize=9, va="top", linespacing=1.5)
    pdf.savefig(fig); Z.save_png(fig, OUT / "A-8-aging-in-place.png", dpi=80); plt.close(fig)


def add_gn(path):
    """Append the County's sheet GN (Standard Construction Notes and VHFHSZ requirements, required on the plans)."""
    import pymupdf
    doc, gn = pymupdf.open(path), pymupdf.open(GN_SHEET)
    doc.insert_pdf(gn)
    tmp = path.with_suffix(".tmp.pdf")
    doc.save(tmp, garbage=3, deflate=True); doc.close()
    path.write_bytes(tmp.read_bytes()); tmp.unlink()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with PdfPages(OUT / "architectural-set.pdf") as pdf:
        cover(pdf)
        site_plan(pdf)
        floor_plan(pdf)
        roof_plan(pdf)
        elevations(pdf)
        sections(pdf)
        details(pdf)
        loads_plan(pdf)
        aging_in_place(pdf)
    add_gn(OUT / "architectural-set.pdf")
    print("  ", (OUT / "architectural-set.pdf").relative_to(S.ROOT))


if __name__ == "__main__":
    main()
