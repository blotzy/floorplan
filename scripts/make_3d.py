# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Rough 3D massing model.

Default source is the owner schematic (scripts/schematic.py, no designer
content), written to renders/3d/:
  house.html  - browser viewer (orbit + walk mode, touch controls), open directly
  house.obj   - same geometry for Windows 3D Viewer / Blender

Walls rise to the 9' ceiling; doors and windows get 8' headers, windows a
30" sill and glass. Fixtures and furniture are boxes whose heights come from
their labels.

    uv run scripts/make_3d.py
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path


CEIL, HEAD, SILL, FENCE = 108.0, 96.0, 30.0, 72.0   # inches (9' flat ceilings; the great room is vaulted)
ROOT = Path(__file__).resolve().parent.parent


class Scene:
    def __init__(self):
        self.quads = defaultdict(list)     # material -> [[x0,y0,x1,y1,z0,z1], ...] (plan inches)
        self.boxes = defaultdict(list)     # material -> [[x0,y0,x1,y1,z0,z1], ...]
        self.cyls = defaultdict(list)      # material -> [[cx,cy,r,z0,z1], ...]
        self.polys = defaultdict(list)     # material -> [[[x,y],...], z0, z1]
        self.tris = defaultdict(list)      # material -> [[[x,y,z] x3], ...] (roofs, gable ends)
        self.mesh = defaultdict(list)      # material -> [[[x,y,z] x3], ...] (always shown: the site grade)
        self.items = []                    # furniture by type, for the midcentury look ({"t": ..., ...})
        self.mat = {}                      # material overrides, e.g. {"exterior": {"color": 0xffffff}}
        self.labels = []                   # [text, x, y]
        self.bed_sizes = []

    def quad(self, mat, a, b, z0, z1):
        self.quads[mat].append([a[0], a[1], b[0], b[1], z0, z1])



# =============================================================================
# Schematic source (public): owner-drawn, no designer content
# =============================================================================
LABEL_H = [            # label inside a shape -> (z0, z1); first match wins
    ("HOOD CAB", (63, 108)),    # range hood: an insert in a wall cabinet, 27" over the cooktop
    ("WALL CAB", (54, 108)), ("ABOVE FRIDGE", (72, 108)),    # kitchen wall cabinets, 18" over the counter
    ("APPL. GARAGE", (36, 54)),  # corner appliance garage, on the counter
    ("END PANEL", (0, 108)),   # fridge end panel, full height (to the cabinet above the fridge)
    ("FRIDGE", (0, 70)), ("RANGE", (0, 36)), ("DOUBLE VANITY", (0, 34)), ("VANITY", (0, 34)),
    ("VAN", (0, 34)), ("WC", (0, 16)), ("TUB ACCESS", None), ("TUB", (0, 20)), ("DRYER", (0, 53)),
    ("WASHER", (0, 53)), ("FOLDING", (0, 36)), ("PANEL", (36, 66)), ("RACK", (0, 72)),
    ("TALL STORAGE", (0, 96)), ("CLOSET", (0, 96)), ("LINEN", (0, 84)), ("HANG", (0, 84)), ("SHELVES TO", (0, 70)), ("SHELVES", (0, 84)), ("CL", (0, 96)), ("HEARTH", (4, 18)), ("BENCH", (0, 18)),
    ("DRAWERS", (0, 36)),  # WIC end-wall drawer stack (shelves/mirror above in reality)
    ("HALF WALL", (0, 42)),   # primary shower: half wall beside the WC, the glass standing on it
    ("LEDGE", (0, 42)),    # shower ledge wall, tiled shelf on top
    ("TV", (24, 68)),      # 90" TV: ~44" tall, centre ~42" above the floor for seated viewing
    ("CONSOLE", (0, 30)),
    ("SINK", (0, 36)), ("HP", (0, 36)), ("CONDENSER", (0, 36)),
]


def _texts(msp):
    out = []
    for t in msp.query("TEXT"):
        pt = t.dxf.align_point if t.dxf.hasattr("align_point") else t.dxf.insert
        out.append((t.dxf.text.strip(), t.dxf.layer, pt.x, pt.y))
    return out


def add_rugs(sc, S):
    """Rugs for the midcentury look: under the dining table, the coffee table and each bed, a set margin out
    from the piece but stopping 6" short of any wall (or the house's outer wall) in the way."""
    from shapely.geometry import Point, box as sbox
    walls = S.wall_geometry()
    house = sbox(S.E_IN, S.N_IN, S.W_IN, S.S_IN)
    blocked = lambda x, y: walls.contains(Point(x, y)) or not house.contains(Point(x, y))   # noqa: E731

    def reach(b, side, pad):
        """How far the rug can run out from side ('w'est +x, 'e'ast -x, 's'outh +y, 'n'orth -y) of box b."""
        x0, y0, x1, y1 = b
        dx, dy = {"w": (1, 0), "e": (-1, 0), "s": (0, 1), "n": (0, -1)}[side]
        starts = ([(x1 if dx > 0 else x0, y0 + (y1 - y0) * f) for f in (0.05, 0.5, 0.95)] if dx else
                  [(x0 + (x1 - x0) * f, y1 if dy > 0 else y0) for f in (0.05, 0.5, 0.95)])
        best = pad
        for sx, sy in starts:
            d = 0.0
            while d < pad + 6 and not blocked(sx + dx * d, sy + dy * d):
                d += 2.0
            best = min(best, max(0.0, d - 6.0))
        return best

    pads = {"table": 26.0, "coffee": 30.0, "bed": 20.0}
    for it in list(sc.items):
        pad = pads.get(it["t"])
        if not pad:
            continue
        b = it["b"]
        if it["t"] == "table" and any(o["t"] == "bed" and o["b"][0] - 1 <= b[0] and b[2] <= o["b"][2] + 1 and
                                      o["b"][1] - 1 <= b[1] and b[3] <= o["b"][3] + 1 for o in sc.items):
            continue                                             # the plan's pillows, not a table
        sc.items.append({"t": "rug", "b": [b[0] - reach(b, "e", pad), b[1] - reach(b, "n", pad),
                                          b[2] + reach(b, "w", pad), b[3] + reach(b, "s", pad)]})


