"""Finished grade for the 3D model, per the owner's grading proposal (GP-1, scripts/grading_proposal.py).

fg(x, y) -> elevation in feet at a plan point (inches): the house pad at the floor, the civil set's front
yard, driveway and carport (C-3), the courtyard terrace, the two rear terraces, the west side yard, and the
existing survey grade elsewhere. Approximate, for the model only.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grading_proposal as GP  # noqa: E402
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402

FFE = GP.FFE
CARPORT_Z = 1435.2                               # carport slab, about 3" under the floor
PORCH_Z = 1435.42
EASE = 480.0                                     # legacy (the superseded GP sheets)
GATE = 1433.0                                    # west fence and gate line: level; the strip in front of it falls 3%
                                                 # to it from the street side, the side yard falls from it to the rear
# front yard: as the civil set (C-3), unchanged by this proposal: 1435.0 at the house, falling to his lot-line grades
CIVIL_PL_X = [356.0, 394.0, 664.0, 818.0, 959.0, 1088.0, 1218.0, 1320.0, 1358.0]
CIVIL_PL_Z = [1435.4, 1435.4, 1434.7, 1433.9, 1433.6, 1433.5, 1433.3, 1433.0, 1433.0]
EMIT = (S.LOT_X0 + S.LOT_W - 18.0, -134.0)      # the civil set's pop-up emitter in the NW parkway (C-3)
EMIT_Z = 1433.0
CT_S = (0.02, 0.01)                              # courtyard: one plane, 2% away from the house (east; hard surface within 10'), 1% to the rear
AD_T = (S.LOT_X0 + 30.0, S.LOT_D - 30.0)        # its area drain at the low (rear-east) corner
RS_Y = S.S + 114.0                               # rear drain line, about 9½' behind the house (on the civil set's rear pipe)
SUMP = (S.W + 60.0, RS_Y)                        # sump basin at the rear west corner (the lot's low point)
CH_INV = 1434.3                                  # carport channel drain outlet invert


def house_wall(x):
    """Front yard grade at the house wall: 6" under the floor (C-3)."""
    return GP.FRONT


def edge(x):
    """Street's edge (survey) opposite plan x."""
    return float(np.interp(x, EP_X, EP_Z))


def front_pl(x):
    """Front yard at the front lot line: the civil set's grades (C-3)."""
    return float(np.interp(x, CIVIL_PL_X, CIVIL_PL_Z))


def front(x, y):
    """Front yard between the house (or the entry court's seat wall) and the front line: a straight fall, as C-3."""
    ex0, ey0, ex1, ey1 = S.ENTRY_COURT
    t = min(1.0, max(0.0, (x - ex1) / 60))
    yref = ey0 + (S.N - ey0) * t
    hw = house_wall(x)
    if y >= yref:
        return hw
    return front_pl(x) + (hw - front_pl(x)) * y / yref


_C = {}
EP_X = [3, 131, 269, 369, 497, 542, 595, 701, 872, 1028, 1243, 1371]     # street's edge, surveyed (x, elevation)
EP_Z = [1437.49, 1436.69, 1436.25, 1435.8, 1435.49, 1435.46, 1435.17, 1434.93, 1434.33, 1433.51, 1433.37, 1432.76]


def _setup():
    if _C:
        return
    _, z, _ = P.survey()
    m, b = GP.rear_fit(z)
    from shapely.geometry import Polygon
    _C.update(z=z, m=m, b=b, drive=Polygon(S.driveway_outline()))
    # the west side yard's longitudinal grade: from the gate line (front) to the rear yard (back)
    _C["gate"] = GATE                                                  # the fence and gate line, graded level


TER_X = next(w[2] for w in S.WALLS if w[0] == "kitchen|pantry")   # the step between the two rear terraces: in line with the
                                                 # great room's west wall, the likely split of a slab / raised-floor foundation
TER_S = 0.025                                    # each terrace falls 2.5% west
TER_1 = 1433.1                                   # upper terrace at the courtyard wall's base (the wall about 1.9')
TER_2 = 1430.75                                  # lower terrace at the step (fitted to the natural ground)
EDGE = 24.0                                      # planted 2:1 edge inside the rear and west lines, back to natural grade
TER_STEPS = GP.STEP_Y                            # three steps through the seat wall, in line with the courtyard's steps
                                                 # (3'-6" to 6'-6" off the house)
WALL_END = S.LOT_D - 36.0                        # the seat wall stops 3' short of the rear fence, where the planted
                                                 # edge begins; the upper terrace slopes around its end
SIDE_STEPS = (S.N + 48.0, 4, 14.0, 6.5)          # legacy (the first step's y is the landing's end)
SIDE_LANDING = S.N + 48.0                        # west side yard: a 4' landing inside the gate (the meter-main's
                                                 # working space and the gate's swing on it), then two flights of
