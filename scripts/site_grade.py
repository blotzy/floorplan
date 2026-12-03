"""Finished grade for the 3D model, per the owner's grading proposal (GP-1, scripts/grading_proposal.py).

fg(x, y) -> elevation in feet at a plan point (inches): the house pad at the floor, the civil set's front
yard, driveway and carport, the courtyard terrace, the rear yard fine-graded smooth, the west side yard with
its swale, and the existing survey grade elsewhere. Approximate, for the model only.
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
# front yard (grading and drainage plan GD-1): falls from the house to a swale that runs west to catch basin CB-1,
# which is piped under the parkway to an emitter at the street's edge
SW_Y, SW_X0 = 120.0, 490.0                       # the swale: 10' inside the front line (7' or more from the new trees),
                                                 # starting west of the entry court
CB1 = (S.W - 60.0, SW_Y)                         # catch basin CB-1, 5' short of the house's west corner
SW_Z0, SW_Z1 = 1434.5, 1433.7                    # swale invert at its start and at CB-1 (about 1.4%)
EMIT = (S.LOT_X0 + S.LOT_W - 18.0, -134.0)      # outlet in the NW parkway, just inside the pavement's edge
                                                 # (surveyed there at y = -142, 1433.37 falling to 1432.76: about 1432.9)
EMIT_Z = 1433.0                                  # its rim: just above the street's edge there
AD_T = (S.E - 84.0, S.S - 36.0)                  # courtyard terrace area drain, 7' east of the house
RS_Y = S.S + 96.0                                # rear yard swale, 8' behind the house
SUMP = (S.W + 60.0, RS_Y)                        # sump basin at the rear west corner (the lot's low point)
CH_INV = 1434.3                                  # carport channel drain outlet invert


def swale(x):
    """Front swale invert (ft) along y = SW_Y."""
    if x <= SW_X0:
        return SW_Z0 + 0.005 * (SW_X0 - x) / 12
    if x <= CB1[0]:
        return SW_Z0 + (SW_Z1 - SW_Z0) * (x - SW_X0) / (CB1[0] - SW_X0)
    return SW_Z1 + 0.2 * (x - CB1[0]) / (S.W - CB1[0])          # a low ridge at the house's west corner


def house_wall(x):
    """Front yard grade at the house wall: 6" under the floor, easing down 1' over the last 15' of facade."""
    return GP.FRONT if x <= S.W - 180 else GP.FRONT - 1.0 * (x - (S.W - 180)) / 180


PKWY_X = 940.0                                   # east of here (clear of the olives' root zones) the parkway is regraded


def edge(x):
    """Street's edge (survey) opposite plan x."""
    return float(np.interp(x, EP_X, EP_Z))


def front_pl(x):
    """Front yard at the front lot line: the existing ground, a low berm keeping the swale's water in, and east of
    the olives at least 0.1' above the street's edge opposite, so street water can't step off into the lot."""
    e = _C["z"](x, 0.5)
    if x >= PKWY_X:                                  # under the olives: left at existing grade (the berm is inside)
        return e if e == e else swale(x) + 0.25
    v = max(e, swale(x) + 0.25) if e == e else swale(x) + 0.25
    return max(v, edge(x) + 0.1)


SOAK = (1206.0, 8.0)                             # rock-filled soak pit at the strip's low point (below the street,
                                                 # as today: the corner's water has always soaked in here)
BERM_Y = (24.0, 32.0)                            # under the olives, the swale's low berm stands 2'-2'8" inside the
                                                 # lot line; outside it a strip at existing grade carries the parkway's
                                                 # water west along the lot line to the street at the corner, as today