def build_schematic() -> Scene:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import schematic as S
    sh = S.build()
    msp = sh.msp
    sc = Scene()
    E_, W_, N_, S_ = S.E, S.W, S.N, S.S
    px, py = S.PORCH_X, S.PORCH_Y
    footprint = [[E_, py], [px, py], [px, N_], [W_, N_], [W_, S_], [E_, S_]]

    # ---- ground, slab, carport, porch ------------------------------------------
    ep = S.EDGE_OF_PAVEMENT                                     # lot plus the parkway out to the street
    sc.polys["ground"].append([[[S.LOT_X0, ep], [S.LOT_X0 + S.LOT_W, ep], [S.LOT_X0 + S.LOT_W, S.LOT_D], [S.LOT_X0, S.LOT_D]], -2.0, -1.0])   # 1" below the floor:
                                                                         # coplanar faces flicker
    sc.polys["slab"].append([footprint, -4.0, 0.0])                    # floor surface = height 0 (the datum)
    cx0, cy0, cx1, cy1 = S.CARPORT
    sc.polys["concrete"].append([[[cx0, cy0], [cx1, cy0], [cx1, cy1], [cx0, cy1]], 0.0, 2.0])
    sc.polys["concrete"].append([[list(p) for p in S.driveway_outline()], 0.0, 1.0])
    ox, oy = S.PORCH_OUT                                                 # porch (8' x 5') and its step
    sc.polys["concrete"].append([[[ox, oy - 24], [px, oy - 24], [px, py], [ox, py]], 0.0, 0.5])   # flush with the floor
    sc.boxes["roof"].append([*S.CARPORT_ROOF, 108, 112])
    sc.boxes["post"].append([E_, N_, E_ + 6, N_ + 6, 0, CEIL])        # porch corner post
    ex0, ey0, ex1, ey1 = S.ENTRY_COURT                                  # entry court + seat wall
    sc.polys["pavers"].append([[[ex0, ey0], [ex1, ey0], [ex1, ey1], [ex0, ey1]], 0.0, 2.0])
    for x0, y0, x1, y1 in S.ENTRY_WALLS:
        sc.boxes["concrete"].append([x0, y0, x1, y1, 0, S.ENTRY_WALL_H])
    w0 = S.ENTRY_WALLS[0]
    dw, dh, st, z0 = 7.0, 10.0, 1.5, 8.0                                # address numbers on the seat wall's street face:
    strokes = {"t": (0, dh - st, dw, dh), "m": (0, (dh - st) / 2, dw, (dh + st) / 2), "b": (0, 0, dw, st),   # 10" high,
               "ul": (0, dh / 2, st, dh), "ur": (dw - st, dh / 2, dw, dh),                                   # 1 1/2" strokes,
               "ll": (0, 0, st, dh / 2), "lr": (dw - st, 0, dw, dh / 2)}                                     # dark on concrete
    digits = {"2": ("t", "ur", "m", "ll", "b"), "0": ("t", "ul", "ur", "ll", "lr", "b")}
    for i, ch in enumerate("220"):
        nx = w0[2] - 36.0 + i * (dw + 2.5)
        for a0, c0, a1, c1 in (strokes[k] for k in digits[ch]):
            sc.boxes["post"].append([nx + a0, w0[1] - 0.6, nx + a1, w0[1], z0 + c0, z0 + c1])
    hf = S.face("bedroom hall wall", -1)                                # office: the storage cabinets run on over the
    nb = S.face("nook recess", -1)                                      # shelves, their fronts in line with the closet's
    sc.boxes["closet"] += [[S.face("nook return", -1), hf - 24, S.W_IN, nb, 84.0, CEIL],    # (from 7'), shallower below
                           [S.face("nook return", -1), nb, S.W_IN, hf, S.NOOK_SHELF_HEAD, CEIL]]   # the nook's 8' head
    hx0, (hy0, hy1) = S.face("foyer wall", +1), S.HEARTH_Y              # hearth bench: recessed base (the bench
    hx1 = hx0 + S.HEARTH_D                                              # itself comes from the plan's label)
    sc.boxes["frame"].append([hx0, hy0 + 3, hx1 - 3, hy1 - 3, 0, 4])
    a, b = S.HEARTH_FIRE                                                # fireplace, high in the bench face
    sc.boxes["frame"].append([hx1 - 4, a - 1, hx1 + 0.2, b + 1, 9, 16.5])
    sc.boxes["flame"].append([hx1 - 0.5, a + 2, hx1 + 0.3, b - 2, 10.5, 15])
    for a, b in S.HEARTH_CUBBIES:                                       # open cubbies, about 10" tall
        sc.boxes["frame"].append([hx1 - 0.6, a, hx1 + 0.2, b, 6.5, 16.5])
    # ---- walls: a face along every edge of the wall outline ----------------------
    # Faces on the house's outer perimeter are "exterior" (siding colour), the rest "wall".
    outer = [("y", N_, px, W_), ("y", S_, E_, W_), ("x", E_, py, S_), ("x", W_, N_, S_),
             ("y", py, E_, px), ("x", px, N_, py)]
    def face_mat(a, b):
        for axis, v, lo, hi in outer:
            k = 1 if axis == "y" else 0
            if abs(a[k] - v) < 0.1 and abs(b[k] - v) < 0.1 and \
                    lo - 0.1 <= min(a[1 - k], b[1 - k]) and max(a[1 - k], b[1 - k]) <= hi + 0.1:
                return "exterior"
        return "wall"
    geom = S.wall_geometry()
    for poly in getattr(geom, "geoms", [geom]):
        for ring in [poly.exterior, *poly.interiors]:
            pts = list(ring.coords)
            for a, b in zip(pts, pts[1:]):
                if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 0.05:
                    sc.quad(face_mat(a, b), a, b, 0, CEIL)
    # Openings: headers; windows also get a sill and glass; the slider is glass.
    for o in S.OPENINGS:
        name, a, b, kind = o[0], o[1], o[2], o[3]
        axis, c, t = S.wall_info(name)
        def seg(v):
            return ((a, c + v), (b, c + v)) if axis == "x" else ((c + v, a), (c + v, b))
        sill, head = (o[4], o[5]) if kind in ("window", "transom") and len(o) > 4 else (SILL, HEAD)
        if kind in ("pair", "bifold") and len(o) > 6:             # a shorter (stock-height) door
            head = o[6]
        if kind == "transom":                                     # glass above the door on this span
            for v in (-t / 2, t / 2):
                sc.quad(face_mat(*seg(v)), *seg(v), sill - 2, sill)          # frame between door and glass
                sc.quad(face_mat(*seg(v)), *seg(v), head, CEIL)
            sc.quad("glass", *seg(0), sill, head)
            continue
        if kind == "cased" and len(o) > 5:                        # dropped header: solid down to its height
            (x0, y0), (x1, y1) = seg(-t / 2)[0], seg(t / 2)[1]
            sc.boxes["wall"].append([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), o[5], CEIL])
            continue
        topped = any(p[0] == name and p[1:3] == (a, b) and p[3] == "transom" for p in S.OPENINGS)
        if not topped:                                           # header (the transom draws its own)
            for v in (-t / 2, t / 2):
                sc.quad(face_mat(*seg(v)), *seg(v), head, CEIL)
        if kind == "window":
            if sill:
                for v in (-t / 2, t / 2):
                    sc.quad(face_mat(*seg(v)), *seg(v), 0, sill)
            sc.quad("glass", *seg(0), sill, head)
        elif kind == "slider":
            sc.quad("glass", *seg(0), 0, HEAD)

    # ---- fixtures, furniture, site --------------------------------------------------
    texts = _texts(msp)
    inside_house = lambda x0, y0, x1, y1: E_ <= x0 and x1 <= W_ and N_ <= y0 and y1 <= S_
    pantry = (S.face("kitchen|pantry", +1), S.face("south hall wall", +1),
              S.face("pantry|laundry", -1), S.face("pantry|mech", -1))
    lounge = (S.face("foyer wall", +1), S.N_IN, S.face("lounge|gym", -1), S.face("south hall wall", -1))
    def label_in(x0, y0, x1, y1, layers=("A-ANNO-TEXT",), overhead=None):
        """The first label inside the box. overhead True/False: prefer labels that do / don't say ABOVE
        (dashed cabinets above the counter vs. what's on the floor under them)."""
        found = [txt.upper() for txt, lay, x, y in texts if lay in layers and x0 <= x <= x1 and y0 <= y <= y1]
        if overhead is not None:
            found = sorted(found, key=lambda s: ("ABOVE" in s) != overhead)
        return found[0] if found else ""
    def within(b, r):
        return r[0] - 1 <= b[0] and b[2] <= r[2] + 1 and r[1] - 1 <= b[1] and b[3] <= r[3] + 1

    for e in msp.query("LWPOLYLINE"):
        if not e.closed:
            continue
        pts = [(p[0], p[1]) for p in e.get_points("xy")]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        b = (min(xs), min(ys), max(xs), max(ys))
        w, h = b[2] - b[0], b[3] - b[1]
        lay = e.dxf.layer
        if lay in ("A-EQPM", "A-FURN"):
            if len(pts) > 4:                                    # L sectional
                sc.polys["furniture"].append([[list(p) for p in pts], 0.0, 30.0])
                sc.items.append({"t": "sofa", "pts": [list(p) for p in pts]})
                continue
            lab = label_in(*b, overhead=e.dxf.get("linetype", "BYLAYER").upper().startswith("DASH"))
            if not lab and min(w, h) <= 4:                      # thin wall-mounted pieces (TV, panel):
                pad = 10.0                                      # label sits just beside them
                lab = label_in(b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad) if w <= 4 else ""
                if lab and lab.split()[0] not in ("TV", "PANEL"):
                    lab = ""
            if lay == "A-EQPM" and not lab and (round(w, 2), round(h, 2)) == (3.5, 16.0):
                continue                                        # the primary shower's niches: recessed in the walls
            z = None
            for key, zz in LABEL_H:
                if key in lab.split() or (key in lab and len(key) > 3):
                    z = zz
                    break
            else:
                if within(b, pantry) and min(w, h) <= 17:
                    sc.boxes["closet"].append([*b, 0, 60.0])     # pantry shelving
                    continue
                if lay == "A-FURN" and within(b, lounge) and abs(w - h) < 2 and w > 30:
                    z = (0, 18)                                  # coffee table
                elif lay == "A-FURN" and min(w, h) <= 4:
                    z = (0, 44)                                  # headboard
                elif lay == "A-FURN" and max(w, h) <= 20:
                    z = (0, 24)                                  # nightstand
                elif lay == "A-FURN":
                    z = (0, 24) if w * h >= 60 * 70 else (0, 30)  # beds vs. tables
                else:
                    z = (0, 36)                                  # counters
            if z is None:
                continue
            if lab == "BOOKSHELVES" and b[1] > S.face("nook recess", +1) - 1:
                z = (0, S.NOOK_SHELF_HEAD)                       # the reading nook's: up to their header
            if lab.split()[:1] == ["TV"]:                        # TVs: black glass, in both looks
                sc.boxes["tv"].append([*b, *z])
                continue
            if lay == "A-FURN" and lab in ("COUNTER", "FOLDING COUNTER"):      # laundry counters: cabinets under a top
                sc.boxes["fixture"].append([*b, 0, 34.5]); sc.boxes["counter"].append([*b, 34.5, 36])
                continue
            if lay == "A-FURN" and lab and not lab.startswith("CL") and lab not in ("CLOSET", "LINEN", "HANG", "SHELVES"):
                sc.boxes["builtin_plaster" if "HEARTH" in lab else "builtin"].append([*b, *z])   # built-ins: in both looks
                continue
            if lay == "A-FURN" and not lab:                      # loose furniture by type, for the midcentury look
                kind = {(0, 18): "coffee", (0, 44): "headboard", (0, 30): "table"}.get(tuple(z))
                if z == (0, 24):
                    kind = "nightstand" if max(w, h) <= 20 else "bed"
                if kind:
                    sc.items.append({"t": kind, "b": list(b)})
            if lay == "A-EQPM" and lab in ("FRIDGE", "WASHER", "DRYER", "HPWH", "DW", "BEV") and max(w, h) <= 40:
                if lab in ("DW", "BEV"):                         # under the counter, its front just proud of the
                    z = (0, 34.5)                                # cabinets (no flicker against them)
                sc.boxes["appliance"].append([b[0] - 0.5, b[1] - 0.5, b[2] + 0.5, b[3] + 0.5, *z])
                continue
            if lay == "A-EQPM" and lab == "CHEST FREEZER":         # chest freezer on a plinth, its lid at 36"
                sc.boxes["fixture"].append([*b, 0, 2.5]); sc.boxes["porcelain"].append([*b, 2.5, 36])
                continue
            if lay == "A-EQPM" and lab == "ROBOT DOCK":
                sc.boxes["appliance"].append([*b, 0, 16])
                continue
            if lay == "A-EQPM" and lab == "PANEL":                 # the electrical panel: painted steel
                sc.boxes["appliance"].append([*b, *z])
                continue
            if lay == "A-EQPM" and (lab == "WC" or lab.startswith("TUB ") or lab == "TUB"):
                sc.boxes["porcelain"].append([*b, *z])
                continue
            if lab == "RANGE" and abs(h - 36) < 2 and w < 26:      # the range: steel under a black glass top
                sc.boxes["appliance"].append([b[0] - 0.5, b[1], b[2], b[3], 0, 35])     # front 1/2" proud
                sc.boxes["cooktop"].append([b[0] - 0.5, b[1], b[2], b[3], 35, 36.2])
                continue
            if lab == "CL" and any(t.startswith("STORAGE ABOVE") and b[0] <= x <= b[2] and b[1] <= y <= b[3]
                                   for t, _, x, y in texts):       # guest, office closets: 7' doors, cabinets over it to the ceiling
                sc.boxes["closet"] += [[*b, 0, 84.0], [*b, 84.0, CEIL]]
                continue
            if lab.startswith("CL") or lab in ("CLOSET", "LINEN", "HANG", "SHELVES"):
                sc.boxes["closet"].append([*b, *z])
            elif lay == "A-EQPM" and z == (0, 36) and inside_house(*b) and "CONDENSER" not in lab and "HP" not in lab.split():
                sc.boxes["fixture"].append([*b, 0, 34.5])        # base cabinets (and the range, sink,
                sc.boxes["counter"].append([*b, 34.5, 36])       # dishwasher) under a 1 1/2" countertop
            else:
                if "ABOVE" in lab and z[1] == 108:                   # kitchen wall cabinets to 9': stacked,
                    sc.boxes["fixture"] += [[*b, z[0], 96], [*b, 96, 108]]   # a 12" row on top
                else:
                    sc.boxes["furniture" if lay == "A-FURN" else "fixture"].append([*b, *z])
        elif lay == "A-GLAZ" and inside_house(*b) and min(w, h) <= 1.5 and \
                not (h <= 1.5 and any(abs(b[1] - f) < 10 for f in (N_, S_))) and \
                not (w <= 1.5 and any(abs(b[0] - f) < 10 for f in (E_, W_))):   # not along an outside wall
            gy = S.S_IN - S.SHOWER_D                              # fixed shower glass (on the primary's half wall)
            on_half = gy <= b[1] <= gy + S.SHOWER_HALF_W and b[0] >= S.face("utility|bath", +1) - 1
            sc.boxes["glass"].append([*b, S.SHOWER_HALF_H if on_half else 0, 80.0])
        elif lay == "L-SITE":
            if e.dxf.get("linetype", "BYLAYER").upper().startswith("DASH"):
                continue                                         # carport roof outline
            lab = label_in(*b)
            if "PAVERS" in lab or "PATIO" in lab or "LANDING" in lab:
                sc.polys["pavers"].append([[list(p) for p in pts], 0.0, 2.0])
            elif "BINS" in lab or "GRAVEL" in lab:
                sc.polys["concrete"].append([[list(p) for p in pts], 0.0, 3.0])
        elif lay == "L-PLNT":
            lab = label_in(*b)
            sc.polys["planter" if "PLANTER" in lab else "lawn"].append(
                [[list(p) for p in pts], 0.0, 24.0 if "PLANTER" in lab else 1.0])
        elif lay == "A-WALL" and w <= 8 and h <= 8 and not inside_house(*b):
            sc.boxes["post"].append([*b, 0, 108])               # carport posts
        elif lay == "A-FENC":
            for a, c in zip(pts, pts[1:] + pts[:1]):
                sc.quad("fence", a, c, 0, 30)                   # low dog guard
    for ln in msp.query("LINE[layer=='A-FENC']"):
        sc.quad("fence", (ln.dxf.start.x, ln.dxf.start.y), (ln.dxf.end.x, ln.dxf.end.y), 0, FENCE)
    for c in msp.query("CIRCLE"):
        x, y, r = c.dxf.center.x, c.dxf.center.y, c.dxf.radius
        if r < 3:
            continue                                             # shower heads, drains
        if c.dxf.layer == "A-EQPM":
            sc.cyls["fixture"].append([x, y, r, 0, 62.0 if r >= 11 else (40.0 if r >= 8 else 48.0)])
        elif c.dxf.layer == "A-FURN":
            sc.cyls["furniture"].append([x, y, r, 0, 30.0 if r >= 7.5 else 18.0])
            sc.items.append({"t": "stool" if r >= 7.5 else "chair", "c": [x, y, r]})
    for txt, lay, x, y in texts:
        in_carport = cx0 <= x <= cx1 and cy0 <= y <= cy1
        if lay == "A-AREA-IDEN" and (inside_house(x, y, x, y) or in_carport) and "'" not in txt and '"' not in txt:
            sc.labels.append([txt, x, y, 11.0] if in_carport else [txt, x, y])   # above the carport roof

    # Shower heads: an arm out of the wall at 82" and a round head just below it.
    for wx, wy, dx, dy in sh.heads:
        hx, hy = wx + dx * 9, wy + dy * 9
        x0, x1 = sorted((wx, hx)); y0, y1 = sorted((wy, hy))
        sc.boxes["chrome"].append([x0 - (0.6 if dx == 0 else 0), y0 - (0.6 if dy == 0 else 0),
                                   x1 + (0.6 if dx == 0 else 0), y1 + (0.6 if dy == 0 else 0), 81.5, 82.7])
        sc.cyls["chrome"].append([hx, hy, 4.0, 80.0, 81.5])

    add_rugs(sc, S)
    inner = lambda a, o: a is not o and o[0] - 0.01 <= a[0] and a[2] <= o[2] + 0.01 and \
        o[1] - 0.01 <= a[1] and a[3] <= o[3] + 0.01                                     # noqa: E731
    for k in ("fixture", "counter"):                    # base cabinets hidden inside a bigger run of cabinets
        keep = [a for a in sc.boxes[k] if not any(inner(a, o) and o[4:] == a[4:] for o in sc.boxes[k])]
        sc.boxes[k] = keep                              # (the sink and trash in the peninsula): they only flicker
    sc.polys["ceiling"].append([footprint, CEIL, CEIL + 1])
    sc.meta = {"center": [(E_ + W_) / 2, (N_ + S_) / 2], "entry": [E_ + 40.0, N_ + 70.0],
               "grid": floor_grid(footprint, (S.E_IN, S.N_IN)),
               "roof": [[E_ - 24, N_ - 24], [W_ + 24, N_ - 24], [W_ + 24, S_ + 24], [E_ - 24, S_ + 24]]}
    return sc