SIDE_FLIGHTS = (3, 3)                            # 3 risers (no handrail: under 4), each with a 3' landing at its foot
SIDE_RISE, SIDE_TREAD, SIDE_LAND = 6.0, 14.0, 36.0   # and the second's head, the walks between about 1-2%
SIDE_SWALE = S.W + 90.0                          # a shallow gravel swale along the walk's west edge, stepping down
                                                 # beside each flight: the side yard's water runs in it, not on the walk
SIDE_PATH = (S.W + 36.0, S.W + 84.0)             # the steps' width: 4', on the side yard's centre line
AD_U = (TER_X - 14.0, RS_Y)                      # area drains on the rear drain line: the upper terrace's, at the foot
AD_L = (980.0, RS_Y)                             # of the seat wall, and the lower terrace's, mid-way


def ter_wall_top(y):
    """Seat wall along the terrace step: about 2" above the upper terrace (so its water runs along the wall to the
    area drain at its foot instead of spilling over), about 22" above the lower terrace. It stops at WALL_END."""
    return terrace(TER_X - 7) + 0.02 * abs(RS_Y - max(y, S.S)) / 12 + 0.17


def terrace(x):
    """The rear terraces' line (at the swale): upper and lower at 2.5% west, a step between, and past the sump a
    1% fall to the west line (the overflow path)."""
    up = TER_1 - TER_S * (x - GP.WALL_X) / 12
    lo = TER_2 - TER_S * (x - TER_X) / 12
    if x <= TER_X - 4:
        return up
    if x < TER_X + 4:                                                   # the step, inside the seat wall
        t = (x - (TER_X - 4)) / 8
        return (1 - t) * (TER_1 - TER_S * (TER_X - 4 - GP.WALL_X) / 12) + t * (TER_2 - TER_S * 4 / 12)
    if x <= SUMP[0]:
        return lo
    return TER_2 - TER_S * (SUMP[0] - TER_X) / 12 - 0.01 * (x - SUMP[0]) / 12


def rear(x, y):
    """The rear yard: two terraces at 2.5% west with a 1.7' step between them; each falls 2% away from the
    house to the drain line about 9½' behind it and rises 2% to the rear line, meeting the natural ground at the rear and
    west lines with a planted 2:1 edge (no walls)."""
    t_ = terrace(x)
    a0, a1 = TER_X - 42.0, TER_X + 6.0                                 # past the seat wall's end: the upper terrace
    if y > WALL_END and a0 < x < a1:                                    # slopes down around it (about 2:1), widening
        w = min(1.0, (y - WALL_END) / 12)                               # over the first foot
        s = (x - a0) / (a1 - a0)
        t_ = (1 - w) * t_ + w * ((1 - s) * terrace(a0) + s * terrace(a1))
    g = t_ + 0.02 * abs(RS_Y - max(y, S.S)) / 12
    d = min(S.LOT_D - y, S.LOT_X0 + S.LOT_W - x)
    edge = 36.0 if TER_X - 72 <= x < TER_X else EDGE                  # 3' where the upper terrace stands highest
    if d < edge:
        e = _C["z"](x, y)
        if e == e:
            t = (edge - max(d, 0.0)) / edge
            g = (1 - t) * g + t * e
    return g


def side_layout(x=None):
    """The side yard's walk, gate to rear: [(y, z)] knots (risers as near-vertical jumps) and the step blocks
    [(y0, y1, top)], at plan x (the rear yard's grade there sets the bottom)."""
    x = S.W + 60.0 if x is None else x
    r_, tr, ld = SIDE_RISE / 12, SIDE_TREAD, SIDE_LAND
    runs = [tr * (n - 1) for n in SIDE_FLIGHTS]
    walk = (S.S - SIDE_LANDING - sum(runs) - ld * (2 * len(SIDE_FLIGHTS) - 1)) / len(SIDE_FLIGHTS)
    drop = sum(SIDE_FLIGHTS) * r_ + ld * (2 * len(SIDE_FLIGHTS) - 1) * 0.015 / 12
    s = max(0.01, (GATE - rear(x, S.S + 1) - drop) / (walk * len(SIDE_FLIGHTS) / 12))
    y, z = SIDE_LANDING, GATE
    knots, blocks = [(S.N, GATE), (y, z)], []
    for k, n in enumerate(SIDE_FLIGHTS):
        if k:                                                           # the walk, then the landing at its head
            y += walk; z -= s * walk / 12; knots.append((y, z))
            y += ld; z -= 0.015 * ld / 12; knots.append((y, z))
        for i in range(n):                                              # the risers and treads
            knots.append((y + 0.01, z - r_)); z -= r_
            blocks.append((y, y + tr, z))
            if i < n - 1:
                y += tr; knots.append((y, z))
        y += ld; z -= 0.015 * ld / 12; knots.append((y, z))             # the landing at its foot
    knots.append((S.S, rear(x, S.S + 1)))
    return knots, blocks


