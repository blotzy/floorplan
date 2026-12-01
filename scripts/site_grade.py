"""Finished grade for the 3D model, per the owner's grading proposal (GP-1, scripts/grading_proposal.py).

fg(x, y) -> elevation in feet at a plan point (inches): the house pad at the floor, the civil set's front
yard, driveway and carport, the courtyard terrace, the rear yard fine-graded smooth, the west side yard with
its swale, and the existing survey grade elsewhere. Approximate, for the model only.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grading_proposal as GP  # noqa: E402
import permit_set as P  # noqa: E402
import schematic as S  # noqa: E402

FFE = GP.FFE
CARPORT_Z = 1435.2                               # carport slab, about 3" under the floor
PORCH_Z = 1435.42
EASE = 480.0                                     # the front yard eases down to the west fence line over 40' of facade
GATE = 1432.1                                    # west fence and gate line: level, between the front yard's approach
                                                 # (rising 2.5% to the street) and the side yard falling to the rear
_C = {}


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
    2% away from the house."""
    m, b = _C["m"], _C["b"]
    if x < GP.WALL_X + GP.RAMP:
        z30 = m * (GP.WALL_X + GP.RAMP) + b
        g = GP.BASE + (z30 - GP.BASE) * (x - GP.WALL_X) / GP.RAMP
    else:
        g = m * x + b
    return g - 0.02 * max(0.0, y - S.S) / 12


def carport(y):
    """The carport slab (C-3): about 1434.9 at the channel drain on its street edge, rising 2% to about 1435.4."""
    return min(1435.4, 1434.9 + 0.02 * (y - S.CARPORT[1]) / 12)


def drive(x, y):
    """The driveway: from the street's edge down to the carport slab."""
    z, ep, cy0 = _C["z"], S.EDGE_OF_PAVEMENT, S.CARPORT[1]
    z0 = z(x, ep)
    z0 = z0 if z0 == z0 else 1436.5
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
    if L0 <= x < S.E and GP.CY0 <= y <= LD:                           # courtyard terrace, seat-wall planter behind
        return GP.TERRACE
    if S.E <= x <= L1 and S.S < y <= LD:                              # rear yard
        return rear(x, y)
    if S.W <= x <= L1 and S.N <= y <= S.S:                            # west side yard: steady slope to the rear,
        t = max(0.0, (y - S.N - 24) / (S.S - S.N - 24))               # 5% away from the house to a center swale;
        g = (1 - t) * _C["gate"] + t * rear(x, S.S + 1)               # level for 2' behind the gate
        sw = S.W + 60
        return g + (0.05 * (sw - x) / 12 if x < sw else 0.02 * (x - sw) / 12)
    if L0 <= x < cx0 and 0 <= y < GP.CY0:                             # east strip beside the carport (the bin
        return drive(cx0 + 12, y) if y < cy0 else carport(y)          # pad): graded with the driveway and carport
    if 0 <= y < S.N and S.E <= x <= L1:                               # front yard, as the civil set: about
        e = z(x, y)                                                   # 1435.0 at the house (and at the entry
        e = e if e == e else 1434.0                                   # court's seat wall), falling up to 7.5%
        top = FFE - 0.5                                               # toward the street but never cut more than
        if x > S.W - EASE:                                            # 6" below the existing ground; easing down
            t = min(1.0, (x - (S.W - EASE)) / EASE)                   # to the west fence line over the last 40'
            top = (1 - t) * top + t * _C["gate"]
        if x > S.W:                                                   # in front of the west fence: rising 2.5%
            return _C["gate"] + 0.025 * (S.N - y) / 12                # from the level gate line to the street
        t = min(1.0, max(0.0, (x - ex1) / 60))                        # the slope starts at the seat wall in front
        yref = ey0 + (S.N - ey0) * t                                  # of the court, at the house wall elsewhere
        return min(FFE - 0.5, max(top - 0.075 * max(0.0, yref - y) / 12, e - 0.5))
    if S.EDGE_OF_PAVEMENT <= y < 0 and L0 <= x <= L1:                  # parkway: from the front yard's edge
        a = fg(x, 0.0)                                                 # down to the street's edge
        e = z(x, S.EDGE_OF_PAVEMENT)
        e = e if e == e else a
        t = -y / -S.EDGE_OF_PAVEMENT
        return (1 - t) * a + t * e
    e = z(x, y)
    if e == e:
        return e
    return fg(x, 6.0) if y < 0 else FFE - 1.0                          # outside the survey: carry the lot's edge                          # outside the survey: carry the lot's edge


def zin(x, y):
    """Finished grade in model inches (the floor is 0)."""
    return (fg(x, y) - FFE) * 12