def floor_grid(footprint, origin, step=12.0, major=5):
    """1' grid on the floor inside the footprint, lined up with origin (x, y): the inside
    faces of the street-side east corner. Returns {"minor": [...], "major": [...]} of [x0, y0, x1, y1]."""
    from shapely.geometry import LineString, Polygon
    poly = Polygon(footprint)
    x0, y0, x1, y1 = poly.bounds
    out = {"minor": [], "major": []}
    for axis, o, lo, hi, a, b in (("x", origin[0], x0, x1, y0, y1), ("y", origin[1], y0, y1, x0, x1)):
        k = math.ceil((lo - o) / step)
        while o + k * step < hi:
            c = o + k * step
            line = LineString([(c, a), (c, b)] if axis == "x" else [(a, c), (b, c)])
            seg = line.intersection(poly)
            for part in getattr(seg, "geoms", [seg]):
                if part.length > 0:
                    (px0, py0), (px1, py1) = part.coords[0], part.coords[-1]
                    out["major" if k % major == 0 else "minor"].append([round(v, 2) for v in (px0, py0, px1, py1)])
            k += 1
    return out


def write_obj(sc: Scene, path: Path):
    """Feet, Y up, X = west, Z = north (right-handed)."""
    v, f, out = [], [], []

    def P(x, y, z):                      # plan inches -> obj feet
        v.append((x / 12, z / 12, -y / 12))
        return len(v)

    def face(*ids):
        f.append(ids)

    for mat, items in sc.quads.items():
        for x0, y0, x1, y1, z0, z1 in items:
            face(P(x0, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y0, z1))
    for mat, items in [*sc.tris.items(), *sc.mesh.items()]:
        for tri in items:
            face(*[P(x, y, z) for x, y, z in tri])
    for mat, items in sc.boxes.items():
        for x0, y0, x1, y1, z0, z1 in items:
            c = [P(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            for q in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                face(*[c[i] for i in q])
    for line in [f"v {a:.3f} {b:.3f} {c:.3f}" for a, b, c in v] + \
                ["f " + " ".join(map(str, ids)) for ids in f]:
        out.append(line)
    path.write_text("# Accosting rebuild massing model (feet, Y up)\n" + "\n".join(out) + "\n")


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Accosting rebuild 3D</title>
<style>
  html,body{margin:0;height:100%;overflow:hidden;background:#dfe7ee;font:14px system-ui,sans-serif}
  #ui{position:absolute;top:10px;left:10px;background:#fffd;padding:8px 10px;border-radius:8px;box-shadow:0 1px 4px #0003}
  #ui label{display:block;margin:2px 0}
  #ui button{margin-top:6px}
  #uibar{display:flex;align-items:center;gap:8px} #uibar b{flex:1}
  #ui #menubtn,#ui #walk2{margin:0;display:none}
  #help{position:absolute;bottom:10px;left:10px;background:#fffd;padding:6px 10px;border-radius:8px}
  /* touch walk mode */
  #stick{position:absolute;left:24px;bottom:24px;width:120px;height:120px;border-radius:50%;
         background:#fff6;border:2px solid #fffc;box-shadow:0 1px 6px #0004;display:none;touch-action:none}
  #knob{position:absolute;left:35px;top:35px;width:50px;height:50px;border-radius:50%;background:#fffe;
        box-shadow:0 1px 4px #0005;pointer-events:none}
  #exitwalk{position:absolute;top:12px;left:12px;display:none;padding:10px 14px;font:inherit;font-size:15px;
            border:0;border-radius:8px;background:#fffe;box-shadow:0 1px 4px #0003}
  canvas{touch-action:none}
  /* phones (either way up): the menu folds to a small bar, the help shows with it */
  @media (max-width:700px),(max-height:500px){
    #ui{font-size:15px;padding:6px 8px;box-sizing:border-box;max-width:calc(100% - 20px);max-height:calc(100% - 20px);overflow:auto}
    #ui label{margin:7px 0} #ui select{font:inherit;max-width:100%}
    #ui #menubtn,#ui #walk2{display:block;font:inherit;padding:8px 14px;border:0;border-radius:6px;background:#e4e9ee;color:#222}
    #ui:not(.open) #menu,#ui:not(.open) #uibar b,#ui.open #walk2,#ui #walk{display:none}
    #ui~#help{display:none!important}
    #ui .phonehelp{display:block;font-size:12px;color:#555;max-width:270px;margin-top:8px}
  }
  @media (min-width:701px) and (min-height:501px){ #ui .phonehelp{display:none} }
</style>
<script type="importmap">{"imports":{"three":"https://unpkg.com/three@0.160.0/build/three.module.js",
"three/addons/":"https://unpkg.com/three@0.160.0/examples/jsm/"}}</script>
</head><body>
<div id="ui">
  <div id="uibar"><b>Accosting rebuild</b><button id="menubtn" aria-expanded="false" aria-controls="menu">Menu</button><button id="walk2">Walk</button></div>
  <div id="menu">
  <label><input type="checkbox" id="ceil"> Ceiling</label>
  <label><input type="checkbox" id="furn" checked> Furniture / fixtures</label>
  <label><input type="checkbox" id="labels"> Room labels</label>
  <label><input type="checkbox" id="grid" checked> 1' floor grid</label>
  <label><input type="checkbox" id="edges" checked> Edge lines</label>
  <label id="roofrow"><input type="checkbox" id="roofvis" checked> Roof
    <select id="roofopt" style="display:none"><option value="0">Split: shed + gable (plan)</option></select></label>
  <label id="cportrow" style="display:none">Carport roof <select id="cportopt"></select></label>
  <label><input type="checkbox" id="roofsh" checked> Roof shadows</label>
  <label><input type="checkbox" id="sitelab"> Street &amp; elevations</label>
  <label><input type="checkbox" id="existg"> Existing grade (survey)</label>
  <label>Sun: <select id="day">
    <option value="172">Jun 21</option><option value="80">Mar 20 / Sep 22</option>
    <option value="355">Dec 21</option></select></label>
  <label><input type="range" id="hour" min="6" max="19" step="0.25" value="10" style="width:150px"> <span id="hourTxt"></span></label>
  <label>Look <select id="look"><option value="massing">Massing</option><option value="mcm">Midcentury</option></select></label>
  <button id="walk">Walk (eye level)</button>
  <div class="phonehelp">Drag to orbit, pinch to zoom, two fingers to pan. Walk puts you inside at eye level.<br>&copy; 2026 Richard Acosta. All rights reserved. For 220 Laurel Dr only.</div>
  </div>
</div>
<div id="help">Orbit: drag · zoom: scroll · pan: right-drag. Walk: click the button, WASD/arrows to move, mouse to look, Esc to exit.<br>&copy; 2026 Richard Acosta. All rights reserved. For 220 Laurel Dr only: not to be copied, adapted or built from elsewhere.</div>
<div id="stick"><div id="knob"></div></div>
<button id="exitwalk">Exit walk</button>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {PointerLockControls} from 'three/addons/controls/PointerLockControls.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
const LOOK = new URLSearchParams(location.search).get('look') === 'mcm' ? 'mcm' : 'massing';   // ?look=mcm
const D = __DATA__;
const IN = 1/12;                                   // inches -> feet
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xdfe7ee);
const camera = new THREE.PerspectiveCamera(60, innerWidth/innerHeight, 0.1, 2000);
const renderer = new THREE.WebGLRenderer({antialias:true});
renderer.setSize(innerWidth, innerHeight); renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);
// Fill light stands in for sky + ground bounce (no global illumination):
// sky from above, warm bounce from below, and a soft ambient so walls facing
// away from the sun read as shaded rather than black.
const hemi = new THREE.HemisphereLight(0xdfeaff, 0xb8a588, 1.1);
scene.add(hemi);
scene.add(new THREE.AmbientLight(0xffffff, 0.35));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
const sun = new THREE.DirectionalLight(0xfff4e0, 2.2);
sun.castShadow = true;
Object.assign(sun.shadow.camera, {left:-75,right:75,top:75,bottom:-75,near:1,far:400});
sun.shadow.mapSize.set(4096,4096); sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.04;
scene.add(sun); scene.add(sun.target);

const M = {
  wall:{color:0xf4f1ea, side:THREE.DoubleSide}, exterior:{color:0xf4f1ea, side:THREE.DoubleSide},
  soffit:{color:0xeeeae4}, fascia:{color:0x3b3f44}, door:{color:0x5a4634},
  glass:{color:0x9cc8e8, transparent:true, opacity:0.35, side:THREE.DoubleSide, depthWrite:false},   // drawn last, writing no
                                              // depth, so what's behind a window (the carport roof) never vanishes
  fence:{color:0x2b2d30, side:THREE.DoubleSide},
  ground:{color:0xc9c2a8}, slab:{color:0xb9a98f}, concrete:{color:0xbdbdbd},
  pavers:{color:0xa89f94}, lawn:{color:0x6fa04a}, planter:{color:0x7d6a55},
  parkway:{color:0xb3b98c}, asphalt:{color:0x55585c, roughness:0.95}, pl_line:{color:0xd32f2f}, ep_line:{color:0xffffff},
  ceiling:{color:0xffffff, side:THREE.DoubleSide, transparent:true, opacity:0.92},
  ceiling_cut:{color:0xffffff, side:THREE.DoubleSide, transparent:true, opacity:0.92},
  fixture:{color:0xd9d4cc}, furniture:{color:0x8fa3b8}, counter:{color:0x9a8f84},
  closet:{color:0xb59a7a}, bed:{color:0xe8e1d4},
  chrome:{color:0xdfe3e8, roughness:0.4, metalness:0.15}, post:{color:0x2b2d30}, frame:{color:0x2B2D30}, flame:{color:0xFF8A2A, emissive:0xC0501A}, roof:{color:0x4a4f55, transparent:true, opacity:0.85},
};
const mat = k => new THREE.MeshStandardMaterial(Object.assign(
  {roughness:0.9, polygonOffset:true, polygonOffsetFactor:1, polygonOffsetUnits:1},
  LOOK === 'mcm' ? {envMapIntensity:0.45} : {}, M[k]||{color:0xcccccc}));
// Dark outlines on walls, fences and boxes so corners and wall ends read clearly.
const EDGE = new THREE.LineBasicMaterial({color:0x3a3d42});
const EDGED = new Set(['wall', 'exterior', 'fence']);
for (const [k, v] of Object.entries(D.mat || {})) M[k] = Object.assign({}, M[k] || {}, v);   // per-model colours
const FURN = new Set(['fixture','furniture','counter','bed','chrome','appliance','porcelain','cooktop','tv','builtin']);
for (const k of ['builtin', 'builtin_plaster']) M[k] = M[k] || Object.assign({}, M.furniture);
M.tv = M.tv || {color:0x15171a, roughness:0.25, metalness:0.3};
for (const k of ['appliance', 'porcelain']) M[k] = M[k] || {color:0xd9d4cc};
M.cooktop = M.cooktop || {color:0x2a2a2a};
// ---- the midcentury look (?look=mcm): procedural finishes, warm light, period furniture -----------------
let seed = 7;
const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const rr = (a, b) => a + rand() * (b - a);
function canvasTex(size, draw, rep = 1) {
  const c = document.createElement('canvas'); c.width = c.height = size; draw(c.getContext('2d'), size);
  const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace;
  tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(rep, rep); tx.anisotropy = 8; return tx;
}
function grain(ctx, x0, y0, w, h, n, dark) {                   // wavy grain lines down a board
  for (let g = 0; g < n; g++) {
    ctx.strokeStyle = `rgba(${dark},${rr(0.05, 0.16)})`; ctx.lineWidth = rr(0.5, 1.6); ctx.beginPath();
    const gx = x0 + rr(1, w - 1), ph = rr(0, 6);
    ctx.moveTo(gx, y0);
    for (let y = y0; y <= y0 + h; y += 12) ctx.lineTo(gx + Math.sin(y * 0.018 + ph) * rr(0.6, 2.4), y);
    ctx.stroke();
  }
}
const TEX = {};
if (LOOK === 'mcm') {
  TEX.floor = canvasTex(1024, (ctx, s) => {                      // 4' x 4' of 6" white-oak planks
    const n = 8, pw = s / n;
    for (let i = 0; i < n; i++) {
      let y = -rr(0, s * 0.8);
      while (y < s) {
        const v = rr(-9, 7), L = s * rr(0.45, 1.1), c = [190 + v, 152 + v * 0.9, 108 + v * 0.8].map(Math.round);
        ctx.fillStyle = `rgb(${c})`; ctx.fillRect(i * pw, y, pw, L);
        grain(ctx, i * pw, y, pw, L, 16, '110,78,45');
        ctx.fillStyle = 'rgba(90,62,36,0.45)'; ctx.fillRect(i * pw, y, pw, 2);
        y += L;
      }
      ctx.fillStyle = 'rgba(90,62,36,0.35)'; ctx.fillRect(i * pw, 0, 2, s);
    }
  }, 0.25);
  TEX.walnut = canvasTex(512, (ctx, s) => {                      // walnut veneer
    ctx.fillStyle = '#5f3e27'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 6; i++) { ctx.fillStyle = `rgba(${rand() > 0.5 ? '120,80,50' : '60,38,22'},${rr(0.08, 0.2)})`;
      ctx.fillRect(rr(0, s), 0, rr(20, 90), s); }
    grain(ctx, 0, 0, s, s, 120, '35,20,10');
  });
  TEX.quartz = canvasTex(512, (ctx, s) => {                      // white quartz
    ctx.fillStyle = '#eceae4'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 2500; i++) { ctx.fillStyle = `rgba(${rand() > 0.5 ? '170,165,155' : '255,255,255'},${rr(0.2, 0.6)})`;
      ctx.fillRect(rr(0, s), rr(0, s), rr(0.5, 2.2), rr(0.5, 2.2)); }
  });
  TEX.plaster = canvasTex(256, (ctx, s) => {                     // warm white plaster
    ctx.fillStyle = '#f2ede3'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 3000; i++) { ctx.fillStyle = `rgba(${rand() > 0.5 ? '220,212,198' : '255,255,250'},0.25)`;
      ctx.fillRect(rr(0, s), rr(0, s), 2, 2); }
  }, 0.5);
  TEX.weave = canvasTex(128, (ctx, s) => {                       // woven upholstery
    ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, s, s);
    for (let y = 0; y < s; y += 4) { ctx.fillStyle = 'rgba(0,0,0,0.07)'; ctx.fillRect(0, y, s, 2); }
    for (let x = 0; x < s; x += 4) { ctx.fillStyle = 'rgba(0,0,0,0.05)'; ctx.fillRect(x, 0, 2, s); }
  }, 6);
  TEX.rug = canvasTex(512, (ctx, s) => {                         // a period geometric rug
    ctx.fillStyle = '#e9e0cc'; ctx.fillRect(0, 0, s, s);
    const cols = ['#c8962e', '#2f6d68', '#b5562b', '#3a3a3a'];
    for (let i = 0; i < 18; i++) { ctx.fillStyle = cols[i % 4]; ctx.globalAlpha = 0.85; ctx.beginPath();
      ctx.arc(rr(0, s), rr(0, s), rr(18, 60), 0, Math.PI * 2); ctx.fill(); }
    ctx.globalAlpha = 1; ctx.strokeStyle = '#3a3a3a'; ctx.lineWidth = 10; ctx.strokeRect(14, 14, s - 28, s - 28);
  });
  Object.assign(M, {
    wall: {color:0xffffff, map:TEX.plaster, side:THREE.DoubleSide},
    slab: {color:0xffffff, map:TEX.floor, roughness:0.55},
    fixture: {color:0xffffff, map:TEX.walnut, roughness:0.6}, closet: {color:0xffffff, map:TEX.walnut, roughness:0.65},
    counter: {color:0xffffff, map:TEX.quartz, roughness:0.3},
    appliance: {color:0xc9ccd0, metalness:0.75, roughness:0.32}, porcelain: {color:0xf8f8f6, roughness:0.2},
    cooktop: {color:0x101010, roughness:0.12, metalness:0.2},
    walnut: {color:0xffffff, map:TEX.walnut, roughness:0.55}, leg: {color:0x3b2a1d, roughness:0.5},
    metal: {color:0x1e1e1e, roughness:0.4, metalness:0.6}, brass: {color:0xb08d57, roughness:0.3, metalness:0.85},
    sofa: {color:0x2f6d68, map:TEX.weave, roughness:0.95}, linen: {color:0xefe9df, roughness:0.95},
    duvet: {color:0xc8962e, map:TEX.weave, roughness:0.95}, shell: {color:0xe9e3d7, roughness:0.35},
    shell2: {color:0xc4622d, roughness:0.35}, leather: {color:0x6b3f22, roughness:0.6},
    shade: {color:0xf6efe0, emissive:0x5a4a2a, roughness:0.9}, globe: {color:0xfff8ec, emissive:0xb89a6a, roughness:0.6},
    rug: {color:0xffffff, map:TEX.rug, roughness:1.0},
    builtin: {color:0xffffff, map:TEX.walnut, roughness:0.6},
    builtin_plaster: {color:0xffffff, map:TEX.plaster, roughness:0.9},
  });
}
// plan (x west, y south, z up) in inches -> three (x = west, y = up, z = north).
// three.js is right-handed, so north must be +z or the model comes out mirrored.
const V = (x,y,z) => new THREE.Vector3(x*IN, z*IN, -y*IN);
const groups = {furn:new THREE.Group(), ceil:new THREE.Group(), labels:new THREE.Group(), roof:new THREE.Group(), site:new THREE.Group(), exist:new THREE.Group()};
// Flat ceiling: the full one, or (when the roof vaults the great room) one with the vault cut out.
const ceilFull = new THREE.Group(), ceilCut = new THREE.Group(); groups.ceil.add(ceilFull, ceilCut);
Object.values(groups).forEach(g=>scene.add(g));
const gridGroup = new THREE.Group(); scene.add(gridGroup);   // 1' floor grid, darker every 5'
for (const [key, color, opacity] of [['minor', 0x4a4e55, 0.55], ['major', 0x202226, 0.9]]) {
  const p = [];
  for (const [x0, y0, x1, y1] of (D.grid || {})[key] || []) {
    const a = V(x0, y0, 0.6), b = V(x1, y1, 0.6);   // just above the floor (the slab top)
    p.push(a.x, a.y, a.z, b.x, b.y, b.z);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  gridGroup.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({color, transparent:true, opacity})));
}