def front(x, y):
    """Front yard between the house (or the entry court's seat wall) and the front line, east of the west corner."""
    ex0, ey0, ex1, ey1 = S.ENTRY_COURT
    t = min(1.0, max(0.0, (x - ex1) / 60))
    yref = ey0 + (S.N - ey0) * t
    hw, sw = house_wall(x), swale(x)
    if y >= yref:
        return hw
    if y < SW_Y and x >= PKWY_X:
        z = _C["z"]
        crest = max(z(x, BERM_Y[1]), sw + 0.25)
        if y >= BERM_Y[1]:
            return sw + (crest - sw) * (SW_Y - y) / (SW_Y - BERM_Y[1])
        if y >= BERM_Y[0]:
            e0 = z(x, BERM_Y[0])
            return e0 + (crest - e0) * (y - BERM_Y[0]) / (BERM_Y[1] - BERM_Y[0])
        e = z(x, y)
        return e if e == e else crest
    if y < SW_Y:
        return sw + (front_pl(x) - sw) * (SW_Y - y) / SW_Y
    d, tot = (yref - y) / 12, (yref - SW_Y) / 12
    if tot <= 10:
        return hw + (sw - hw) * d / tot
    z10 = max(hw - 0.5, sw + 0.05)                                   # 5% away from the house for 10'
    return hw - (hw - z10) * d / 10 if d <= 10 else z10 + (sw - z10) * (d - 10) / (tot - 10)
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


def rear(x, y):
    """The rear yard, fine-graded: a 30' ramp from the courtyard wall's base, then the natural trend; falling
    2% away from the house to a swale 8' behind it, and 2% back up to the rear line."""
    m, b = _C["m"], _C["b"]
    if x < GP.WALL_X + GP.RAMP:
        z30 = m * (GP.WALL_X + GP.RAMP) + b
        g = GP.BASE + (z30 - GP.BASE) * (x - GP.WALL_X) / GP.RAMP
    else:
        g = m * x + b
    return g + 0.02 * abs(RS_Y - max(y, S.S)) / 12


def carport(y):
    """The carport slab (C-3): about 1434.9 at the channel drain on its street edge, rising 2% to about 1435.4."""
    return min(1435.4, 1434.9 + 0.02 * (y - S.CARPORT[1]) / 12)


def drive(x, y):
    """The driveway: from the street's edge down to the carport slab."""
    z, ep, cy0 = _C["z"], S.EDGE_OF_PAVEMENT, S.CARPORT[1]
    z0 = edge(x)
    hump = z0 + 0.15                                 # apron hump 3' in, so street water stays in the street
    if y < ep + 36:
        return z0 + 0.15 * (y - ep) / 36
    return hump + (1434.9 - hump) * (y - ep - 36) / (cy0 - ep - 36)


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
        return min(GP.TERRACE, GP.TERRACE - 0.25 + 0.02 * math.hypot(x - AD_T[0], y - AD_T[1]) / 12)
    if S.E <= x <= L1 and S.S < y <= LD:                              # rear yard
        return rear(x, y)
    if S.W <= x <= L1 and S.N <= y <= S.S:                            # west side yard: steady slope to the rear,
        t = max(0.0, (y - S.N - 24) / (S.S - S.N - 24))               # 5% away from the house to a center swale;
        g = (1 - t) * _C["gate"] + t * rear(x, S.S + 1)               # level for 2' behind the gate
        sw = S.W + 60
        return g + (0.05 * (sw - x) / 12 if x < sw else 0.02 * (x - sw) / 12)
    if L0 <= x < cx0 and 0 <= y < GP.CY0:                             # east strip beside the carport (the bin
        return drive(cx0 + 12, y) if y < cy0 else carport(y)          # pad): graded with the driveway and carport
    if 0 <= y < S.N and S.E <= x <= S.W:                              # front yard: house to the swale to CB-1
        return front(x, y)
    if 0 <= y < S.N and S.W < x <= L1:                                # strip in front of the west side yard: 3%
        e = z(x, 0.5)                                                 # from the front line to the gate line,
        pl = max(e if e == e else 1433.8, 1433.8)                     # blended into the front yard over 4'
        strip = pl + (_C["gate"] - pl) * y / S.N
        t = min(1.0, (x - S.W) / 48)
        return (1 - t) * front(S.W, y) + t * strip
    if S.EDGE_OF_PAVEMENT <= y < 0 and L0 <= x < PKWY_X:              # parkway east of the olives: regraded to fall
        a, b = fg(x, 0.0), edge(x)                                     # evenly from the lot line to the street's edge
        return a + (b - a) * y / S.EDGE_OF_PAVEMENT
    if S.EDGE_OF_PAVEMENT <= y < 0 and L0 <= x <= L1:                  # parkway: existing (the olives' roots),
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