def side(x, y):
    """The west side yard's grade along its centre line: the landing at the gate, two flights of three steps
    with their landings, walks of about 1-2% between, down to the rear yard."""
    knots, _ = side_layout(x)
    ys, zs = zip(*knots)
    return float(np.interp(y, ys, zs))


def carport(y):
    """The carport slab (C-3): about 1434.9 at the channel drain on its street edge, rising 2% to about 1435.4."""
    return min(1435.4, 1434.9 + 0.02 * (y - S.CARPORT[1]) / 12)


def drive(x, y):
    """The driveway: from the street's edge down to the carport slab."""
    z, ep, cy0 = _C["z"], S.EDGE_OF_PAVEMENT, S.CARPORT[1]
    z0 = edge(x)
    return z0 + (1434.9 - z0) * (y - ep) / (cy0 - ep)


def fg(x, y):
    _setup()
    z = _C["z"]
    from shapely.geometry import Point
    L0, L1, LD = GP.L0, GP.L1, GP.LD
    if S.E < x < S.W and S.N < y < S.S:                               # inside the walls (the faces themselves
        return FFE                                                    # take the yard's grade)
    cx0, cy0, cx1, cy1 = S.CARPORT
    if cx0 < x < cx1 and cy0 < y < cy1:                               # carport slab: 2% down to the channel drain
        return carport(y)                                             # at its street edge (as C-3)
    ep = S.EDGE_OF_PAVEMENT
    if _C["drive"].contains(Point(x, y)) and y < cy0:                 # driveway: street down to the carport
        return drive(x, y)
    ex0, ey0, ex1, ey1 = S.ENTRY_COURT
    if ex0 <= x <= ex1 and ey0 <= y <= ey1:                           # entry court: paved, at the porch's level
        return PORCH_Z - 0.1
    if L0 <= x < S.E and GP.CY0 <= y <= LD:                           # courtyard terrace: 2% to its area drain
        import math
        return GP.TERRACE - CT_S[0] * (S.E - x) / 12 - CT_S[1] * max(0.0, y - GP.CY0) / 12
    if S.E <= x <= L1 and S.S < y <= LD:                              # rear yard
        return rear(x, y)
    if S.W <= x <= L1 and S.N <= y <= S.S:                            # west side yard: steady slope to the rear,
        g = side(x, y)                                                # the walk's profile at the swale; across it:
        sw, p0 = SIDE_SWALE, SIDE_PATH[0]                             # 5% from the house to the walk, the walk 2%
        if y <= SIDE_LANDING:                                         # to the swale, 2% up to the west line; the
            return g + 0.02 * abs(x - sw) / 12                        # landing 2% (the meter's pad, hard surface)
        if x >= sw:
            return g + 0.02 * (x - sw) / 12
        if x >= p0:
            return g + 0.02 * (sw - x) / 12
        return g + 0.02 * (sw - p0) / 12 + 0.05 * (p0 - x) / 12
    if L0 <= x < cx0 and 0 <= y < GP.CY0:                             # east strip beside the carport (the bin
        if y >= cy0:                                                  # pad): as C-3, existing grade at the front
            return carport(y)                                         # line (about 1437.6), falling about 13.5% to
        e = z(x, 1.0)                                                 # the carport's drain line
        e = e if e == e else 1437.6
        return e + (1434.9 - e) * y / cy0
    if 0 <= y < S.N and S.E <= x <= S.W:                              # front yard: as C-3
        return front(x, y)
    if 0 <= y < S.N and S.W < x <= L1:                                # strip in front of the west side yard: 3%
        e = z(x, 0.5)                                                 # from the front line to the gate line,
        pl = front_pl(x)                                              # blended into the front yard up to the gate
        strip = pl + (_C["gate"] - pl) * y / S.N
        import math                                                   # to the gate; beside the house corner the front
        t = min(1.0, (x - S.W) / (S.WEST_GATE[0] - S.W))             # yard slopes around to the landing's level at the
        t = max(t, math.atan2(x - S.W, S.N - y) / (math.pi / 2))       # fence (a placeholder: the civil designs it)
        return (1 - t) * front(S.W, y) + t * strip
    if S.EDGE_OF_PAVEMENT <= y < 0 and L0 <= x <= L1:                  # parkway: existing grade,
        a, e = fg(x, 0.0), z(x, y)                                     # met within 3' of the front line
        if e != e:
            e2 = z(x, S.EDGE_OF_PAVEMENT)
            e2 = e2 if e2 == e2 else a
            t = -y / -S.EDGE_OF_PAVEMENT
            return (1 - t) * a + t * e2
        t = min(1.0, -y / 36)
        return (1 - t) * a + t * e
    e = z(x, y)
    if e == e:
        return e
    return fg(x, 6.0) if y < 0 else FFE - 1.0                          # outside the survey: carry the lot's edge                          # outside the survey: carry the lot's edge


def zin(x, y):
    """Finished grade in model inches (the floor is 0)."""
    return (fg(x, y) - FFE) * 12