for (const [k, items] of Object.entries(D.quads)) {
  const pos = [];
  for (const [x0,y0,x1,y1,z0,z1] of items) {
    const a=V(x0,y0,z0), b=V(x1,y1,z0), c=V(x1,y1,z1), d=V(x0,y0,z1);
    pos.push(...a.toArray(),...b.toArray(),...c.toArray(), ...a.toArray(),...c.toArray(),...d.toArray());
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos,3)); g.computeVertexNormals();
  const m = new THREE.Mesh(g, mat(k)); m.castShadow = m.receiveShadow = k!=='glass'; if (k==='glass') m.renderOrder = 10; scene.add(m);
  if (EDGED.has(k)) {                         // all four edges of every wall/fence face
    const lp = [];
    for (const [x0,y0,x1,y1,z0,z1] of items) {
      const a=V(x0,y0,z0), b=V(x1,y1,z0), c=V(x1,y1,z1), d=V(x0,y0,z1);
      for (const [p,q] of [[a,b],[b,c],[c,d],[d,a]]) lp.push(...p.toArray(), ...q.toArray());
    }
    const lg = new THREE.BufferGeometry();
    lg.setAttribute('position', new THREE.Float32BufferAttribute(lp,3));
    scene.add(new THREE.LineSegments(lg, EDGE));
  }
}
for (const [k, items] of Object.entries(D.boxes)) for (const [x0,y0,x1,y1,z0,z1] of items) {
  if (LOOK === 'mcm' && (k === 'furniture' || k === 'bed')) continue;      // replaced by the period pieces
  const m = new THREE.Mesh(new THREE.BoxGeometry((x1-x0)*IN,(z1-z0)*IN,(y1-y0)*IN), mat(k));
  m.position.set((x0+x1)/2*IN, (z0+z1)/2*IN, -(y0+y1)/2*IN); m.castShadow = m.receiveShadow = true;
  m.add(new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), EDGE));
  (FURN.has(k) ? groups.furn : scene).add(m);
}
for (const [k, items] of Object.entries(D.cyls)) for (const [cx,cy,r,z0,z1] of items) {
  if (LOOK === 'mcm' && k === 'furniture') continue;
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r*IN, r*IN, (z1-z0)*IN, 24), mat(k));
  m.position.set(cx*IN, (z0+z1)/2*IN, -cy*IN); m.castShadow = true; groups.furn.add(m);
}
for (const [k, items] of Object.entries(D.polys)) for (const [pts,z0,z1] of items) {
  if (LOOK === 'mcm' && k === 'furniture') continue;
  const shape = new THREE.Shape(pts.map(([x,y])=>new THREE.Vector2(x*IN, -y*IN)));
  const g = new THREE.ExtrudeGeometry(shape, {depth:(z1-z0)*IN, bevelEnabled:false});
  g.rotateX(Math.PI/2);                       // shape xy -> world xz, extrude downward
  const m = new THREE.Mesh(g, mat(k)); m.position.y = z1*IN; m.receiveShadow = true;
  (k==='ceiling' ? ceilFull : k==='ceiling_cut' ? ceilCut : k==='furniture' ? groups.furn : scene).add(m);
}
for (const [k, tris] of Object.entries(D.mesh || {})) {    // the site grade, its fences and the foundation skirt
  const pos = [];
  for (const t of tris) for (const [x,y,z] of t) pos.push(...V(x,y,z).toArray());
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  const material = mat(k); material.side = THREE.DoubleSide;
  const m = new THREE.Mesh(g, material); m.receiveShadow = true; m.castShadow = (k === 'fence' || k === 'exterior');
  (k === 'pl_line' || k === 'ep_line' || k === 'asphalt' ? groups.site : scene).add(m);   // the dividing lines: Street & elevations
  if (k === 'fence' || k === 'exterior') scene.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), EDGE));
}
if (LOOK === 'mcm') {                                        // period furniture from the plan's pieces
  const G = groups.furn;
  const add = (geo, k, x, y, z, shadow = true) => { const m = new THREE.Mesh(geo, mat(k));
    m.position.set(x * IN, z * IN, -y * IN); m.castShadow = shadow; m.receiveShadow = true; G.add(m); return m; };
  const box = (x0, y0, x1, y1, z0, z1, k) =>
    add(new THREE.BoxGeometry((x1 - x0) * IN, (z1 - z0) * IN, (y1 - y0) * IN), k, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  const leg = (x, y, z0, z1, rt = 1.1, rb = 0.55, k = 'leg') =>
    add(new THREE.CylinderGeometry(rt * IN, rb * IN, (z1 - z0) * IN, 10), k, x, y, (z0 + z1) / 2);
  const legs4 = (b, ins, z0, z1, rt, rb, k) => [[b[0] + ins, b[1] + ins], [b[2] - ins, b[1] + ins], [b[2] - ins, b[3] - ins],
    [b[0] + ins, b[3] - ins]].forEach(([x, y]) => leg(x, y, z0, z1, rt, rb, k));
  const ctr = b => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  const rug = (b, pad) => box(b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad, 0.05, 0.45, 'rug');
  const I = D.items || [], of = t => I.filter(i => i.t === t);
  const inBed = b => of('bed').some(({b: B}) => b[0] >= B[0] - 1 && b[2] <= B[2] + 1 && b[1] >= B[1] - 1 && b[3] <= B[3] + 1);
  for (const {b} of of('rug')) box(b[0], b[1], b[2], b[3], 0.05, 0.45, 'rug');          // rugs, clear of walls
  const heads = of('headboard'), tables = of('table').filter(t => !inBed(t.b));     // (the plan's pillows aren't tables)
  for (const {b} of of('bed')) {                                  // platform bed on tapered legs
    const [cx, cy] = ctr(b);
    const hb = heads.map(h => h.b).sort((p, q) => Math.hypot(...ctr(p).map((v, i) => v - [cx, cy][i])) -
                                                  Math.hypot(...ctr(q).map((v, i) => v - [cx, cy][i])))[0];
    legs4(b, 4, 0, 7, 1.4, 0.7);
    box(b[0], b[1], b[2], b[3], 7, 11, 'walnut');
    box(b[0] + 1, b[1] + 1, b[2] - 1, b[3] - 1, 11, 20, 'linen');
    const alongX = (b[2] - b[0]) > (b[3] - b[1]) || (hb && (hb[2] - hb[0]) < (hb[3] - hb[1]) && (b[2] - b[0]) > 50);
    const hc = hb ? ctr(hb) : [b[0], cy];
    if (Math.abs(hc[0] - cx) > Math.abs(hc[1] - cy)) {            // head toward the headboard (x)
      const hx = hc[0] < cx ? b[0] : b[2], s = hc[0] < cx ? 1 : -1, L = b[2] - b[0];
      const f0 = hx + s * L * 0.3, f1 = hx + s * L;
      box(Math.min(f0, f1), b[1] + 0.5, Math.max(f0, f1), b[3] - 0.5, 20, 21.5, 'duvet');
      const p0 = hx + s * 3, p1 = hx + s * 17, w = b[3] - b[1];
      box(Math.min(p0, p1), b[1] + 3, Math.max(p0, p1), b[1] + w / 2 - 1, 20, 25, 'linen');
      box(Math.min(p0, p1), b[1] + w / 2 + 1, Math.max(p0, p1), b[3] - 3, 20, 25, 'linen');
    } else {
      const hy = hc[1] < cy ? b[1] : b[3], s = hc[1] < cy ? 1 : -1, L = b[3] - b[1];
      const f0 = hy + s * L * 0.3, f1 = hy + s * L;
      box(b[0] + 0.5, Math.min(f0, f1), b[2] - 0.5, Math.max(f0, f1), 20, 21.5, 'duvet');
      const p0 = hy + s * 3, p1 = hy + s * 17, w = b[2] - b[0];
      box(b[0] + 3, Math.min(p0, p1), b[0] + w / 2 - 1, Math.max(p0, p1), 20, 25, 'linen');
      box(b[0] + w / 2 + 1, Math.min(p0, p1), b[2] - 3, Math.max(p0, p1), 20, 25, 'linen');
    }
  }
  for (const {b} of heads) box(b[0], b[1], b[2], b[3], 6, 40, 'walnut');            // walnut headboard panel
  for (const {b} of of('nightstand').filter(n => !inBed(n.b))) {   // nightstand with a lamp (not the plan's pillows)
    const [cx, cy] = ctr(b);
    legs4(b, 2, 0, 9, 1.0, 0.5);
    box(b[0] + 1, b[1] + 1, b[2] - 1, b[3] - 1, 9, 22, 'walnut');
    leg(cx, cy, 22, 23, 3, 3, 'brass'); leg(cx, cy, 23, 35, 0.4, 0.4, 'brass');
    leg(cx, cy, 35, 43, 4, 6, 'shade');
  }
  for (const {b} of of('coffee')) {                              // oval walnut coffee table
    const [cx, cy] = ctr(b), m = add(new THREE.CylinderGeometry(1, 1, 1.6 * IN, 48), 'walnut', cx, cy, 15.2);
    m.scale.set((b[2] - b[0]) / 2 * IN, 1, (b[3] - b[1]) / 2 * IN);
    legs4(b, Math.min(b[2] - b[0], b[3] - b[1]) * 0.22, 0, 14.4, 0.9, 0.5);
  }
  for (const {b} of tables) {                                    // walnut dining table on tapered legs
    box(b[0], b[1], b[2], b[3], 28.5, 30, 'walnut');
    legs4(b, 4, 0, 28.5, 1.4, 0.7);
  }
  let n = 0;
  for (const {c: [x, y]} of of('chair')) {                       // molded shell chairs, backs away from the table
    const tb = tables.map(t => t.b).sort((p, q) => Math.hypot(ctr(p)[0] - x, ctr(p)[1] - y) -
                                                    Math.hypot(ctr(q)[0] - x, ctr(q)[1] - y))[0] || [x + 1, y - 1, x + 2, y + 1];
    const t = ctr(tb), k = n++ % 4 === 1 ? 'shell2' : 'shell', s = 8;
    const side = x < tb[0] || x > tb[2];                         // along a long side: back away in x; at an end: in y
    const dx = side ? t[0] - x : 0, dy = side ? 0 : t[1] - y;
    legs4([x - 6, y - 6, x + 6, y + 6], 0, 0, 16.5, 0.45, 0.45, 'leg');
    box(x - s, y - s, x + s, y + s, 16.5, 18, k);
    if (Math.abs(dx) > Math.abs(dy)) { const bx = dx > 0 ? x - s : x + s - 1.5; box(bx, y - s, bx + 1.5, y + s, 18, 31, k); }
    else { const by = dy > 0 ? y - s : y + s - 1.5; box(x - s, by, x + s, by + 1.5, 18, 31, k); }
  }
  for (const {c: [x, y, r]} of of('stool')) {                    // counter stools, and a globe pendant over each
    leg(x, y, 28, 30, r - 0.5, r - 0.5, 'leather');
    for (const a of [0.8, 2.4, 3.9, 5.5]) leg(x + Math.cos(a) * 5, y + Math.sin(a) * 5, 0, 28, 0.45, 0.45, 'metal');
    const px = x + 31;
    leg(px, y, 72, 108, 0.15, 0.15, 'metal', false);
    add(new THREE.SphereGeometry(6 * IN, 24, 16), 'globe', px, y, 66);
  }
  for (const {pts} of of('sofa')) {                              // the sectional: seat, back along the outer edges
    const P = pts.slice(0, pts[0][0] === pts.at(-1)[0] && pts[0][1] === pts.at(-1)[1] ? -1 : undefined);
    const inside = (x, y) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const [xi, yi] = P[i], [xj, yj] = P[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
    const shape = new THREE.Shape(P.map(([x, y]) => new THREE.Vector2(x * IN, -y * IN)));
    const seat = new THREE.ExtrudeGeometry(shape, {depth: 11 * IN, bevelEnabled: false}); seat.rotateX(Math.PI / 2);
    const m = new THREE.Mesh(seat, mat('sofa')); m.position.y = 17 * IN; m.castShadow = m.receiveShadow = true; G.add(m);
    const xs = P.map(p => p[0]), ys = P.map(p => p[1]);
    const bb = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    const corners = [[bb[0], bb[1]], [bb[2], bb[1]], [bb[2], bb[3]], [bb[0], bb[3]]];   // the L's outer corner is
    const notch = corners.find(c => !P.some(p => p[0] === c[0] && p[1] === c[1])) || corners[3];   // opposite its notch
    const outer = [bb[0] + bb[2] - notch[0], bb[1] + bb[3] - notch[1]];
    for (let i = 0; i < P.length; i++) {                           // the two edges meeting at the outer corner
      const a = P[i], b = P[(i + 1) % P.length];
      if (!((a[0] === outer[0] && a[1] === outer[1]) || (b[0] === outer[0] && b[1] === outer[1]))) continue;
      const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, horiz = a[1] === b[1];
      const sgn = horiz ? (inside(mx, my + 3) ? 1 : -1) : (inside(mx + 3, my) ? 1 : -1);
      if (horiz) box(Math.min(a[0], b[0]), Math.min(a[1], a[1] + sgn * 7), Math.max(a[0], b[0]), Math.max(a[1], a[1] + sgn * 7), 17, 31, 'sofa');
      else box(Math.min(a[0], a[0] + sgn * 7), Math.min(a[1], b[1]), Math.max(a[0], a[0] + sgn * 7), Math.max(a[1], b[1]), 17, 31, 'sofa');
    }
    P.forEach(([x, y]) => leg(x + (x === bb[0] ? 3 : -3), y + (y === bb[1] ? 3 : -3), 0, 6, 0.8, 0.5, 'metal'));
  }
  setTimeout(() => scene.traverse(o => {                           // no north arrow outside the windows
    if (o.type === 'ArrowHelper' || (o.isSprite && !groups.labels.children.includes(o) && !groups.site.children.includes(o) && !groups.exist.children.includes(o))) o.visible = false; }), 0);
  const pmrem = new THREE.PMREMGenerator(renderer);              // soft reflections for wood, steel and quartz
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
}
for (const [text,x,y,z] of D.labels) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 128;
  const ctx = c.getContext('2d'); ctx.font = 'bold 56px system-ui'; ctx.fillStyle = '#223';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, 256, 64);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(c), depthTest:false}));
  s.scale.set(8, 2, 1); s.position.set(x*IN, z || 9, -y*IN); s.renderOrder = 10; groups.labels.add(s);
}
function siteLabels(list, group, depth = false) { for (const [text, x, y, z, k, col] of (list || [])) {   // names and elevations
  const c = document.createElement('canvas'); c.width = 512; c.height = 128;
  const ctx = c.getContext('2d'); let fs = 52; ctx.font = `bold ${fs}px system-ui`;
  while (ctx.measureText(text).width > 464 && fs > 20) { fs -= 2; ctx.font = `bold ${fs}px system-ui`; }
  const w = Math.min(500, ctx.measureText(text).width + 36);
  ctx.fillStyle = 'rgba(255,255,255,0.88)'; ctx.fillRect(256 - w / 2, 22, w, 84);
  ctx.fillStyle = col || '#223'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, 256, 64);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({map:tex, depthTest:depth, toneMapped:false}));
  s.scale.set(8 * k, 2 * k, 1); s.position.set(x*IN, z, -y*IN); s.renderOrder = 11; group.add(s);
} }
siteLabels(D.site_labels, groups.site); siteLabels(D.exist_labels, groups.exist, true);   // the house hides these
{ const g = new THREE.BufferGeometry(), pos = [];                     // the existing ground, see-through
  for (const t of (D.exist_tris || [])) for (const [x, y, z] of t) pos.push(...V(x, y, z).toArray());
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({color: 0x8d6e63, transparent: true, opacity: 0.38,
    side: THREE.DoubleSide, depthWrite: false}));
  m.renderOrder = 9; groups.exist.add(m);
  const lm = new THREE.LineDashedMaterial({color: 0x6d4c41, dashSize: 0.8, gapSize: 0.5});
  for (const pl of (D.exist_lines || [])) {
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pl.map(([x, y, z]) => V(x, y, z))), lm);
    l.computeLineDistances(); groups.exist.add(l); } }
{ const lm = new THREE.LineBasicMaterial({color: 0x1f6f43});        // finished-grade contours, 1'
  for (const pl of (D.site_lines || [])) {
    const g = new THREE.BufferGeometry().setFromPoints(pl.map(([x, y, z]) => V(x, y, z)));
    groups.site.add(new THREE.Line(g, lm)); } }
// Roofs, gable ends and clerestories as triangles. The main model also carries alternative roofs
// (D.roof_options), one shown at a time through the Roof selector.
function addTris(all, group) {
  for (const [k, tris] of Object.entries(all || {})) {
    const pos = [];
    for (const t of tris) for (const [x,y,z] of t) pos.push(...V(x,y,z).toArray());
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
    const material = mat(k); material.side = THREE.DoubleSide;
    const m = new THREE.Mesh(g, material); m.castShadow = m.receiveShadow = k !== 'glass'; if (k === 'glass') m.renderOrder = 10;
    group.add(m);
    if (k !== 'glass') group.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 20), EDGE));
  }
  groups.roof.add(group);
  return group;
}
const roofChoices = [addTris(D.tris, new THREE.Group())];
const roofSel = document.getElementById('roofopt');
for (const [label, tris] of Object.entries(D.roof_options || {})) {
  const g = addTris(tris, new THREE.Group()); g.visible = false; roofChoices.push(g);
  roofSel.add(new Option(label, roofChoices.length - 1));
}
if (roofChoices.length > 1) roofSel.style.display = '';
const cportSel = document.getElementById('cportopt'), cportChoices = [];   // carport roof styles; first = plan
for (const [label, tris] of Object.entries(D.carport_options || {})) {
  const g = addTris(tris, new THREE.Group()); groups.roof.remove(g); scene.add(g);
  g.visible = !cportChoices.length; cportChoices.push(g); cportSel.add(new Option(label, cportChoices.length - 1));
}
if (cportChoices.length) document.getElementById('cportrow').style.display = '';
cportSel.onchange = () => cportChoices.forEach((g, i) => g.visible = i === +cportSel.value);
const roofFlat = new Set(D.roof_flat || []);
const pickCeiling = () => { const hasCut = ceilCut.children.length > 0, flat = roofFlat.has(+roofSel.value);
  ceilCut.visible = hasCut && !flat; ceilFull.visible = !hasCut || flat; };
roofSel.onchange = () => { roofChoices.forEach((g, i) => g.visible = i === +roofSel.value); pickCeiling(); };
pickCeiling();
groups.ceil.visible = false;
// Invisible roof that still casts shadows (hidden objects don't cast in
// three.js, so the ceiling never did): house outline incl. the corner porch,
// 24" eaves, just above the ceiling. Sun only reaches inside through glass.
const roofCaster = (() => {
  const shape = new THREE.Shape(D.roof.map(([x,y])=>new THREE.Vector2(x*IN, -y*IN)));
  const g = new THREE.ExtrudeGeometry(shape, {depth:0.5, bevelEnabled:false}); g.rotateX(Math.PI/2);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({colorWrite:false, depthWrite:false}));
  m.position.y = (D.roof_z)*IN; m.castShadow = true; scene.add(m); return m;
})();
const ctr = new THREE.Vector3(D.center[0]*IN, 0, -D.center[1]*IN);
// Sun position for Altadena (34.19 N), solar time.
// World axes follow the PLAN: x = plan west, y = up, z = plan north.
// Plan north is NOT true north: per the topographic survey (CA State Plane V),
// the street (plan north) lot line runs S67°36'30"E (112.4 deg) and the side
// lines N22°23'00"E, so plan north points 22.4 deg east of true north.
const LAT = 34.19 * Math.PI/180;
const PLAN_N = 22.4 * Math.PI/180;      // true azimuth of plan north
function placeSun() {
  const day = +document.getElementById('day').value, hr = +document.getElementById('hour').value;
  const dec = 23.44*Math.PI/180 * Math.sin(2*Math.PI*(284+day)/365);
  const H = (hr-12)*15*Math.PI/180;
  const alt = Math.asin(Math.sin(LAT)*Math.sin(dec) + Math.cos(LAT)*Math.cos(dec)*Math.cos(H));
  const azS = Math.atan2(Math.sin(H), Math.cos(H)*Math.sin(LAT) - Math.tan(dec)*Math.cos(LAT)); // from south, + west
  const east = -Math.cos(alt)*Math.sin(azS), north = -Math.cos(alt)*Math.cos(azS), up = Math.sin(alt);
  // true (east, north) -> plan (east, north)
  const pe = east*Math.cos(PLAN_N) - north*Math.sin(PLAN_N);
  const pn = north*Math.cos(PLAN_N) + east*Math.sin(PLAN_N);
  sun.target.position.copy(ctr);
  sun.position.set(ctr.x - pe*150, up*150, ctr.z + pn*150);
  sun.intensity = alt > 0 ? 2.2 : 0;
  const h = Math.floor(hr), m = Math.round((hr-h)*60);
  document.getElementById('hourTxt').textContent =
    `${((h+11)%12)+1}:${String(m).padStart(2,'0')} ${h<12?'am':'pm'} · sun ${Math.max(0,alt*180/Math.PI).toFixed(0)}° up`;
}
// True-north arrow in the front yard (west of the driveway).
{
  const dir = new THREE.Vector3(Math.sin(PLAN_N), 0, Math.cos(PLAN_N));   // true north in plan world
  const base = new THREE.Vector3(D.center[0]*IN + 25, 0.5, -10*IN);
  scene.add(new THREE.ArrowHelper(dir, base, 14, 0xc0392b, 4, 2.5));
  const c = document.createElement('canvas'); c.width = 128; c.height = 128;
  const g = c.getContext('2d'); g.font = 'bold 96px system-ui'; g.fillStyle = '#c0392b';
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('N', 64, 64);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(c)}));
  s.scale.set(4, 4, 1); s.position.copy(base).addScaledVector(dir, 18).setY(2); scene.add(s);
}
document.getElementById('day').onchange = placeSun;
document.getElementById('hour').oninput = placeSun;
placeSun();
function startView() {                             // farther back on a narrow (phone) screen, so the house fits
  const k = Math.max(1, 1.15 / camera.aspect);
  camera.position.set(ctr.x - 30*k, 70*k, ctr.z + 75*k);
}
startView();
const orbit = new OrbitControls(camera, renderer.domElement); orbit.target.copy(ctr); orbit.update();
orbit.panSpeed = 1.75;                   // right-drag pans faster...
orbit.screenSpacePanning = false;        // ...and slides along the ground instead of up into the sky
// Trackpad pinches arrive as ctrl+wheel events with tiny deltas, so they zoom far slower than a
// mouse wheel; boost the zoom speed for those events only.
const PINCH_ZOOM = 6;
renderer.domElement.addEventListener('wheel', e => { orbit.zoomSpeed = e.ctrlKey ? PINCH_ZOOM : 1; },
                                     {capture: true, passive: true});
// Two-finger touch drags pan; the pinch zoom only kicks in once the fingers clearly spread or
// close, so a plain drag doesn't bob the camera up and down. zoomSpeed 0 (not enableZoom
// false) keeps OrbitControls tracking the finger distance, so zoom resumes without a jump.
{
  const tp = new Map(); let pinch0 = 0;
  const spread = () => { const [a, b] = [...tp.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  const el = renderer.domElement;
  el.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'touch') return;
    tp.set(e.pointerId, [e.clientX, e.clientY]);
    if (tp.size === 2) { pinch0 = spread(); orbit.zoomSpeed = 0; }
  }, true);
  el.addEventListener('pointermove', e => {
    if (!tp.has(e.pointerId)) return;
    tp.set(e.pointerId, [e.clientX, e.clientY]);
    if (tp.size === 2 && orbit.zoomSpeed === 0 && pinch0 && Math.abs(spread() / pinch0 - 1) > 0.12) orbit.zoomSpeed = 1;
  }, true);
  const lift = e => { tp.delete(e.pointerId); if (tp.size < 2) { orbit.zoomSpeed = 1; pinch0 = 0; } };
  el.addEventListener('pointerup', lift, true); el.addEventListener('pointercancel', lift, true);
}
const walk = new PointerLockControls(camera, document.body);
const keys = {};
addEventListener('keydown', e=>keys[e.code]=true); addEventListener('keyup', e=>keys[e.code]=false);
// A key held while leaving walk mode (Esc, alt-tab) never sends its keyup, so it would stay
// "pressed" next time: forget every key whenever walk mode starts or ends, or the page loses focus.
const releaseKeys = () => { for (const k in keys) keys[k] = false; };
walk.addEventListener('lock', releaseKeys); walk.addEventListener('unlock', releaseKeys);
addEventListener('blur', releaseKeys);
document.addEventListener('visibilitychange', releaseKeys);
const uiBox = document.getElementById('ui'), menuBtn = document.getElementById('menubtn');   // phones: fold the menu
menuBtn.addEventListener('click', () => {
  const open = uiBox.classList.toggle('open');
  menuBtn.textContent = open ? 'Close' : 'Menu'; menuBtn.setAttribute('aria-expanded', open);
});
document.getElementById('walk2').addEventListener('click', () => document.getElementById('walk').click());
const isTouch = matchMedia('(pointer: coarse)').matches || navigator.maxTouchPoints > 0;
if (isTouch) document.getElementById('help').textContent =
  'Orbit: drag · pinch to zoom · two fingers to pan. Walk: tap the button, move with the stick, drag to look.';
function toEntry() {
  camera.position.set(D.entry[0]*IN, 63.5*IN, -D.entry[1]*IN);  // inside the foyer, eye height 5'-3 1/2"
  camera.lookAt(D.entry[0]*IN, 63.5*IN, -D.entry[1]*IN - 10);    // (a 5'-8" person), facing south
}
function toOrbit() { orbit.enabled = true; startView(); orbit.target.copy(ctr); orbit.update(); }
walk.addEventListener('unlock', toOrbit);

// ---- touch walk: left stick moves, dragging anywhere else turns the view ------
const stick = document.getElementById('stick'), knob = document.getElementById('knob');
const exitBtn = document.getElementById('exitwalk');
const tw = {on:false, jx:0, jy:0, stickId:null, lookId:null, lx:0, ly:0, yaw:0, pitch:0};
function startTouchWalk() {
  toEntry(); orbit.enabled = false;
  const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
  tw.yaw = e.y; tw.pitch = e.x; tw.on = true;
  stick.style.display = exitBtn.style.display = 'block';
  document.getElementById('ui').style.display = document.getElementById('help').style.display = 'none';
}
function stopTouchWalk() {
  tw.on = false; tw.jx = tw.jy = 0; tw.stickId = tw.lookId = null; knob.style.transform = '';
  stick.style.display = exitBtn.style.display = 'none';
  document.getElementById('ui').style.display = document.getElementById('help').style.display = '';
  toOrbit();
}
exitBtn.onclick = stopTouchWalk;
function setStick(ev) {
  const r = stick.getBoundingClientRect(), R = r.width / 2;
  let dx = ev.clientX - (r.left + R), dy = ev.clientY - (r.top + R);
  const m = Math.hypot(dx, dy), lim = R - 10;
  if (m > lim) { dx *= lim / m; dy *= lim / m; }
  tw.jx = dx / lim; tw.jy = dy / lim;
  knob.style.transform = `translate(${dx}px,${dy}px)`;
}
stick.addEventListener('pointerdown', ev => { tw.stickId = ev.pointerId; stick.setPointerCapture(ev.pointerId); setStick(ev); });
stick.addEventListener('pointermove', ev => { if (ev.pointerId === tw.stickId) setStick(ev); });
const releaseStick = ev => { if (ev.pointerId === tw.stickId) { tw.stickId = null; tw.jx = tw.jy = 0; knob.style.transform = ''; } };
stick.addEventListener('pointerup', releaseStick); stick.addEventListener('pointercancel', releaseStick);
const cv = renderer.domElement;
cv.addEventListener('pointerdown', ev => { if (tw.on && tw.lookId === null) { tw.lookId = ev.pointerId; tw.lx = ev.clientX; tw.ly = ev.clientY; } });
cv.addEventListener('pointermove', ev => {
  if (!tw.on || ev.pointerId !== tw.lookId) return;
  tw.yaw -= (ev.clientX - tw.lx) * 0.005; tw.pitch -= (ev.clientY - tw.ly) * 0.005;
  tw.pitch = Math.max(-1.4, Math.min(1.4, tw.pitch)); tw.lx = ev.clientX; tw.ly = ev.clientY;
});
const releaseLook = ev => { if (ev.pointerId === tw.lookId) tw.lookId = null; };
cv.addEventListener('pointerup', releaseLook); cv.addEventListener('pointercancel', releaseLook);

document.getElementById('walk').onclick = () => {
  if (isTouch) { startTouchWalk(); return; }
  toEntry(); orbit.enabled = false; walk.lock();
};
if (location.hash === '#touchwalk') startTouchWalk();         // test hook
const bind = (id, g) => document.getElementById(id).onchange = e => g.visible = e.target.checked;
bind('furn', groups.furn); bind('labels', groups.labels); bind('sitelab', groups.site); bind('existg', groups.exist);
groups.labels.visible = false; groups.site.visible = false; groups.exist.visible = false;   // off by default
if (location.hash.includes('elevations')) { groups.site.visible = true; document.getElementById('sitelab').checked = true; }   // #elevations, #roof+elevations
if (location.hash.includes('existing')) { groups.exist.visible = true; document.getElementById('existg').checked = true; }     // #existing
 bind('roofsh', roofCaster); bind('grid', gridGroup);
// With the roof on, the flat ceilings show too (whatever the Ceiling box says): otherwise the wing's walls,
// which stop at the 9' ceiling under the attic, look as if they fall short of the roof.
const ceilChk = document.getElementById('ceil'), roofChk = document.getElementById('roofvis');
const syncCeil = () => { groups.ceil.visible = ceilChk.checked || (roofChk.checked && Object.keys(D.tris || {}).length > 0); };
ceilChk.onchange = syncCeil;
roofChk.onchange = e => { groups.roof.visible = e.target.checked; syncCeil(); };
// Outlines on every face: handy for reading the model, but they also draw the seams between wall
// pieces, which a real stucco wall doesn't have. One shared material, so one switch hides them all.
document.getElementById('edges').onchange = e => { EDGE.visible = e.target.checked; };
const lookSel = document.getElementById('look'); lookSel.value = LOOK;
lookSel.onchange = () => { const u = new URL(location.href);
  if (lookSel.value === 'mcm') u.searchParams.set('look', 'mcm'); else u.searchParams.delete('look'); location.href = u.href; };
if (LOOK === 'mcm') {                                            // the finished look: no CAD lines or grid
  EDGE.visible = false; document.getElementById('edges').checked = false;
  gridGroup.visible = false; document.getElementById('grid').checked = false;
}
if (location.hash.includes('smooth')) { EDGE.visible = false; document.getElementById('edges').checked = false; }
if (D.roof_hidden && !location.hash.includes('roof')) {     // main model opens with the roof off (#roof shows it)
  groups.roof.visible = false; document.getElementById('roofvis').checked = false;
} else if (location.hash.includes('roof')) {                // exterior view: room labels would float over the roof
  groups.labels.visible = false; document.getElementById('labels').checked = false;
}
syncCeil();
{ const h = location.hash;
  const pick = h.includes('split-wide') ? 0 : h.includes('split') ? 2 : h.includes('gable') ? 1 : h.includes('shed') ? 3 : 0;
  if (pick && pick < roofChoices.length) { roofSel.value = String(pick); roofSel.onchange(); } }   // #roof-gable; #roof-split; #roof-shed (#roof-split-wide: the plan)
if (!Object.keys(D.tris || {}).length) document.getElementById('roofrow').style.display = 'none';
const clock = new THREE.Clock();
renderer.setAnimationLoop(()=>{
  const dt = clock.getDelta();
  if (walk.isLocked) {
    const v = 6*dt;   // ft/s
    if (keys.KeyW||keys.ArrowUp) walk.moveForward(v);
    if (keys.KeyS||keys.ArrowDown) walk.moveForward(-v);
    if (keys.KeyA||keys.ArrowLeft) walk.moveRight(-v);
    if (keys.KeyD||keys.ArrowRight) walk.moveRight(v);
  }
  if (tw.on) {
    camera.rotation.set(tw.pitch, tw.yaw, 0, 'YXZ');
    const v = 6*dt;   // ft/s at full stick
    walk.moveForward(-tw.jy * v); walk.moveRight(tw.jx * v);
  }
  renderer.render(scene, camera);
});
addEventListener('resize', ()=>{ camera.aspect = innerWidth/innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
</script></body></html>
"""


def write_model(sc: Scene, out_dir: Path, meta: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    data = {"quads": sc.quads, "boxes": sc.boxes, "cyls": sc.cyls, "polys": sc.polys,
            "tris": sc.tris, "mesh": sc.mesh, "items": sc.items, "mat": sc.mat, "labels": sc.labels, **meta, "roof_z": CEIL + 14.0}
    (out_dir / "house.html").write_text(HTML.replace("__DATA__", json.dumps(data)))
    write_obj(sc, out_dir / "house.obj")
    print("walls", len(sc.quads["wall"]), "windows", len(sc.quads["glass"]),
          "boxes", sum(len(v) for v in sc.boxes.values()), "labels", len(sc.labels))
    print("wrote", out_dir / "house.html")


def add_vault_ceiling(sc, vault):
    """A second flat ceiling with the vaulted great room cut out, shown instead of the full one
    when the chosen roof vaults the great room."""
    from shapely.geometry import Polygon
    full = Polygon(sc.polys["ceiling"][0][0])
    cut = full.difference(vault)
    for poly in getattr(cut, "geoms", [cut]):
        if poly.area > 144:
            sc.polys["ceiling_cut"].append([[list(p) for p in poly.exterior.coords[:-1]], CEIL, CEIL + 1])


STREET_W = 240.0                                  # street shown 20' out from the edge of pavement


def add_street(sc, xs, step):
    """Laurel Drive, the parkway and the lot, told apart: the street in asphalt (surveyed at its edge; beyond it a
    typical 2% rise to the crown, approximate), red lot lines and a white edge-of-pavement line on the ground,
    and labels with the surveyed edge elevations and the finished grade at the front lot line."""
    import schematic as S
    import site_grade as G
    ep, FFE, zin = S.EDGE_OF_PAVEMENT, G.FFE, G.zin

    def zst(x, y):
        return (G.edge(x) + 0.02 * max(0.0, ep - y) / 12 - FFE) * 12
    ys = [ep - STREET_W + step * j for j in range(int(STREET_W / step) + 1)]
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            a, b = [xs[i], ys[j], zst(xs[i], ys[j]) - 1], [xs[i + 1], ys[j], zst(xs[i + 1], ys[j]) - 1]
            c, d = [xs[i + 1], ys[j + 1], zst(xs[i + 1], ys[j + 1]) - 1], [xs[i], ys[j + 1], zst(xs[i], ys[j + 1]) - 1]
            sc.mesh["asphalt"] += [[a, b, c], [a, c, d]]

    def ribbon(mat, a, b, w=4.0, seg=12.0, zf=zin):
        """A flat band w wide lying just above the ground from a to b."""
        import math
        L = math.hypot(b[0] - a[0], b[1] - a[1]); n = max(1, math.ceil(L / seg))
        nx, ny = -(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2
        for k in range(n):
            p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            q = (a[0] + (b[0] - a[0]) * (k + 1) / n, a[1] + (b[1] - a[1]) * (k + 1) / n)
            zp, zq = zf(*p) + 0.6, zf(*q) + 0.6
            sc.mesh[mat] += [[[p[0] - nx, p[1] - ny, zp], [q[0] - nx, q[1] - ny, zq], [q[0] + nx, q[1] + ny, zq]],
                             [[p[0] - nx, p[1] - ny, zp], [q[0] + nx, q[1] + ny, zq], [p[0] + nx, p[1] + ny, zp]]]
    x0, x1, ld = S.LOT_X0, S.LOT_X0 + S.LOT_W, S.LOT_D
    for a, b in (((x0, 0.0), (x1, 0.0)), ((x0, 0.0), (x0, ld)), ((x1, 0.0), (x1, ld)), ((x0, ld), (x1, ld))):
        ribbon("pl_line", a, b, w=5.0)                                 # the lot lines
    ribbon("ep_line", (x0, ep), (x1, ep), w=5.0, zf=lambda x, y: zst(x, y + 1))   # the edge of pavement
    for xx in (x0, x1):                                                 # the parkway's ends (the lot's frontage)
        ribbon("ep_line", (xx, ep), (xx, 0.0), w=2.5)
    ft = lambda z_: z_ - FFE                                            # noqa: E731  feet above the floor
    lab = []
    for x, z_ in zip(G.EP_X, G.EP_Z):                                   # the surveyed edge of pavement
        if x0 <= x <= x1:
            lab.append([f"EP {z_:.2f}", x, ep - 14, ft(z_) + 1.5, 1.1, "#111"])
    for x in (60.0, 420.0, 700.0, 1000.0, 1300.0):                      # finished grade at the front lot line
        lab.append([f"PL {G.fg(x, 1.0):.1f}", x, 10.0, ft(G.fg(x, 1.0)) + 1.5, 1.1, "#b71c1c"])
    lab += [["LAUREL DRIVE", 700.0, ep - 150, ft(G.edge(700.0)) + 4.5, 2.2, "#111"],
            ["(past the edge: approximate)", 700.0, ep - 150, ft(G.edge(700.0)) + 2.2, 1.4, "#444"],
            ["EDGE OF PAVEMENT", 520.0, ep - 40, ft(G.edge(520.0)) + 3.2, 1.3, "#111"],
            ["PARKWAY (County)", 1000.0, ep / 2, ft(G.fg(1000.0, ep / 2)) + 3.2, 1.4, "#33691e"],
            ["PROPERTY LINE", 520.0, 30.0, ft(G.fg(520.0, 1.0)) + 3.2, 1.3, "#b71c1c"]]
    lab += spot_elevations()
    lines, clab = contour_lines()
    sc.meta["site_labels"] = lab + clab
    sc.meta["site_lines"] = lines
    sc.meta["exist_tris"], sc.meta["exist_lines"], sc.meta["exist_labels"] = existing_grade()


def existing_grade(step=24.0):
    """The surveyed existing ground (from the survey's surface, as on the grading sheets): a see-through surface
    over the lot and parkway (above the finished ground = cut, below it = fill) and its 1' contours at their true
    elevations, each level labelled once. Model inches above the floor."""
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import schematic as S
    import site_grade as G
    G.fg(0.0, 0.0)
    z, FFE = G._C["z"], G.FFE
    xs = np.arange(S.LOT_X0, S.LOT_X0 + S.LOT_W + 0.1, step)
    ys = np.arange(S.EDGE_OF_PAVEMENT, S.LOT_D + 0.1, step)
    E = np.array([[z(x, y) for x in xs] for y in ys])
    zi = lambda v: (v - FFE) * 12                                             # noqa: E731
    zs = lambda v: zi(v) - 1.0       # noqa: E731  the surface 1" down: shows only where the ground is cut
    tris = []
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            q = [E[j, i], E[j, i + 1], E[j + 1, i + 1], E[j + 1, i]]
            if any(v != v for v in q):
                continue
            a, b = [xs[i], ys[j], zs(q[0])], [xs[i + 1], ys[j], zs(q[1])]
            c, d = [xs[i + 1], ys[j + 1], zs(q[2])], [xs[i], ys[j + 1], zs(q[3])]
            tris += [[a, b, c], [a, c, d]]
    from shapely.geometry import Point, Polygon
    house = Polygon(Z_FOOT()).buffer(24)
    fx = np.arange(S.LOT_X0, S.LOT_X0 + S.LOT_W + 0.1, 12.0)
    fy = np.arange(S.EDGE_OF_PAVEMENT, S.LOT_D + 0.1, 12.0)
    F = np.array([[z(x, y) for x in fx] for y in fy])
    lv = np.arange(np.floor(np.nanmin(F)) + 1, np.ceil(np.nanmax(F)), 1.0)
    fig = plt.figure()
    cs = plt.contour(fx, fy, np.ma.masked_invalid(F), levels=lv)
    lines, labs = [], []
    for lvl, segs in zip(cs.levels, cs.allsegs):
        best = None
        for seg in segs:
            if len(seg) < 3:
                continue
            lines.append([[float(x), float(y), zi(lvl) + 0.5] for x, y in seg])
            out = [p for p in seg if not house.contains(Point(*p))]         # label it outside the house
            if len(out) < 3:
                continue
            L = float(np.sum(np.hypot(*np.diff(seg, axis=0).T)))
            if best is None or L > best[0]:
                best = (L, out[len(out) // 2])
        if best and best[0] > 60:
            labs.append([f"{lvl:.0f} existing", float(best[1][0]), float(best[1][1]), lvl - FFE + 1.0, 0.9, "#6d4c41"])
    plt.close(fig)
    return tris, lines, labs


def spot_elevations():
    """Finished-grade spot elevations at the places that matter, as site labels (feet above the floor)."""
    import schematic as S
    import site_grade as G
    import grading_proposal as GP
    fg, FFE = G.fg, G.FFE
    cx0, cy0, cx1, cy1 = S.CARPORT
    pts = [("FLOOR", (S.E + S.W) / 2, (S.N + S.S) / 2, FFE + 0.0),
           ("carport drain", (cx0 + cx1) / 2, cy0 + 6, None), ("carport", (cx0 + cx1) / 2, cy1 - 12, None),
           ("driveway at PL", (cx0 + cx1) / 2, 2, None), ("entry court", (S.ENTRY_COURT[0] + S.ENTRY_COURT[2]) / 2, (S.ENTRY_COURT[1] + S.ENTRY_COURT[3]) / 2, None),
           ("front yard at house", 900, S.N - 6, None), ("front yard at PL", 900, 4, None),
           ("courtyard at slider", S.E - 30, 550, None), ("courtyard drain", *G.AD_T, None),
           ("upper terrace", S.E + 60, G.RS_Y, None), ("upper terrace at seat wall", G.TER_X - 16, G.RS_Y + 30, None),
           ("lower terrace at seat wall", G.TER_X + 16, G.RS_Y + 30, None), ("lower terrace", 980, G.RS_Y, None),
           ("sump corner", *G.SUMP, None), ("rear yard at fence", 1000, S.LOT_D - 4, None),
           ("gate landing", S.W + 60, S.N + 24, None),
           ("side yard between flights", S.W + 60, (G.side_layout()[1][2][1] + G.side_layout()[1][3][0]) / 2, None),
           ("bin pad", S.LOT_X0 + 40, cy0 - 60, None)]
    out = []
    for name, x, y, z_ in pts:
        z_ = fg(x, y) if z_ is None else z_
        h = (z_ - FFE) + (4.0 if name == "FLOOR" else 1.6)
        out.append([f"{name} {z_:.2f}" if name == "FLOOR" else f"{name} {z_:.1f}", x, y, h, 0.95, "#0d47a1"])
    return out


def contour_lines(step=12.0):
    """Finished-grade contours at 1' (lot and parkway; not through the house) as polylines in plan inches, draped
    just above the ground, and a label on each level's longest line."""
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import schematic as S
    import site_grade as G
    from shapely.geometry import Point, Polygon
    house = Polygon(Z_FOOT()).buffer(2)
    xs = np.arange(S.LOT_X0, S.LOT_X0 + S.LOT_W + 0.1, step)
    ys = np.arange(S.EDGE_OF_PAVEMENT, S.LOT_D + 0.1, step)
    Zg = np.array([[np.nan if house.contains(Point(x, y)) else G.fg(x, y) for x in xs] for y in ys])
    lv = np.arange(np.floor(np.nanmin(Zg)) + 1, np.ceil(np.nanmax(Zg)), 1.0)
    fig = plt.figure()
    cs = plt.contour(xs, ys, np.ma.masked_invalid(Zg), levels=lv)
    lines, labs = [], []
    for lvl, segs in zip(cs.levels, cs.allsegs):
        best = None
        for seg in segs:
            if len(seg) < 3:
                continue
            lines.append([[float(x), float(y), G.zin(float(x), float(y)) + 1.0] for x, y in seg])
            L = float(np.sum(np.hypot(*np.diff(seg, axis=0).T)))
            if best is None or L > best[0]:
                best = (L, seg[len(seg) // 2])
        if best and best[0] > 60:
            x, y = best[1]
            labs.append([f"{lvl:.0f}", float(x), float(y), lvl - G.FFE + 0.7, 0.55, "#1f6f43"])
    plt.close(fig)
    return lines, labs


def apply_grade(sc, step=24.0):
    import schematic as S
    """The finished grade (scripts/site_grade.py, per the grading proposal GP-1) instead of the flat ground:
    a terrain mesh coloured by surface, the foundation showing where the grade drops below the floor, the
    fences following the ground, and the courtyard's low wall, seat wall and steps."""
    import site_grade as G
    import grading_proposal as GP
    from shapely.geometry import Point, Polygon
    zin = G.zin
    flat = {k: [Polygon(p[0]) for p in sc.polys.get(k, [])] for k in ("lawn", "pavers")}
    flat["gravel"] = [Polygon(p[0]) for p in sc.polys["concrete"] if p[2] == 3.0]     # bin pad, gravel strip
    sc.polys["concrete"] = [p for p in sc.polys["concrete"] if p[2] != 3.0]
    drive = Polygon(S.driveway_outline())
    sc.polys["ground"] = []
    sc.polys["lawn"] = []
    sc.polys["concrete"] = [p for p in sc.polys["concrete"] if p[2] != 1.0]          # the driveway: in the terrain
    house = Polygon(Z_FOOT())
    cx0, cy0, cx1, cy1 = S.CARPORT
    x0, x1, y0, y1 = S.LOT_X0, S.LOT_X0 + S.LOT_W, S.EDGE_OF_PAVEMENT, S.LOT_D
    xs = [x0 + step * i for i in range(int((x1 - x0) / step) + 1)] + [x1]
    xs = sorted(set(xs + [S.E, S.E + 8.0, G.TER_X - 4, G.TER_X + 4]))   # break at the low wall and the seat wall (no
    ys = [y0 + step * j for j in range(int((y1 - y0) / step) + 1)] + [y1]   # sloping cell across it)
    Zg = [[zin(x - 0.01 if x == S.E else x, y) for x in xs] for y in ys]   # the wall's courtyard face takes the
                                                                         # courtyard's grade, its other face the terrace's
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            pt = Point(cx, cy)
            if house.contains(pt) or (cx0 < cx < cx1 and cy0 < cy < cy1):
                continue                                                 # the slab and the carport slab
            k = ("concrete" if drive.contains(pt) or any(p.contains(pt) for p in flat["gravel"])
                 else "lawn" if any(p.contains(pt) for p in flat["lawn"])
                 else "pavers" if any(p.contains(pt) for p in flat["pavers"])
                 else "parkway" if cy < 0 else "ground")
            a, b = [xs[i], ys[j], Zg[j][i] - 1], [xs[i + 1], ys[j], Zg[j][i + 1] - 1]
            c, d = [xs[i + 1], ys[j + 1], Zg[j + 1][i + 1] - 1], [xs[i], ys[j + 1], Zg[j + 1][i] - 1]
            sc.mesh[k] += [[a, b, c], [a, c, d]]
    add_street(sc, xs, step)
    from shapely.geometry import box as sbox
    entry = sbox(*S.ENTRY_COURT).buffer(2)                               # site pavers now in the terrain; the
    sc.polys["pavers"] = [p for p in sc.polys["pavers"] if Polygon(p[0]).within(entry)]   # entry court stays

    def strip(mat, a, b, lo, hi, seg=12.0, level=None):
        """A vertical band from a to b, its bottom lo(x, y) and top hi(x, y), in short pieces. level=h: fence
        panels about seg long with level tops h above the higher end, stepping with the ground."""
        import math
        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / seg))
        for k in range(n):
            p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            q = (a[0] + (b[0] - a[0]) * (k + 1) / n, a[1] + (b[1] - a[1]) * (k + 1) / n)
            lp, lq = lo(*p), lo(*q)
            if level is not None:
                hp = hq = max(lp, lq) + level
                sc.mesh[mat] += [[[*p, lp], [*q, lq], [*q, hq]], [[*p, lp], [*q, hq], [*p, hp]]]
                continue
            hp, hq = hi(*p), hi(*q)
            if hp - lp < 0.5 and hq - lq < 0.5:
                continue
            sc.mesh[mat] += [[[*p, lp], [*q, lq], [*q, hq]], [[*p, lp], [*q, hq], [*p, hp]]]
    foot = Z_FOOT()                                                      # foundation showing below the floor,
    hp = Polygon(foot)                                                   # a hair outside the slab's edge
    for a, b in zip(foot, foot[1:] + foot[:1]):
        import math
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if hp.contains(Point(mx + nx, my + ny)):
            nx, ny = -nx, -ny
        o = 0.4
        strip("exterior", (a[0] + nx * o, a[1] + ny * o), (b[0] + nx * o, b[1] + ny * o),
              lambda x, y: min(0.0, zin(x, y) - 2), lambda x, y: 0.0)
    fences = sc.quads.pop("fence", [])                                   # fences on the finished grade
    for xa, ya, xb, yb, za, zb in fences:
        h = zb - za
        lo = lambda x, y: zin(x, y) - 1
        strip("fence", (xa, ya), (xb, yb), lo, None, seg=72.0, level=h)   # 6' panels
    inside = Polygon(foot)                                               # things standing on the ground outside
    for k, items in sc.boxes.items():                                    # the house drop to the finished grade
        for bx in items:
            cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
            if bx[4] <= 0.5 and not inside.buffer(-1).contains(Point(cx, cy)) and k not in ("roof", "post"):
                d = zin(cx, cy)
                if abs(d) > 1:
                    bx[4] += d; bx[5] += d
    for k, items in sc.cyls.items():
        for cl in items:
            if cl[3] <= 0.5 and not inside.buffer(-1).contains(Point(cl[0], cl[1])):
                d = zin(cl[0], cl[1]); cl[3] += d; cl[4] += d
    for k in ("concrete", "planter", "pavers"):
        for p in sc.polys.get(k, []):
            c = Polygon(p[0]).centroid
            if p[1] <= 0.5 and not inside.contains(c):
                d = zin(c.x, c.y)
                if abs(d) > 1:
                    p[1] += d; p[2] += d
    t = (GP.TERRACE - G.FFE) * 12                                       # courtyard: low wall, seat wall, steps
    for ya, yb, top in ((S.S, GP.STEP_Y[0], t + 2), (GP.STEP_Y[0], GP.STEP_Y[1], t), (GP.STEP_Y[1], S.LOT_D, t + 2)):
        sc.boxes["concrete"].append([S.E, ya, S.E + 8, yb, (GP.BASE - G.FFE) * 12 - 2, top])   # in line with the house's
                                                                         # east face; flush with the courtyard at the steps
    for ya, yb in ((GP.CY0, S.S), (S.S, (S.S + S.LOT_D) / 2), ((S.S + S.LOT_D) / 2, S.LOT_D)):   # the east-line wall
        sc.boxes["concrete"].append([GP.L0, ya, GP.L0 + GP.EWALL, yb, t - 12, (GP.east_tw((ya + yb) / 2) - G.FFE) * 12])
    for k in range(3):
        top = t - (k + 1) * (t - (GP.BASE - G.FFE) * 12) / 4
        sc.boxes["concrete"].append([S.E + 8, GP.STEP_Y[0], S.E + 8 + 11 * (k + 1), GP.STEP_Y[1], (GP.BASE - G.FFE) * 12 - 2, top])
    for ya, yb, top_ in G.side_layout()[1]:                              # west side yard: two flights of 3 steps
        top = (top_ - G.FFE) * 12
        sc.boxes["concrete"].append([G.SIDE_PATH[0], ya, G.SIDE_PATH[1], yb, top - 8, top])
    lo = (G.TER_2 - G.FFE) * 12                                          # rear terraces: seat wall along the step,
    segs = [(S.S, G.TER_STEPS[0]), (G.TER_STEPS[1], G.WALL_END)]       # stopping 3' short of the fence
    for ya, yb in segs:                                                  # and steps through it
        top = (G.ter_wall_top((ya + yb) / 2) - G.FFE) * 12
        bot = min(lo, (G.fg(G.TER_X + 6, yb) - G.FFE) * 12) - 3
        sc.boxes["concrete"].append([G.TER_X - 4, ya, G.TER_X + 4, yb, bot, top])
    up = (G.terrace(G.TER_X - 7) - G.FFE) * 12
    for k in range(3):
        top = up - (k + 1) * (up - lo) / 3
        sc.boxes["concrete"].append([G.TER_X - 4, G.TER_STEPS[0], G.TER_X + 4 + 12 * (k + 1), G.TER_STEPS[1], lo - 3, top + (up - lo) / 3])


def Z_FOOT():
    import schematic as S
    px, py = S.PORCH_X, S.PORCH_Y
    return [(S.E, py), (px, py), (px, S.N), (S.W, S.N), (S.W, S.S), (S.E, S.S)]


def main():
    import exterior as X        # the chosen exterior: MCM gable, stucco
    sc = build_schematic()
    X.chosen_exterior(sc)
    apply_grade(sc)
    add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    opts = X.roof_options()
    plan_boxes = {k: list(v) for k, v in sc.boxes.items()}      # the OBJ keeps the plan's carport
    cx0, cy0, cx1, cy1 = X.S.CARPORT                               # the carport's roof and posts move to the
    sc.boxes["roof"] = [b for b in sc.boxes["roof"] if b[4] != 108]   # Carport selector
    posts = [b[:4] for b in sc.boxes["post"] if b[5] == 108 and cx0 - 12 <= b[0] <= cx1 + 12 and cy0 - 12 <= b[1] <= cy1 + 12]
    sc.boxes["post"] = [b for b in sc.boxes["post"] if b[:4] not in posts]
    sc.mat["pv"] = {"color": 0x1E2A44, "roughness": 0.35}
    write_model(sc, ROOT / "renders" / "3d", {**sc.meta, "roof_hidden": True, "roof_options": opts,
                                              "carport_options": X.carport_options(posts),
                                              "roof_flat": [i + 1 for i, k in enumerate(opts) if k in X.FLAT_CEILINGS]})
    sc.boxes.update(plan_boxes)
    write_obj(sc, ROOT / "renders" / "3d" / "house.obj")


if __name__ == "__main__":
    main()
