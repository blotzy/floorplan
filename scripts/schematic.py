# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Owner schematic, drawn from scratch (no designer content).

Reproduces the current owner-edits layout (through step 21) with real wall
thicknesses and writes a clean DXF + PNG:

    220-laurel-plan.dxf
    renders/schematic.png, renders/schematic-zoom.png

    uv run scripts/schematic.py

Coordinates are inches, +x west and +y south; the street lot line is y = 0 and the
east property line is x = LOT_X0 (the house's numbers stay fixed, so LOT_X0 slides the
house east or west on the lot). Plan north is at the bottom of the sheet, matching the
designer's sheet. Everything is defined in the DATA section;
change a number and re-run.

Not for construction. Schematic for owner review.
"""
from __future__ import annotations

import math
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "220-laurel-plan.dxf"
RENDERS = ROOT / "renders"

# =============================================================================
# DATA
# =============================================================================
EXT = 8.0      # exterior: 1/2" gyp + 2x6 + 1/2" sheathing + 7/8" stucco (about 7 3/8", rounded up)
INT = 4.5      # interior: 2x4 + 1/2" gyp each side
WET = 6.5      # plumbing walls: 2x6 + 1/2" gyp each side

LOT_W, LOT_D = 1356.0, 777.25        # 113.00' x 64.77' per the topographic survey (private/survey)
LOT_X0 = 2.0                         # x of the east property line (side setbacks: 10% of LOT_W each)
E, W, N, S = 356.0, 1220.0, 243.25, 619.25   # house outer faces (72'-0" x 31'-4"), on the 1/8" grid
E_IN, W_IN, N_IN, S_IN = E + EXT, W - EXT, N + EXT, S - EXT

# Corner porch notch (outer faces) at the north-east corner.
PORCH_X, PORCH_Y = 444.0, 291.25     # notch is E..PORCH_X by N..PORCH_Y
FOYER_WALL_END = PORCH_Y + EXT + 108.0   # foyer/TV wall: 9' of foyer inside the front wall
# Hearth bench: a built-in bench on the lounge's TV wall, centred on the TV: from just past the reeded porch-side
# window to just short of the foyer-to-hall walkway. Framed and drywalled on a recessed base (it reads as
# floating); a linear electric fireplace in its face under the TV, a matching cubby each side. The street-wall
# corner by the reeded window stays open floor.
HEARTH_D = 21.0                          # bench depth
TV_CY = (305.0 + 396.0) / 2 - 9.0        # 90" TV centre line: about centred on the wall
HEARTH_Y = (2 * TV_CY - 398.0, 398.0)    # symmetrical about the TV, its walkway end just short of the walkway
HEARTH_FIRE = (TV_CY - 30.0, TV_CY + 30.0)   # 60" linear electric fireplace, centred under the TV
HEARTH_CUBBIES = [(HEARTH_FIRE[0] - 24.0, HEARTH_FIRE[0] - 4.0),    # two matching 20" cubbies, one each side
                  (HEARTH_FIRE[1] + 4.0, HEARTH_FIRE[1] + 24.0)]    # of the fireplace (4" between), about 10"
                                                                    # tall: room for a game console and its airflow
# Porch: a qualifying covered entry porch under Table 22.140.520-D (8' x 5', ceiling no more than 12' above
# its floor). It runs 1' past the house front toward the street (a covered porch may project up to 5' into
# the front yard, §22.110.090.D.2) under a slim canopy at the porch ceiling's height, and 8" east into the
# carport's walkway; the front door stays at the back of the notch.
PORCH_FWD, PORCH_EAST = 12.0, 8.0
PORCH_OUT = (E - PORCH_EAST, N - PORCH_FWD)    # the porch's outer corner (x, y)
# Carport: its roof is in line with the house front, so the walk to the porch stays covered, but its front
# 4' (to the front door's line) is a covered walkway, not parking: with the qualifying porch, the parking
# needs only to sit no closer to the street than the front door (§22.140.520 b.i).
CARPORT_WALK, STALL_W, STALL_D = PORCH_Y - N, 102.0, 216.0
CARPORT = (140.0, N, E, N + CARPORT_WALK + STALL_D)   # x0, y0, x1, y1: 18' x 22'
CARPORT_ROOF = (CARPORT[0] - 6, PORCH_OUT[1], E, CARPORT[3] + 6)   # 6" past the posts; its front edge in line
                                                                   # with the porch canopy's
# Driveway: straight and the carport's full 18' width from the edge of pavement (no curb on Laurel
# Drive) to the carport; the lot tree and the east parkway olive and ficus in its way are removed.
EXIST_TREES = [(1255.0, -112.0), (1087.0, -98.0), (1019.0, -110.0)]   # survey trunks: the mature olives
                                                                        # in the northwest parkway
# Downspouts, plan inches (A-1, A-3, A-4, GD-1 and the DXF): DS-1 the shed roof's, on the blank rear wall between the
# kitchen window's canopy and the terrace wall; DS-2 and DS-3 the gable's rear slope, DS-2 on the pier between the primary bath and
# dressing room windows (clear of the condenser), DS-3 near the west corner; DS-4 the carport gutter's rear corner.
DOWNSPOUTS = {"DS-1": (656.0, S + 6.0), "DS-2": (968.875, S + 6.0), "DS-3": (W - 10.0, S + 6.0),
              "DS-4": (CARPORT_ROOF[0] + 3.0, CARPORT_ROOF[3] - 6.0)}
METER_Y = N + 23.0                      # exterior meter-main (200A, 400A-ready conduit) on the west wall, centred
                                        # 23" behind the street corner, just inside the side-yard fence and gate
                                        # (kept unlocked for SCE and fire access), clear of the office's high window
                                        # and nearest the power pole; final spot per SCE
REMOVED_TREES = [(107.0, 158.0, "EXIST. DEAD MAPLE"), (322.0, -114.0, "EXIST. OLIVE"),   # in the driveway's way;
                 (160.0, -86.0, "EXIST. FICUS")]                                     # ficus ~13'-6" east of the olive (survey rev. 102a)
WEST_GATE = (W + 68.0, W + 116.0)    # west side-yard gate, 4': where the front yard and the landing are both about
                                     # 1433.0; between it and the house the grade from the front yard down is per civil
GATE_L = 168.0                       # courtyard gate behind the carport: 14' wide, hinged at the house corner,
                                     # it opens flat against the house wall, joining carport and courtyard
FRONT_TREE = (880.0, 40.0)           # new: front yard, in front of the bedroom wing, ~17' from the house front
                                     # (fuel modification: canopy well clear of the roof), clear of the olives
PRIVACY_TREE = (624.0, 28.0)         # new: inside the front line, west of the lounge window's centre, 15'+ from the eaves,
                                     # 10'+ from the sewer run to the cleanout (survey ~(492, 22))
LAWN = (LOT_X0 + 18.0, CARPORT[3] + 64.0, E - 156.0, LOT_D - 6.0)   # courtyard lawn (x0, y0, x1, y1): from the
                                     # pavers to the rear fence, beside the gravel strip along the house
STEPS_Y = (680.0, 716.0)             # courtyard -> rear yard steps (y0, y1): 3' wide, past the rear eave
EDGE_OF_PAVEMENT = -160.0           # y of the street's edge of pavement (survey)
# Entry court in front of the porch, edged on the street side by a 24" seat wall (8" block) that
# returns to the house centred on the wall between the porch notch and the lounge window (502.375);
# you walk in from the driveway side.
ENTRY_X1 = (PORCH_X + 502.375) / 2 + 4.0                  # the return's west face
ENTRY_COURT = (E, 156.0, ENTRY_X1, N)   # x0, y0, x1, y1
ENTRY_WALLS = [(E + 36.0, 156.0, ENTRY_X1, 164.0), (ENTRY_X1 - 8.0, 164.0, ENTRY_X1, N)]
ENTRY_WALL_H = 24.0
PLAN_NORTH_AZ = 22.4                 # azimuth of plan north: survey side lines N22°23'00"E

NOTICE = ("\u00a9 2026 Richard Acosta. All rights reserved. For 220 Laurel Dr only: "
          "not to be copied, adapted or built from anywhere else.")

# The bedroom hall ends in a wall just past the office and primary doors; beyond it, the hall's last
# stretch is the primary bedroom's reading nook. Halfway down, just past the common bath, a cased opening
# with a dropped header marks the bedroom end (no door).
HALL_END = 1110.5                    # centreline of the hall's end wall: the primary suite's door is in it
HALL_N = 407.25                      # centreline of the hall's north (bedroom) wall
HALL_S = HALL_N + INT + 44.0         # centreline of the hall's south wall: a 3'-8" clear hall
KITCHEN_ROW = 461.5                  # front line of the kitchen peninsula and fridge (the lounge's south edge)
SUITE_SPLIT = 964.0                  # primary suite: bath | dressing room wall (centreline), side by side from the
                                     # hall to the rear wall: a 6'-2" bath on the plumbing wall, an 8' dressing room
PRIMARY_BED_DY = 3.0                 # primary bed and TV: 3" toward the rear of the wall's centre, so the TV clears the
                                     # dressing room door's trim
GUEST_BED_Y = 300.5                  # guest bed and TV centre: toward the street, so the TV clears the ensuite door's trim
SHOWER_D = 60.0                      # primary shower: across the rear wall, 5'-0" deep
SHOWER_HALF_W, SHOWER_HALF_H = 4.5, 42.0   # primary shower: framed half wall beside the WC under the glass (thickness into
                                     # the shower, height): the WC's side wall, blocked for a grab bar (A-8)
SHOWER_BENCH_D = 16.0                # primary shower: solid bench along the rear wall, under the window
SHOWER_ENTRY = 30.0                  # primary shower: walk-in entry at the dressing-room end of the glass
SUITE_ENTRY = (463.0, 499.0)         # bedroom -> dressing room: 36" door in the hall corner
NOOK_SHELF_W, NOOK_SHELF_D = 36.0, 12.0   # back-to-back bookshelves at the window end of the office closet: one set
NOOK_SHELF_HEAD = 96.0               # recessed in the reading nook's wall (3' wide, 12" deep, an 8'-0" header, in line with
                                     # the doors and the nook's window), one facing the office, an insulated 2x4 wall between them; the storage
                                     # cabinets run over both
HALL_ARCH = 894.5                    # centreline of the threshold wall: in line with the ensuite | guest wall, just
                                     # past the hall linen closet, so the closet gets its full-width doors
ARCH_HEAD = 90.0                     # its dropped header: 7'-6" under the 9' ceiling
HATCH_X = 954.0                         # attic pull-down ladder (30" x 54" opening, passes the air handler) along the hall,
                                        # from here west: room for a recessed light either side of it (about 5'-11"
                                        # to the header, 5'-1" to the skylight), beside the air handler platform
HALL_TUBE = HALL_END - INT / 2 - 32.0   # 14" tubular skylight on the hall's centreline, 2'-8" short of the end
                                        # wall: lights the end wall

# Interior walls: (name, axis, centreline, from, to, thickness).
# axis "x" = wall runs along x at y = centreline; "y" = runs along y at x = centreline.
WALLS = [
    ("foyer wall",        "y", PORCH_X + EXT - INT / 2, PORCH_Y, FOYER_WALL_END, INT),
    ("lounge|gym",       "y", 674.0,  N_IN, HALL_N + INT / 2, INT),   # in line with the kitchen|pantry wall
    ("gym|ensuite",       "y", 823.0,  N_IN, HALL_N + INT / 2, WET),   # in line with the laundry | common bath wall
    ("ensuite|guest",    "y", 894.5,  N_IN, HALL_N + INT / 2, INT),
    ("ensuite|linen",    "x", HALL_N - INT / 2 - 27.0 - INT / 2, 823.0, 894.5, INT),   # hall linen closet, 2'-3" deep
                                                     # (the ensuite's 2-gang switch fits between its door trim and this wall)
    ("guest|office",     "y", 1062.0, N_IN, HALL_N + INT / 2, INT),
    ("bedroom hall wall", "x", HALL_N,  671.75, W_IN, INT),
    ("nook recess",       "x", HALL_N + INT / 2 - NOOK_SHELF_D - INT / 2, W_IN - NOOK_SHELF_W - INT, W_IN, INT),   # behind
    ("nook return",       "y", W_IN - NOOK_SHELF_W - INT / 2, HALL_N - NOOK_SHELF_D - INT / 2, HALL_N, INT),   # the nook's shelves
    ("south hall wall",   "x", HALL_S, 671.75, HALL_END + INT / 2, INT),
    ("hall end",          "y", HALL_END, HALL_N, HALL_S, INT),      # the reading nook behind it
    ("hall threshold",    "y", HALL_ARCH, HALL_N, HALL_S, INT),     # cased opening, dropped header
    ("hall mouth",        "y", 674.0, HALL_N, HALL_S, INT),         # the same where the hall meets the great room
    ("kitchen|pantry",    "y", 674.0,  HALL_S - INT / 2, S_IN, INT),
    ("pantry|laundry",    "y", 747.0,  HALL_S - INT / 2, S_IN, INT),   # 3" east of the old line: the pantry and mech
    ("pantry|mech",       "x", 555.25, 674.0, 747.0, INT),              # closet give 3" so the common bath gains 3"
    ("laundry|bath",      "y", 823.0,  HALL_S - INT / 2, S_IN, INT),   # 2x4: the laundry's washer box and sink
                                                                       # only (vertical runs to the slab and attic)
    ("bath|storage",      "x", 566.0 + INT / 2, 823.0, 883.5, INT),  # storage behind the bath
    ("utility|bath",      "y", 884.5,  HALL_S - INT / 2, S_IN, WET),   # plumbing wall, back to back: the primary
                                                                       # bath's vanity, WC and shower head on one side,
                                                                       # the common bath's sink and WC on the other
    ("bath|wic",          "y", SUITE_SPLIT, HALL_S, S_IN, INT),        # primary bath | dressing room
    ("suite|primary",     "y", 1062.0, HALL_S - INT / 2, S_IN, INT),
]

# Openings: (wall name, from, to, kind, hinge, swing)
#   kind: door | pair (two leaves; an optional 7th item, the door height) | slider | bifold | window | cased |
#   pocket (hinge = pocket side)
#   windows may add (sill, head) heights in inches; the default is a 30" sill and 8' head.
#   Window widths and heights are standard 6" steps; anything wider than 8' is two mulled units.
#   transom: (sill, head) glass above a door on the same span.
#   hinge: "a" = at `from`, "b" = at `to`;  swing: +1 / -1 along the wall normal
#   (normal = +y for "x" walls, +x for "y" walls).
DINING_SILL = 36.0
OPENINGS = [
    # exterior
    ("north",       502.375, 622.375, "window"),             # lounge 10' (centred)
    ("north",       712.0, 784.0, "window"),             # gym 6' (centred)
    ("north",       844.25, 874.25, "window", 78.0, 96.0),  # guest ensuite: high window above the shower spray
    ("north",       942.25, 1014.25, "window"),          # guest 6'
    ("north",       1101.625, 1173.625, "window"),           # office 6'
    ("porch front", 381.0, 419.0, "door", "a", +1),      # front door 36", centred in the notch, opens flat against
                                                          # the east wall; the latch side takes a 3-gang switch box
    ("porch side",  255.0, 279.0, "window"),             # reeded glass
    ("south",       384.0, 528.0, "window", DINING_SILL, 96.0),  # dining: one 12' window (two 6' x 5' units), 3' sill:
                                                          # a buffet or banquette fits below; centred on the wall and table
    ("south",       573.25, 633.25, "window", 48.0, 96.0),  # kitchen: 5'-0" x 4'-0", over the inside corner and the
                                                          # peninsula's corner counter, about 15" from the tall corner unit;
                                                          # 4' sill: a 12" backsplash below it for outlets and appliances
    ("south",       766.5, 808.5, "window", 72.0, 96.0),  # laundry: 3'-6" x 2'-0" high window, matching the tub's
    ("south",       900.75, 948.75, "window", 66.0, 96.0), # primary bath: 4'-0" x 2'-6" over the shower bench, centred on
                                                          # the shower (5'-6" sill; both panes tempered)
                                                          # (the bath's only window; clear of the door opened flat)
    ("south",       989.0, 1037.0, "window", 72.0, 96.0),   # dressing room: 4'-0" x 2'-0" high awning window over the
                                                          # drawers, centred (daylight and air; 6' sill: privacy, no sun on the rods)
    ("south",       1101.625, 1173.625, "window"),           # primary bedroom 6' (centred; faces SSW, so kept modest)
    ("west",        289.625, 337.625, "window", 72.0, 96.0),    # office: 4'-0" x 2'-0" high window over the bed head
                                                          # (cross-breeze, privacy from the neighbour's 2nd floor)
    ("west",        413.5, 449.5, "window", 42.0, 96.0),  # reading nook: 3'-0" x 4'-6", centred on the hall and its
                                                          # door (the view down the hall), head in line with the others
    ("east",        516.0, 588.0, "slider"),             # dining 6' slider: ~4" past the courtyard fence's post,
                                                          # leaving ~2'-7" of solid wall at the dining corner
    # interior
    ("bedroom hall wall", 778.5, 814.5, "door", "b", -1),   # gym
    ("ensuite|guest", 329.0, 365.0, "door", "b", -1),       # guest ensuite's only door, 36": swings into the bath, hinged on the
                                                            # hall side (it stops at about 105 deg against the linen
                                                            # closet's wall); the guest room's east wall stays clear for the TV
    ("bedroom hall wall", 903.5, 939.5, "door", "a", -1),  # guest
    ("bedroom hall wall", 1067.0, 1103.0, "door", "a", -1), # office: at the guest-wall end, by the hall's end
    ("south hall wall", 696.5, 724.5, "pocket", "b", -1),   # pantry: 28" pocket door centred on its aisle, sliding
                                                            # toward the laundry: its pocket runs past the pantry |
                                                            # laundry wall, which stops at the pocket frame (no tee)
    ("south hall wall", 760.0, 796.0, "door", "a", +1),     # laundry, 36": its hinge side clear of the pantry's pocket
                                                            # frame; its latch side about 2 1/2" from the freezer
    ("south hall wall", 829.0, 861.0, "door", "a", +1),     # common bath, 32", at its east end (the WC out of view
                                                            # from the lounge), resting flat on the east wall
    ("hall end", 413.5, 449.5, "door", "a", +1),          # the primary suite's door, 36", centred in the hall's end
                                                            # wall: swings into the reading nook, hinged on the office
                                                            # side, folding back against the nook's north wall
    ("bedroom hall wall", 827.25, 887.25, "bifold", "a", +1),  # hall linen closet: 5' bifold, nearly its full width;
                                                            # 2" east of centre so its casing clears the header's stub
    ("bedroom hall wall", W_IN - NOOK_SHELF_W, W_IN, "cased", 0.0, NOOK_SHELF_HEAD),   # the nook's recessed bookshelves
    ("hall threshold", 413.25, 449.25, "cased", 0.0, ARCH_HEAD),
    ("hall mouth", 413.25, 449.25, "cased", 0.0, 96.0),       # 3'-0" opening, its header at 8'-0", in line with the door heads
    ("pantry|laundry", 565.75, 601.75, "bifold", "a", +1, 80.0),  # mech closet: a 36" louvered bifold, centred, 6'-8"
                                                            # (stock), drywall above; ~30" clear passes the HPWH
    ("laundry|bath", 574.0, 606.0, "cased"),                # storage room, open to the laundry
    ("suite|primary", *SUITE_ENTRY, "door", "a", -1),       # bedroom -> dressing room: 3'-0", swinging into the
                                                            # dressing room, hinged on the hall side, back against the hall wall
    ("bath|wic", *SUITE_ENTRY, "door", "a", -1),            # dressing room -> primary bath, 36", in line with the
                                                            # opening along the hall wall; swings in, flat on the hall wall
]

def _on_grid(v, g=0.125):
    return abs(v / g - round(v / g)) < 1e-9


# Layout rule: every wall centreline, wall end and opening edge sits on a 1/8" grid, so the dimensions on the
# drawings are exact and their chains close (no rounding).
for _w in WALLS:
    assert all(_on_grid(v) for v in _w[2:5]), f"wall off the 1/8\" grid: {_w}"
for _o in OPENINGS:
    assert _on_grid(_o[1]) and _on_grid(_o[2]), f"opening off the 1/8\" grid: {_o}"
assert all(_on_grid(v) for v in (E, W, N, S, PORCH_X, PORCH_Y, LOT_X0, LOT_W, LOT_D, *CARPORT)), "house / lot off the grid"

# Street-facade articulation (County building articulation, Table 22.140.520-C): the punched street windows
# (lounge, gym, guest, office, guest ensuite) are recessed into the wall, over 50% of the facade's window area;
# the clerestory band stays flush. At the rear, flat metal canopies shade the kitchen and primary bedroom
# windows; each runs 1' past its window and no farther (22.110.090.B).
WINDOW_RECESS = 6.0                  # glass behind the stucco face
CANOPY_D, CANOPY_RUN, CANOPY_Z = 36.0, 12.0, 98.0   # depth off the wall, run past each side, underside


def canopies(wall=None):
    """[(wall, x0, x1)] of the window canopies: the kitchen and primary bedroom windows at the rear
    (not the dining window, or the baths' and laundry's high ones)."""
    out = []
    for o in OPENINGS:
        sill = o[4] if len(o) > 4 else 30.0
        if o[3] == "window" and o[0] == "south" and 30 <= sill < 60 and sill != DINING_SILL:
            out.append((o[0], o[1] - CANOPY_RUN, o[2] + CANOPY_RUN))
    return [c for c in out if wall in (None, c[0])]



# =============================================================================
# geometry helpers
# =============================================================================
EXT_WALLS = {
    # name: (axis, outer face, inner direction, from, to)
    "north":       ("x", N, +1, PORCH_X, W),
    "porch front": ("x", PORCH_Y, +1, E, PORCH_X + EXT),
    "porch side":  ("y", PORCH_X, +1, N, PORCH_Y + EXT),
    "south":       ("x", S, -1, E, W),
    "east":        ("y", E, +1, PORCH_Y, S),
    "west":        ("y", W, -1, N, S),
}


def wall_rect(axis, c, a, b, t):
    lo, hi = sorted((a, b))
    return box(lo, c - t / 2, hi, c + t / 2) if axis == "x" else box(c - t / 2, lo, c + t / 2, hi)


def ext_rect(axis, face, d, a, b):
    lo, hi = sorted((a, b))
    c0, c1 = sorted((face, face + d * EXT))
    return box(lo, c0, hi, c1) if axis == "x" else box(c0, lo, c1, hi)


def wall_info(name):
    """(axis, centreline, thickness) for an interior or exterior wall."""
    if name in EXT_WALLS:
        axis, face, d, _, _ = EXT_WALLS[name]
        return axis, face + d * EXT / 2, EXT
    for n, axis, c, _, _, t in WALLS:
        if n == name:
            return axis, c, t
    raise KeyError(name)


def face(name, side):
    """Face coordinate of an interior wall: side -1 = low face, +1 = high face."""
    _, c, t = wall_info(name)
    return c + side * t / 2


# The hall has two 14" tubular skylights. The one near its end is centred in the hall, in line with its lights; in the attic its tube jogs toward the
# street (two adjustable elbows) to a dome on the gable's street slope, off the solar area: HALL_DOME_DOWN below the
# ridge (in plan), leaving room for its flashing and upslope diverter below the ridge cap.
HALL_TUBE_Y = (face("bedroom hall wall", +1) + face("south hall wall", -1)) / 2
HALL_DOME_DOWN = 36.0
# The second is over the middle of the hall's first stretch (hall mouth to the dropped header, by the laundry and gym
# doors), its tube straight up to a dome on the shed roof: 3' clear of the shed / gable line, west of the first array.
HALL_TUBE_1 = (face("hall mouth", +1) + face("hall threshold", -1)) / 2


def fmt(inches: float) -> str:
    i = int(round(inches))
    return f"{i // 12}'-{i % 12}\""


# =============================================================================
# drawing
# =============================================================================
class Sheet:
    def __init__(self):
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.units = ezdxf.units.IN
        self.msp = self.doc.modelspace()
        self.heads = []                     # shower heads for the 3D model: (wall x, wall y, dir x, dir y)
        self.movable = []                   # loose furniture (beds, sofa, table...): left off permit drawings
        self.groups = []                    # (block name stem, insert layer, base point, entities, opening): made into
                                            # blocks by cad_export for the delivered DXF only
        for name, color in [("A-WALL", 7), ("A-WALL-PATT", 8), ("A-DOOR", 3), ("A-GLAZ", 4),
                            ("A-FURN", 9), ("A-EQPM", 6), ("A-AREA-IDEN", 7), ("A-ANNO-DIMS", 1),
                            ("A-ANNO-TEXT", 7), ("C-PROP", 5), ("L-SITE", 94), ("L-PLNT", 3),
                            ("A-FENC", 8), ("A-CLNG", 8), ("A-CANP", 8)]:
            self.doc.layers.add(name, color=color)
        st = self.doc.dimstyles.new("OWNER")
        st.dxf.dimtxt, st.dxf.dimasz, st.dxf.dimexo, st.dxf.dimexe = 8.0, 6.0, 3.0, 3.0
        st.dxf.dimtsz = 4.0                 # architectural ticks
        st.dxf.dimgap = 2.0

    def mark(self):
        return len(self.msp)

    def movable_since(self, n):
        self.movable += list(self.msp)[n:]

    def line(self, a, b, layer):
        self.msp.add_line(a, b, dxfattribs={"layer": layer})

    def rect(self, x0, y0, x1, y1, layer):
        self.msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                                dxfattribs={"layer": layer})

    def circle(self, c, r, layer):
        self.msp.add_circle(c, r, dxfattribs={"layer": layer})

    def text(self, s, x, y, h, layer="A-ANNO-TEXT", rot=0.0):
        t = self.msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer})
        t.set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)
        return t

    def dim(self, p1, p2, base, label, angle=0):
        d = self.msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle="OWNER",
                                    text=label, dxfattribs={"layer": "A-ANNO-DIMS"})
        d.render()


def room_label(sh, name, x0, y0, x1, y1, cx=None, cy=None, h=8.0):
    """Room name plus its clear size (x extent by y extent)."""
    cx = (x0 + x1) / 2 if cx is None else cx
    cy = (y0 + y1) / 2 if cy is None else cy
    sh.text(name, cx, cy + h * 0.7, h, "A-AREA-IDEN")
    sh.text(f"{fmt(x1 - x0)} x {fmt(y1 - y0)}", cx, cy - h * 0.5, h * 0.65, "A-AREA-IDEN")


# Bath fit-outs are separate functions so experiments can swap them.


def wet_zone(sh, x0, y0, x1, y1):
    h = sh.msp.add_hatch(color=151, dxfattribs={"layer": "A-EQPM"})
    h.paths.add_polyline_path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], is_closed=True)
    h.transparency = 0.75


def tub(sh, x0, y0, x1, y1, label="72x48 JET TUB"):
    n0 = sh.mark()
    sh.rect(x0, y0, x1, y1, "A-EQPM")
    sh.rect(x0 + 4, y0 + 4, x1 - 4, y1 - 4, "A-EQPM")
    rot = 90 if (y1 - y0) > (x1 - x0) else 0
    sh.text(label, (x0 + x1) / 2, (y0 + y1) / 2, 4.0, rot=rot)
    sh.groups.append(("A-EQPM-TUB", "A-EQPM", ((x0 + x1) / 2, (y0 + y1) / 2), list(sh.msp)[n0:], None))


def glass(sh, a, b):
    """Fixed glass panel from point a to point b (axis-aligned), drawn 1" thick."""
    (ax, ay), (bx, by) = a, b
    if ax == bx:
        sh.rect(ax - 0.5, min(ay, by), ax + 0.5, max(ay, by), "A-GLAZ")
    else:
        sh.rect(min(ax, bx), ay - 0.5, max(ax, bx), ay + 0.5, "A-GLAZ")


def drain(sh, a, b):
    """Linear drain."""
    sh.line(a, b, "A-EQPM")
    sh.circle(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), 1.0, "A-EQPM")


def shower_head(sh, x, y, d):
    """Wall-mounted shower head at (x, y) on a wall face, spraying in y-direction d (+1/-1)."""
    sh.heads.append((x, y, 0.0, float(d)))
    sh.circle((x, y + d * 2.5), 2.5, "A-EQPM")
    for dx in (-5.0, 0.0, 5.0):
        sh.line((x + dx * 0.4, y + d * 5.5), (x + dx, y + d * 11.0), "A-EQPM")


def wc(sh, x0, y0, x1, y1):
    n0 = sh.mark()
    sh.rect(x0, y0, x1, y1, "A-EQPM"); sh.text("WC", (x0 + x1) / 2, (y0 + y1) / 2, 3.0)
    sh.groups.append(("A-EQPM-WC", "A-EQPM", ((x0 + x1) / 2, (y0 + y1) / 2), list(sh.msp)[n0:], None))


def vanity(sh, x0, y0, x1, y1, label, rot=0):
    n0 = sh.mark()
    sh.rect(x0, y0, x1, y1, "A-EQPM"); sh.text(label, (x0 + x1) / 2, (y0 + y1) / 2, 3.0, rot=rot)
    sh.groups.append(("A-EQPM-" + label.split()[0], "A-EQPM", ((x0 + x1) / 2, (y0 + y1) / 2), list(sh.msp)[n0:], None))


def common_bath(sh):
    """66" x 36" alcove soaking tub (about a 20" rim) with a shower head across the window end. Tub drain, valve and
    head, the WC and the vanity all on the east (plumbing) wall shared with the gym."""
    c0, c1 = face("gym|ensuite", +1), face("ensuite|guest", -1)          # 66" clear: tub wall to wall
    hall = face("ensuite|linen", -1)                                     # the linen closet's wall
    ty = N_IN + 36.0
    tub(sh, c0, N_IN, c0 + 66.0, ty, "TUB 66x36")
    sh.circle((c0 + 4, N_IN + 16), 2.0, "A-EQPM")                     # shower head + valve, plumbing wall
    sh.heads.append((c0, N_IN + 16, 1.0, 0.0))
    sh.line((c0, ty + 1), (c0 + 66.0, ty + 1), "A-EQPM")              # curtain rod
    wc(sh, c0, ty + 2, c0 + 28, ty + 32)                               # 17" to the tub
    vanity(sh, c0, ty + 36, c0 + 21, ty + 84, "VANITY 48", rot=90)     # 19" from the WC centreline
    lw = face("ensuite|linen", +1)                                           # hall linen closet, the full width of
    sh.rect(c0, lw, c1, lw + 16, "A-FURN")                                   # the bath and 2' deep, opening into the
    sh.text("LINEN CLOSET", (c0 + c1) / 2, lw + 8, 3.0)                      # hall (4' bifold); shelves along its back
    room_label(sh, "GUEST ENSUITE", c0, N_IN, c1, hall, cx=(c0 + 21 + c1) / 2 + 1, cy=ty + 55, h=3.4)


def primary_bath(sh):
    """No tub, beside the dressing room: a curbless shower across the rear wall (a solid bench under the window;
    two stations facing each other, each a fixed head and a slide-bar handheld on its own thermostatic valve with
    a diverter: the main one on the dressing-room wall at the open end, spraying away from the opening, the
    second on the plumbing wall with its valve toward the front; a niche over the bench), the double vanity
    facing the door and the WC between it and the half wall that carries the glass, both on the plumbing wall; the door from the dressing
    room at the hall end."""
    m0, b1 = face("utility|bath", +1), face("bath|wic", -1)
    y0 = face("south hall wall", +1)
    gy = S_IN - SHOWER_D
    wet_zone(sh, m0, gy, b1, S_IN)
    iy = gy + SHOWER_HALF_W                                            # the half wall's shower face
    hy = (iy + S_IN - SHOWER_BENCH_D) / 2                              # heads centred on the standing area
    for x, d, lab in ((b1, -1.0, "MAIN"), (m0, 1.0, "2ND")):           # two stations facing each other: a fixed
        sh.circle((x + d * 4, hy), 2.5, "A-EQPM"); sh.heads.append((x, hy, d, 0.0))   # head and, beside it, a
        sh.rect(x, hy - 14, x + d * 1.5, hy - 6, "A-EQPM")             # slide-bar handheld; each on its own valve
        sh.text("VALVE", x + d * 5, iy + 5.5, 1.4, rot=90)               # (thermostatic, with a diverter) toward
        sh.text(lab, x + d * 8, hy + 8, 1.4)                           # the front, out of its spray
    for x, d in ((b1, 1.0), (m0, -1.0)):                               # two matching niches over the bench's ends: in the
        sh.rect(x, S_IN - 22, x + d * 3.5, S_IN - 6, "A-EQPM")         # dressing-room wall and the plumbing wall (the
        sh.text("NICHE", x - d * 3, S_IN - 14, 1.6, rot=90)            # storage room behind it)
    sh.text("CURBLESS SHOWER", (m0 + b1) / 2, hy, 2.6)
    sh.rect(m0, S_IN - SHOWER_BENCH_D, b1, S_IN, "A-EQPM")             # solid bench, sloped top, under the window
    sh.text("BENCH (SOLID) · WINDOW ABOVE", (m0 + b1) / 2, S_IN - SHOWER_BENCH_D / 2, 1.8)
    sh.rect(m0, gy, b1 - SHOWER_ENTRY, iy, "A-EQPM")                   # half wall beside the WC, the glass on it toward
    sh.text("HALF WALL 42\"", (m0 + b1 - SHOWER_ENTRY) / 2, gy + 1.5, 1.3)   # the shower side; open at the dressing-
    glass(sh, (m0, iy - 1), (b1 - SHOWER_ENTRY, iy - 1))               # room end
    drain(sh, (m0 + 3, iy + 2.5), (b1 - 3, iy + 2.5))                  # linear drain along the half wall
    vanity(sh, m0, y0, m0 + 22, y0 + 60, "DOUBLE VANITY 60", rot=90)   # plumbing wall, facing the door
    wy = (y0 + 60 + gy) / 2
    wc(sh, m0, wy - 15, m0 + 28, wy + 15)                              # between the vanity and the half wall (15"+ each)
    room_label(sh, "PRIMARY BATH", m0, y0, b1, S_IN, cx=(m0 + 22 + b1) / 2, cy=wy - 22, h=2.4)


def utility_block(sh):
    """Common bath and laundry side by side (labels + fixtures); experiments can swap this."""
    eq, fu = "A-EQPM", "A-FURN"
    hall = face("south hall wall", +1)
    l0, lw = face("pantry|laundry", +1), face("laundry|bath", -1)            # laundry galley
    b0, b1 = face("laundry|bath", +1), face("utility|bath", -1)              # bath
    be = face("bath|storage", -1)
    # bath: sink, then the toilet on the west wall (the plumbing wall shared back to back with the primary bath),
    # then a curbless shower across the end; the door at the east end keeps the toilet out of view from the
    # lounge. The shower is entered at the door (east) end; its valve (beside the entry) and head are on that end
    # wall (the laundry's), the head spraying down the shower's length, away from the opening
    vanity(sh, b1 - 18, 461.0, b1, 497.0, "VANITY 36", rot=90)       # 18" deep: 2" clear of the 32" door's swing
    wc(sh, b1 - 28, 499.0, b1, 529.0)                                        # 16" from its centre to the glass
    gy = 530.0                                                               # shower: full width x 36"
    wet_zone(sh, b0, gy, b1, be)
    sh.rect(b0, gy, b1, be, eq)
    glass(sh, (b1, gy), (b0 + 24, gy))                                       # 24" open entry, door side
    sh.text("SHOWER", (b0 + b1) / 2 + 6, gy + 9, 3.0)
    hy = gy + 20.0                                                           # head on the laundry wall, spraying
    sh.heads.append((b0, hy, 1.0, 0.0))                                      # down the shower's length
    sh.circle((b0 + 2.5, hy), 2.5, eq)
    for dy in (-5.0, 0.0, 5.0):
        sh.line((b0 + 5.5, hy + dy * 0.4), (b0 + 11.0, hy + dy), eq)
    sh.text("VALVE", b0 + 5, gy + 6, 1.6)                                    # valve beside the entry
    drain(sh, (b0 + 3, be - 3), (b1 - 3, be - 3))
    room_label(sh, "COMMON BATH", b0, hall, b1, be, cx=(b0 + b1 - 28) / 2, cy=488.0, h=2.4)
    sx, sy = (b0 + b1) / 2 - 6, (gy + be) / 2 + 4                            # skylight over the shower (a damp-rated
    sh.msp.add_circle((sx, sy), 6.0, dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})   # diffuser; its dome
    sh.text("SKYLIGHT", sx, sy, 1.6, "A-CLNG")                             # in the A-3 row; the fan is separate)
    # storage room behind the bath, open to the laundry
    s0 = face("bath|storage", +1)
    sh.rect(b1 - 12, s0, b1, S_IN, fu); sh.text("SHELVES", b1 - 6, (s0 + S_IN) / 2, 2.2, rot=90)
    sh.rect(b1 - 30, s0, b1 - 14, s0 + 14, eq); sh.text("ROBOT DOCK", b1 - 22, s0 + 7, 1.2)   # on the bath wall,
                                                                             # in and out through the open doorway
    room_label(sh, "STORAGE", b0, s0, b1, S_IN, cx=(b0 + b1 - 12) / 2 - 6, cy=(s0 + S_IN) / 2 + 6, h=3.4)
    # laundry galley, all on the bath wall: a chest freezer by the door (on a plinth, its lid level with the
    # counters; shelves above it at 5'), the dryer and washer on pedestals, then the sink counter, stopping short
    # of the storage room's opening; the panel across from the washer
    c1 = hall + 30.0
    sh.rect(lw - 22, hall + 0.5, lw, c1, eq)                 # 22" deep: clears the door swing
    sh.text("CHEST FREEZER", lw - 11, (hall + c1) / 2, 2.0, rot=90)
    y = c1 + 1.0
    for lbl in ("DRYER", "WASHER"):                          # facing the wall, washer on the left: the
                                                             # doors open apart (left-hinged washer)
        sh.rect(lw - 30, y, lw, y + 27, eq); sh.text(lbl, lw - 15, y + 13.5, 2.6, rot=90); y += 28
    c2 = 574.0 - 3.0                                         # sink counter, short of the storage opening's trim
    sh.rect(lw - 22, y + 1, lw, c2, fu)
    sh.text("COUNTER", lw - 11, y + 4, 1.4, rot=90)           # the 3D model's cue for the counter (not in the DXF)
    vanity(sh, lw - 18, (y + 1 + c2) / 2 - 7, lw, (y + 1 + c2) / 2 + 7, "SINK", rot=90)   # set into the counter
    pc = hall + 17.0                                         # panel on the pantry-side wall behind the door's swing
    sh.rect(l0, pc - 10, l0 + 4, pc + 10, eq); sh.text("PANEL", l0 + 10, pc, 2.5, rot=90)   # (electrician to confirm)
    sh.rect(l0 + 12, S_IN - 12, lw - 12, S_IN, fu)                           # rear wall: full-height shelves (clear of
                                                                              # the mech closet's folded bifold)
    sh.text("SHELVES TO 6'", (l0 + lw) / 2, S_IN - 6, 2.2)                  # up to the high window's sill
    room_label(sh, "LAUNDRY", l0, hall, lw, S_IN, cx=(l0 + lw) / 2 - 8, cy=582.0, h=4.0)


def wic(sh):
    """Dressing room (walk-in closet) beside the bath, entered from the bedroom by a cased opening in the hall
    corner: a walkway along the hall wall to the bath door, hanging down both long walls, drawers and shelves on
    the rear wall, room to dress in the middle. The bedroom TV on the wall beside it, centred on the bed."""
    x0, x1 = face("bath|wic", +1), face("suite|primary", -1)
    y0, y1 = face("south hall wall", +1), S_IN
    fu = "A-FURN"
    for a, b in ((x0, x0 + 24), (x1 - 24, x1)):                        # hanging, past the walkway
        h0 = SUITE_ENTRY[1] + 6
        sh.rect(a, h0, b, y1, fu)
        sh.line(((a + b) / 2, h0), ((a + b) / 2, y1), fu)
        sh.text("HANG", (a + b) / 2, (h0 + y1) / 2, 3.0, rot=90)
    sh.rect(x0 + 24, y1 - 24, x1 - 24, y1, fu); sh.text("DRAWERS + SHELVES", (x0 + x1) / 2, y1 - 12, 2.0)
    bx, by = face("suite|primary", +1), (y0 + y1) / 2 + PRIMARY_BED_DY  # bedroom TV, centred on the bed
    sh.rect(bx, by - 33.5, bx + 3, by + 33.5, fu); sh.text('TV 77"', bx + 6, by + 24, 2.6, rot=90)
    room_label(sh, "WIC / DRESSING", x0, y0, x1, y1, cx=(x0 + x1) / 2, cy=(SUITE_ENTRY[1] + y1) / 2 - 10, h=3.6)


def carport_size():
    """The carport's size label, e.g. 18' x 23'."""
    cx0, cy0, cx1, cy1 = CARPORT
    return f"{round((cx1 - cx0) / 12)}' x {round((cy1 - cy0) / 12)}'"


def driveway_outline():
    """Closed outline of the driveway, parkway apron included (lot inches)."""
    cx0, cy0, cx1, _ = CARPORT
    return [(cx0, EDGE_OF_PAVEMENT), (cx1, EDGE_OF_PAVEMENT), (cx1, cy0), (cx0, cy0)]


def wall_geometry():
    """All walls as one shapely (Multi)Polygon with the openings cut out."""
    solids = [ext_rect(ax, f, d, a, b) for ax, f, d, a, b in EXT_WALLS.values()]
    solids += [wall_rect(ax, c, a, b, t) for _, ax, c, a, b, t in WALLS]
    cuts = []
    for o in OPENINGS:
        axis, c, t = wall_info(o[0])
        cuts.append(wall_rect(axis, c, o[1], o[2], t + 0.2))
    return unary_union(solids).difference(unary_union(cuts))


def wall_classes():
    """The walls of wall_geometry() split by kind, openings cut out: {"A-WALL-EXTR": exterior, "A-WALL-PLMB": the
    2x6 plumbing walls, "A-WALL-INTR": the other partitions}. Where two kinds meet, the joint goes to the exterior
    wall, then the plumbing wall."""
    cuts = unary_union([wall_rect(*(lambda ax, c, t: (ax, c, o[1], o[2], t + 0.2))(*wall_info(o[0])))
                        for o in OPENINGS])
    ext = unary_union([ext_rect(ax, f, d, a, b) for ax, f, d, a, b in EXT_WALLS.values()])
    wet = unary_union([wall_rect(ax, c, a, b, t) for _, ax, c, a, b, t in WALLS if t == WET]).difference(ext)
    intr = unary_union([wall_rect(ax, c, a, b, t) for _, ax, c, a, b, t in WALLS if t != WET])
    intr = intr.difference(ext).difference(wet)
    out = {"A-WALL-EXTR": ext.difference(cuts), "A-WALL-PLMB": wet.difference(cuts), "A-WALL-INTR": intr.difference(cuts)}
    whole = wall_geometry()
    assert abs(sum(g.area for g in out.values()) - whole.area) < 1.0, "wall split lost or doubled area"
    return out


def build() -> Sheet:
    sh = Sheet()

    # ---- walls: union of exterior + interior rectangles, minus openings -----
    walls = wall_geometry()
    for poly in getattr(walls, "geoms", [walls]):
        h = sh.msp.add_hatch(color=8, dxfattribs={"layer": "A-WALL-PATT"})
        h.paths.add_polyline_path(list(poly.exterior.coords), is_closed=True)
        for ring in poly.interiors:
            h.paths.add_polyline_path(list(ring.coords), is_closed=True)
        sh.msp.add_lwpolyline(list(poly.exterior.coords), close=True, dxfattribs={"layer": "A-WALL"})
        for ring in poly.interiors:
            sh.msp.add_lwpolyline(list(ring.coords), close=True, dxfattribs={"layer": "A-WALL"})

    # ---- openings --------------------------------------------------------------
    for o in OPENINGS:
        name, a, b, kind = o[0], o[1], o[2], o[3]
        axis, c, t = wall_info(name)
        n0 = sh.mark()

        def P(u, v):                       # u along wall, v across (offset from centreline)
            return (u, c + v) if axis == "x" else (c + v, u)

        if kind == "window":
            for v in (-t / 6, t / 6):
                sh.line(P(a, v), P(b, v), "A-GLAZ")
            sh.line(P(a, -t / 2), P(b, -t / 2), "A-GLAZ")
            sh.line(P(a, t / 2), P(b, t / 2), "A-GLAZ")
        elif kind == "slider":
            m = (a + b) / 2
            sh.rect(*P(a, -2.0), *P(m + 2, -0.5), "A-GLAZ")
            sh.rect(*P(m - 2, 0.5), *P(b, 2.0), "A-GLAZ")
        elif kind == "door":
            hinge, swing = o[4], o[5]
            w = b - a
            hu = a if hinge == "a" else b
            fu = b if hinge == "a" else a
            v0 = swing * t / 2
            tip = P(hu, v0 + swing * w)
            sh.line(P(hu, v0), tip, "A-DOOR")
            # arc from the leaf tip to the far jamb
            cx, cy = P(hu, v0)
            ang1 = math.degrees(math.atan2(tip[1] - cy, tip[0] - cx))
            fx, fy = P(fu, v0)
            ang2 = math.degrees(math.atan2(fy - cy, fx - cx))
            lo, hi = sorted((ang1, ang2))
            if hi - lo > 180:
                lo, hi = hi, lo + 360
            sh.msp.add_arc((cx, cy), w, lo, hi, dxfattribs={"layer": "A-DOOR"})
        elif kind == "pair":               # two leaves hinged at the jambs, meeting in the middle
            swing, v0, m = o[5], o[5] * t / 2, (a + b) / 2
            for hu, fu in ((a, m), (b, m)):
                w = abs(fu - hu)
                tip = P(hu, v0 + swing * w)
                sh.line(P(hu, v0), tip, "A-DOOR")
                cx, cy = P(hu, v0)
                ang1 = math.degrees(math.atan2(tip[1] - cy, tip[0] - cx))
                fx, fy = P(fu, v0)
                ang2 = math.degrees(math.atan2(fy - cy, fx - cx))
                lo, hi = sorted((ang1, ang2))
                if hi - lo > 180:
                    lo, hi = hi, lo + 360
                sh.msp.add_arc((cx, cy), w, lo, hi, dxfattribs={"layer": "A-DOOR"})
        elif kind == "bifold":
            swing = o[5]
            v0 = swing * t / 2
            q = (b - a) / 4
            pts = [P(a, v0), P(a + q, v0 + swing * 10), P(a + 2 * q, v0),
                   P(a + 3 * q, v0 + swing * 10), P(b, v0)]
            for p0, p1 in zip(pts, pts[1:]):
                sh.line(p0, p1, "A-DOOR")
        elif kind == "pocket":             # leaf slid into the wall on the `hinge` side
            w = b - a
            p0, p1 = (a - w, a) if o[4] == "a" else (b, b + w)
            sh.line(P(p0, 0.0), P(p1, 0.0), "A-DOOR")
            sh.msp.add_line(P(a, 0.0), P(b, 0.0), dxfattribs={"layer": "A-DOOR", "linetype": "DASHED"})
        elif kind == "transom":            # glass above a door: note it in plan
            mx, my = P((a + b) / 2, 0.0)
            sh.text("TRANSOM ABOVE", mx + (8 if axis == "y" else 0), my, 2.0, rot=90 if axis == "y" else 0)
        elif kind == "cased" and len(o) > 5:   # dropped header over the opening: dashed, with its height
            for v in (-t / 2, t / 2):
                sh.msp.add_line(P(a, v), P(b, v), dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})
            mx, my = P((a + b) / 2, -t / 2 - 8 if axis == "y" else t / 2 + 4)
            sh.text(f"HEADER AT {fmt(o[5])}", mx, my, 2.4 if axis == "y" else 2.0, "A-CLNG", rot=90 if axis == "y" else 0)
        # other cased openings: just the gap
        if kind in ("window", "slider", "door", "pair", "bifold", "pocket"):     # one block per opening (cad_export)
            stem = {"window": "A-GLAZ-WIN", "slider": "A-DOOR-SLIDER", "door": "A-DOOR-SWING",
                    "pair": "A-DOOR-PAIR", "bifold": "A-DOOR-BIFOLD", "pocket": "A-DOOR-POCKET"}[kind]
            sh.groups.append((f"{stem}-{round(b - a)}IN", "A-GLAZ" if kind in ("window", "slider") else "A-DOOR",
                              P((a + b) / 2, 0.0), list(sh.msp)[n0:], o))

    # ---- rooms: labels with clear sizes ---------------------------------------
    def room(*a, **k):
        room_label(sh, *a, **k)

    hall_n, hall_s = face("bedroom hall wall", -1), face("south hall wall", -1)   # bedroom / lobby faces
    srow = face("south hall wall", +1)
    # peninsula: its stool face fixed (the dining room keeps its size); the kitchen side set for a 4'-6" aisle to
    # the range wall's counter fronts; an 18" seating overhang and a ~5" band behind the kitchen-side cabinets
    # for the sink's trap arm to the rear-wall vent
    pen_out = 546.9
    pen_in = face("kitchen|pantry", -1) - 24.0 - 54.0
    room("FOYER", E_IN, PORCH_Y + EXT, face("foyer wall", -1), FOYER_WALL_END, cx=410.0, cy=385.0, h=6.0)
    room("LOUNGE", face("foyer wall", +1), N_IN, face("lounge|gym", -1), KITCHEN_ROW - INT, cx=600.0, cy=428.0)
    room("DINING", E_IN, KITCHEN_ROW, pen_out, S_IN, cy=592.0)
    room("KITCHEN", pen_out, KITCHEN_ROW, face("kitchen|pantry", -1), S_IN, cx=622.0, cy=545.0, h=7.0)
    room("GYM", face("lounge|gym", +1), N_IN, face("gym|ensuite", -1), hall_n, cy=272.0)
    room("GUEST", face("ensuite|guest", +1), N_IN, face("guest|office", -1), hall_n, cy=272.0)
    room("OFFICE", face("guest|office", +1), N_IN, W_IN, hall_n, cy=272.0)
    room("PANTRY", face("kitchen|pantry", +1), srow, face("pantry|laundry", -1), face("pantry|mech", -1), h=5.5)
    room("MECH", face("kitchen|pantry", +1), face("pantry|mech", +1), face("pantry|laundry", -1), S_IN,
         cy=575.0, h=5.0)
    utility_block(sh)
    wic(sh)
    room("PRIMARY", face("suite|primary", +1), srow, W_IN, S_IN, cx=(face("suite|primary", +1) + W_IN - 80) / 2)
    hx0, hy = HATCH_X, (face("bedroom hall wall", +1) + hall_s) / 2      # attic pull-down ladder in the hall,
    sh.msp.add_lwpolyline([(hx0, hy - 15), (hx0 + 54, hy - 15), (hx0 + 54, hy + 15),
                           (hx0, hy + 15)], close=True,                 # running along it
                          dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})
    sh.text("ATTIC LADDER", hx0 + 27, hy, 2.6, "A-CLNG")
    sh.msp.add_circle((HALL_TUBE, HALL_TUBE_Y), 8.0, dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})
    sh.text('14" SKYLIGHT', HALL_TUBE, HALL_TUBE_Y, 1.6, "A-CLNG")
    sh.msp.add_circle((HALL_TUBE_1, HALL_TUBE_Y), 8.0, dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})
    sh.text('14" SKYLIGHT 2', HALL_TUBE_1, HALL_TUBE_Y, 1.6, "A-CLNG")
    sh.text("LOBBY", (HATCH_X + 54 + HALL_TUBE - 9) / 2, (face("bedroom hall wall", +1) + hall_s) / 2, 7.0, "A-AREA-IDEN")
    sh.text("PORCH", (E + PORCH_X) / 2, (N + PORCH_Y) / 2, 7.0, "A-AREA-IDEN")

    # ---- fixtures & furniture (simple symbols) --------------------------------
    eq, fu = "A-EQPM", "A-FURN"
    kw = face("kitchen|pantry", -1)
    sh.rect(pen_out, KITCHEN_ROW, pen_in, S_IN, eq)                           # peninsula
    # peninsula, kitchen side (facing it from the aisle, left to right): trash pull-out, the sink, the dishwasher
    # at the corner end; the sink across from the range, in a triangle with the range and fridge
    dw1 = S_IN - 24 - 3                                                       # a 3" filler at the corner (the DW
    sh.rect(pen_in - 24, dw1 - 24, pen_in, dw1, eq)                            # clears the corner cabinet's front)
    sh.text("DW", pen_in - 12, dw1 - 12, 3.5)                                 # dishwasher, right of the sink
    sy0 = dw1 - 60                                                            # 36" sink base, across from the range
    sh.rect(pen_in - 20, sy0 + 3, pen_in - 4, sy0 + 33, eq); sh.text("SINK", pen_in - 12, sy0 + 18, 3.0, rot=90)
    sh.rect(pen_in - 24, sy0 - 24, pen_in, sy0, eq)                           # 24" triple pull-out, left of the
    sh.text("TRASH", pen_in - 12, sy0 - 12, 3.0)                              # sink: trash, recycling, food scraps
    sh.rect(pen_out, S_IN - 15, pen_out + 24, S_IN, eq)                        # 15" drink fridge under the counter,
    sh.text("BEV", pen_out + 12, S_IN - 7.5, 3.0)                              # stool side, corner by the south wall
    sh.line((pen_out + 18, KITCHEN_ROW), (pen_out + 18, S_IN), eq)            # 18" overhang
    sh.rect(pen_in, S_IN - 24, kw - 24, S_IN, eq)                             # window counter, to the tall corner unit
    r0 = KITCHEN_ROW + 36 + 30                                                # range wall: 30" of counter by
    sh.rect(kw - 24, KITCHEN_ROW + 36, kw, S_IN, eq)                          # the fridge (its landing and the
    sh.rect(kw - 24, r0, kw, r0 + 36, eq); sh.text("RANGE", kw - 12, r0 + 18, 3.5, rot=90)   # range's), the 36"
    for y0, y1, ty in ((KITCHEN_ROW + 36, r0, (KITCHEN_ROW + 36 + r0) / 2),  # range, then counter to the corner;
                       (r0 + 36, S_IN, (r0 + 36 + S_IN - 18) / 2)):         # wall cabinets right up to the hood
        sh.msp.add_lwpolyline([(kw - 15, y0), (kw, y0), (kw, y1), (kw - 15, y1)], close=True,   # on both sides
                              dxfattribs={"layer": eq, "linetype": "DASHED"})   # (15" deep, 18" over the
        sh.text("WALL CAB. ABOVE", kw - 7.5, ty, 1.4, rot=90)                   # counter)
    sh.msp.add_lwpolyline([(kw - 15, r0), (kw, r0), (kw, r0 + 36), (kw - 15, r0 + 36)], close=True,   # hood
                          dxfattribs={"layer": eq, "linetype": "DASHED"})   # cabinet over the range: 15" deep,
    sh.text("HOOD CAB. ABOVE", kw - 4, r0 + 18, 1.4, rot=90)                    # in line with the others; the insert 27" over the cooktop
    px = face("kitchen|pantry", +1)                                           # its duct: through the wall into
    hd = (px, r0 + 2, px + 12, min(r0 + 24, face("pantry|mech", -1)))         # a soffit at the top of the
    sh.msp.add_lwpolyline([(hd[0], hd[1]), (hd[2], hd[1]), (hd[2], hd[3]), (hd[0], hd[3])], close=True,   # pantry
                          dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})   # wall, up through the attic
    sh.text("HOOD DUCT", (hd[0] + hd[2]) / 2, (hd[1] + hd[3]) / 2, 1.4, "A-CLNG", rot=90)   # to the roof
    sh.rect(kw - 18, S_IN - 18, kw, S_IN, eq)                                 # corner appliance garage on the
    sh.text("APPL. GARAGE", kw - 9, S_IN - 9, 1.2)                            # counter, under the wall cabinet
    sh.rect(kw - 30, KITCHEN_ROW, kw, KITCHEN_ROW + 36, eq); sh.text("FRIDGE", kw - 27, KITCHEN_ROW + 18, 3.5, rot=90)
    sh.msp.add_lwpolyline([(kw - 24, KITCHEN_ROW), (kw, KITCHEN_ROW), (kw, KITCHEN_ROW + 36),   # cabinet above the
                           (kw - 24, KITCHEN_ROW + 36)], close=True,                             # fridge, 24" deep,
                          dxfattribs={"layer": eq, "linetype": "DASHED"})                        # to the wall
    sh.text("CAB. ABOVE FRIDGE", kw - 12, KITCHEN_ROW + 18, 1.4, rot=90)                         # cabinets' top
    sh.rect(kw - 28, KITCHEN_ROW - 3, kw, KITCHEN_ROW, eq)                    # full-height end panel: the fridge's side
    sh.text("END PANEL", kw - 14, KITCHEN_ROW - 6, 1.6)                       # hidden from the lounge
    m0 = sh.mark()
    for y in (476.7, 512.9, 544.5):                                           # 3 stools
        sh.circle((pen_out - 8, y), 7.5, fu)
    dcx = (E_IN + pen_out) / 2                                                # dining table
    sh.rect(dcx - 20, 523 - 42, dcx + 20, 523 + 42, fu)                      # 84" x 40" table
    for dy in (-28, 0, 28):                                                   # 8 chairs: 3 a side + ends
        sh.circle((dcx - 28, 523 + dy), 7, fu); sh.circle((dcx + 28, 523 + dy), 7, fu)
    for y in (523 - 51, 523 + 51):
        sh.circle((dcx, y), 7, fu)
    seat_cy = (305.0 + 396.0) / 2           # centre of the sectional's seating area
    tv = face("foyer wall", +1)
    hx, (hy0, hy1) = tv + HEARTH_D, HEARTH_Y              # hearth bench (drawn before the TV, whose label sits
    sh.rect(tv, hy0, hx, hy1, fu)                          # over it: the 3D model reads the first label inside)
    sh.text("HEARTH BENCH", tv + 16, TV_CY - 12, 3.0, rot=90)       # clear of the TV label's search box
    for (a, b), lab in ((HEARTH_FIRE, "ELEC. FIREPLACE"), *((c, "CUBBY") for c in HEARTH_CUBBIES)):
        for p, q in (((hx - 3, a), (hx, a)), ((hx - 3, b), (hx, b)), ((hx - 3, a), (hx - 3, b))):
            sh.line(p, q, "A-EQPM")                        # openings in the bench face
        sh.text(lab, hx + 6, (a + b) / 2, 2.5 if lab == "CUBBY" else 3.0, rot=90)
    sh.rect(tv, TV_CY - 39.25, tv + 3, TV_CY + 39.25, fu); sh.text('TV 90"', tv + 8, TV_CY, 4.0, rot=90)   # 90" TV
    sh.msp.add_lwpolyline([(505.0, 267.0), (635.0, 267.0), (635.0, 396.0), (597.0, 396.0), (597.0, 305.0),
                           (505.0, 305.0)], close=True, dxfattribs={"layer": fu})   # L sectional, 38" deep
    sh.text("L SECTIONAL", 551.0, 287.0, 4.0)
    sh.rect(533.0, seat_cy - 23, 579.0, seat_cy + 23, fu)                     # 46" square table
    sh.movable_since(m0)
    fw = face("foyer wall", -1)             # closet | bench niche | closet on the foyer side of the TV wall
    for y0, y1, lab in ((300.0, 330.0, "CLOSET"), (330.0, 370.0, "BENCH"), (370.0, 400.0, "CLOSET")):
        sh.rect(fw - 18, y0, fw, y1, fu); sh.text(lab, fw - 9, (y0 + y1) / 2, 3.0, rot=90)

    def bed(head_x, cy, w, d):              # 80" mattress + 3" headboard on the wall at head_x,
        hb = head_x + d * 3                 # running in x-direction d; 18" x 16" nightstands
        ft = hb + d * 80
        y0, y1 = cy - w / 2, cy + w / 2
        sh.rect(min(head_x, hb), y0, max(head_x, hb), y1, fu)                 # headboard
        sh.rect(min(hb, ft), y0, max(hb, ft), y1, fu)                         # mattress
        p0, p1 = sorted((hb + d * 2, hb + d * 16))
        sh.rect(p0, y0 + 3, p1, cy - 2, fu); sh.rect(p0, cy + 2, p1, y1 - 3, fu)   # pillows
        n0, n1 = sorted((head_x, head_x + d * 16))
        for ny in (y0 - 18, y1):
            sh.rect(n0, ny, n1, ny + 18, fu)                                  # nightstands

    open_mid = (N_IN + hall_n - 24) / 2     # gym, guest, office: head wall from the window side to the closets (the gym has none)
    m0 = sh.mark()
    bed(face("lounge|gym", +1), open_mid, 60, +1)
    bed(face("guest|office", -1), GUEST_BED_Y, 60, -1)     # guest: head on the office wall, toward the street
    gx = face("ensuite|guest", +1)                          # so the TV, centred on it, clears the ensuite door's trim
    sh.rect(gx, GUEST_BED_Y - 24, gx + 3, GUEST_BED_Y + 24, fu); sh.text('TV 55"', gx + 6, GUEST_BED_Y, 2.2, rot=90)
    bed(W_IN, open_mid, 60, -1)
    bed(W_IN, (srow + S_IN) / 2 + PRIMARY_BED_DY, 76, -1)   # primary: the whole west wall is open
    sh.movable_since(m0)
    n0, ny = HALL_END + INT / 2, hall_n + INT                                 # reading nook: open floor, no built-ins
    sh.text("READING NOOK", (n0 + W_IN) / 2 + 12, ny + 30, 3.5, "A-AREA-IDEN")

    def closet(x0, x1, label="CL"):          # 24" reach-in closets on the hall wall
        y1 = hall_n
        sh.rect(x0, y1 - 24, x1, y1, fu)
        sh.line((x0, y1 - 12), (x1, y1 - 12), fu)
        sh.text(label, (x0 + x1) / 2, y1 - 18, 4.0)

    gap = 12.0                               # each closet stops 12" from its door's latch-side jamb: the trim,
                                             # and the light switch on the hall wall beside the door (no gym closet)
    sx, sb = face("nook return", -1), face("nook recess", -1)      # guest, office: a closet past the door, with storage
    for c0, c1, t in ((939.5 + gap, face("guest|office", -1), "STORAGE ABOVE, TO CEILING"),   # cabinets over it (the
                      (1103.0 + gap, sx, "STORAGE ABOVE, TO CLG")):                           # closet's doors to 7'-0")
        closet(c0, c1)
        sh.text(t, (c0 + c1) / 2, hall_n - 5, 2.2 if c1 - c0 > 80 else 1.8)
    sh.rect(sx, hall_n - 24, W_IN, sb, fu)                         # back-to-back bookshelves: the office's, and the
    sh.text("BOOKSHELVES", (sx + W_IN) / 2, (hall_n - 24 + sb) / 2, 2.2)                      # nook's in its recess
    nb = face("nook recess", +1)
    sh.rect(W_IN - NOOK_SHELF_W, nb, W_IN, nb + NOOK_SHELF_D, fu)
    sh.text("BOOKSHELVES", W_IN - NOOK_SHELF_W / 2, nb + 4, 2.2)
    sh.text("S", 425.0, PORCH_Y + EXT + 4, 2.4)                         # front door, latch side
    hs_ = face("south hall wall", -1)                                  # other switches (see docs/06):
    for x, y in ((face("lounge|gym", -1) - 4, HALL_N - 12),            # hall opening (lounge, kitchen cans)
                 (680.0, face("bedroom hall wall", +1) + 4),           # hall 3-way, at the opening
                 (1092.0, hs_ - 4),                                    # hall 3-way, near the suite's door
                 (604.0, S_IN - 4),                                    # kitchen backsplash, under the window
                 (E_IN + 4, 508.0),                                    # dining slider
                 (686.0, hs_ - 4),                                     # pantry, hall side (kitchen side of the door)
                 (800.0, face("south hall wall", +1) + 4),             # laundry
                 (face("pantry|laundry", +1) + 4, 534.0),              # mech closet + storage (2-gang)
                 (872.0, face("south hall wall", +1) + 4),             # common bath
                 (face("ensuite|guest", -1) - 4, 321.0),               # guest ensuite, street side of its door
                 (face("bath|wic", -1) - 4, 506.0),                    # primary bath
                 (1102.0, face("south hall wall", +1) + 4),            # primary 4-gang: its hall wall, by the nook
                 (HALL_END + INT / 2 + 4, 455.0)):                     # primary bedroom light: end wall, nook side
        sh.text("S", x, y, 2.4)
    for x in (778.5 - 6, 939.5 + 6, 1103.0 + 6):                      # light switches, latch side
        sh.text("S", x, hall_n - 4, 2.4)

    common_bath(sh)


    p0, p1 = face("kitchen|pantry", +1), face("pantry|laundry", -1)          # pantry shelves
    pm = face("pantry|mech", -1)
    sh.rect(p0, srow, p0 + 16, pm, eq); sh.rect(p1 - 16, srow, p1, pm, eq)   # full length: the door swings out
    sh.rect(p0 + 16, pm - 16, p1 - 16, pm, eq)

    sh.circle((p0 + 13, S_IN - 13), 12.0, eq); sh.text("HPWH", p0 + 13, S_IN - 13, 3.0)   # mech
    sh.circle((p0 + 36, S_IN - 10), 9.0, eq); sh.circle((p0 + 51, S_IN - 7), 5.0, eq)
    sh.rect(p0, face("pantry|mech", +1), p0 + 22, face("pantry|mech", +1) + 22, eq)
    sh.text("RACK", p0 + 11, face("pantry|mech", +1) + 11, 3.0)
    fd = (p0 + 61, S_IN - 24)                                                 # floor drain (trap primer): the
    sh.circle(fd, 2.5, eq); sh.text("FD", fd[0], fd[1] - 7, 2.5)              # T&P, pan, condensate, softener, RO

    primary_bath(sh)

    # ---- site ----------------------------------------------------------------------
    sh.rect(LOT_X0, 0, LOT_X0 + LOT_W, LOT_D, "C-PROP")
    cx0, cy0, cx1, cy1 = CARPORT
    for x0, y0 in ((cx0, cy0), (cx0, cy1 - 6)):
        sh.rect(x0, y0, x0 + 6, y0 + 6, "A-WALL")
    sh.msp.add_lwpolyline([(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)], close=True,
                          dxfattribs={"layer": "L-SITE", "linetype": "DASHED"})
    py = cy0 + CARPORT_WALK                                                   # walkway | parking line
    sh.msp.add_line((cx0, py), (cx1, py), dxfattribs={"layer": "L-SITE", "linetype": "DASHED"})
    sh.text("COVERED WALKWAY (NOT PARKING)", (cx0 + cx1) / 2, cy0 + CARPORT_WALK / 2, 7.0)
    sx = cx0 + 6                                                              # two stalls, clear of the posts
    for k in range(2):
        sh.rect(sx + k * STALL_W, py, sx + (k + 1) * STALL_W, py + STALL_D, "L-SITE")
    sh.text("CARPORT", (cx0 + cx1) / 2, py + STALL_D / 2 + 14, 10.0, "A-AREA-IDEN")
    sh.text(carport_size(), (cx0 + cx1) / 2, py + STALL_D / 2, 6.5, "A-AREA-IDEN")
    sh.text("2 SPACES, 8'-6\" x 18'-0\"", (cx0 + cx1) / 2, py + STALL_D / 2 - 14, 5.0, "A-AREA-IDEN")
    sh.msp.add_lwpolyline(driveway_outline(), close=True, dxfattribs={"layer": "L-SITE"})
    sh.text("DRIVEWAY", (CARPORT[0] + CARPORT[2]) / 2, 120.0, 9.0, "A-AREA-IDEN")
    for wall, x0, x1 in canopies():                                           # window canopies
        y, d = (N, -CANOPY_D) if wall == "north" else (S, CANOPY_D)
        sh.msp.add_lwpolyline([(x0, y), (x0, y + d), (x1, y + d), (x1, y)],
                              dxfattribs={"layer": "A-CANP", "linetype": "DASHED"})
        sh.text("CANOPY ABOVE", (x0 + x1) / 2, y + d / 2, 3.0, "A-CANP")
    px0, py0 = PORCH_OUT                                                      # porch: 1' forward and 8" east,
    sh.rect(px0, py0, PORCH_X, N, "L-SITE"); sh.rect(px0, N, E, PORCH_Y, "L-SITE")   # its step in front
    sh.rect(px0 + 4, py0 - 24, PORCH_X - 4, py0, "L-SITE")
    sh.msp.add_lwpolyline([(px0, py0), (PORCH_X, py0), (PORCH_X, N), (px0, N)], close=True,
                          dxfattribs={"layer": "A-CANP", "linetype": "DASHED"})          # canopy over the 1'
    sh.text("CANOPY ABOVE (9')", (px0 + PORCH_X) / 2, py0 + 5, 2.4, "A-CANP")
    rx0, ry0, rx1, ry1 = CARPORT_ROOF                                         # carport roof: its front edge in
    sh.msp.add_lwpolyline([(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)], close=True,   # line with the canopy's
                          dxfattribs={"layer": "A-CANP", "linetype": "DASHED"})
    sh.text("CARPORT ROOF ABOVE (9')", (rx0 + rx1) / 2, ry0 + 5, 2.4, "A-CANP")
    sh.text("8'-0\" x 5'-0\"", (px0 + PORCH_X) / 2, N + 12, 3.0)
    sh.rect(E, N, E + 6, N + 6, "A-WALL")                                     # porch corner post
    sh.rect(*ENTRY_COURT, "L-SITE")                                           # entry court + seat wall
    sh.text("ENTRY COURT", (ENTRY_COURT[0] + ENTRY_COURT[2]) / 2, 184.0, 6.0, "A-AREA-IDEN")
    for b in ENTRY_WALLS:
        sh.rect(*b, "A-WALL")
    sh.text('24" SEAT WALL', (ENTRY_WALLS[0][0] + ENTRY_WALLS[0][2]) / 2, 146.0, 5.0)
    sh.text("WOOD-LOOK FEATURE WALL", (E + PORCH_X) / 2, PORCH_Y - 6, 2.4)        # porch back walls
    # courtyard
    fy = cy1 + 3
    sh.rect(LOT_X0 + 6, fy + 1, E, fy + 61, "L-SITE"); sh.text("PAVERS", LOT_X0 + 106, fy + 31, 6.0)
    sh.rect(LAWN[2], fy + 61, E, LOT_D - 6, "L-SITE")                                  # patio: pavers from the house
    sh.text("PAVERS (PATIO)", (LAWN[2] + E) / 2, 660.0, 4.0, rot=90)                  # wall out to the lawn, at grade:
                                                                                        # the 0-5' zone and the slider's landing
    sh.rect(*LAWN, "L-PLNT")                                                            # pavers to the rear fence
    sh.text("LAWN", (LAWN[0] + LAWN[2]) / 2, (LAWN[1] + LAWN[3]) / 2, 7.0)
    # courtyard at floor level, rear yard lower (near natural grade): a low retaining wall on the line of the
    # house's east wall, house corner to the rear fence, with steps down into the rear yard
    sh.rect(E, S, E + EXT, LOT_D, "A-WALL")
    h = sh.msp.add_hatch(color=8, dxfattribs={"layer": "A-WALL-PATT"})
    h.paths.add_polyline_path([(E, S), (E + EXT, S), (E + EXT, LOT_D), (E, LOT_D)], is_closed=True)
    y0, y1 = STEPS_Y
    sh.rect(E + EXT, y0, E + EXT + 24, y1, "L-SITE")                                   # 3 risers, 12" treads
    sh.line((E + EXT + 12, y0), (E + EXT + 12, y1), "L-SITE")
    sh.line((E + EXT + 4, (y0 + y1) / 2), (E + EXT + 40, (y0 + y1) / 2), "A-ANNO-TEXT")
    sh.text("DN", E + EXT + 48, (y0 + y1) / 2, 4.0)
    sh.text("3 STEPS", E + EXT + 12, y0 - 6, 3.0)
    sh.text("LOW RETAINING WALL", E + EXT + 6, (y1 + LOT_D) / 2, 2.6, rot=90)
    sh.text("REAR YARD: TERRACES AND SITE WALLS PER THE GRADING PLAN", (E + W) / 2 - 120, (S + LOT_D) / 2 + 40, 5.0)
    gx = E - GATE_L                                                                     # carport gate: hinged at the
    sh.line((LOT_X0, fy), (gx, fy), "A-FENC"); sh.line((gx, fy), (E, fy), "A-FENC")   # house corner, swings into
    sh.msp.add_arc((E, fy), GATE_L, 180.0, 270.0,                                      # the carport and opens flat
                   dxfattribs={"layer": "A-FENC", "linetype": "DASHED"})               # against the house wall
    sh.text("6' FENCE", (LOT_X0 + gx) / 2, fy + 10, 4.0)
    sh.text(f"{fmt(GATE_L)} GATE, OPENS FLAT AGAINST THE HOUSE", (gx + E) / 2, fy + 10, 4.0)
    for x, y in EXIST_TREES:                                                            # existing olives in the parkway
        sh.circle((x, y), 18.0, "L-PLNT"); sh.circle((x, y), 3.0, "L-PLNT")
    sh.circle(PRIVACY_TREE, 18.0, "L-PLNT"); sh.circle(PRIVACY_TREE, 3.0, "L-PLNT")
    sh.text("NEW PRIVACY TREE", PRIVACY_TREE[0], PRIVACY_TREE[1] + 28, 5.0)
    sh.circle(FRONT_TREE, 18.0, "L-PLNT"); sh.circle(FRONT_TREE, 3.0, "L-PLNT")
    sh.text("NEW TREE", FRONT_TREE[0], FRONT_TREE[1] + 28, 5.0)
    tx = sum(t[0] for t in EXIST_TREES) / len(EXIST_TREES)
    sh.text("EXIST. MATURE OLIVE TREES TO REMAIN", tx, -140.0, 5.0)
    sh.rect(LOT_X0 + 6, 262, LOT_X0 + 54, 382, "L-SITE"); sh.text("BINS", LOT_X0 + 30, 322, 5.0, rot=90)        # bin pad
    sh.rect(LOT_X0 + 6, CARPORT[1] - 60, CARPORT[0], 258, "L-SITE"); sh.text("PAVERS", (LOT_X0 + CARPORT[0]) / 2, 220, 3.5)  # path:
                                                                                        # driveway to the bin enclosure
    sh.rect(CARPORT[0] - 60, 258, CARPORT[0], CARPORT[3] + 3, "L-SITE"); sh.text("DG", CARPORT[0] - 30, 420, 3.0, rot=90)  # 5' beside the carport
    hx = sum(next(w[3:5] for w in WALLS if w[0] == "bath|storage")) / 2               # heat pump outdoor: behind the storage
                                                                                        # room, between the two high windows
    sh.rect(hx - 21, S + 10, hx + 21, S + 30, "A-EQPM")                                 # unit behind the laundry
    sh.rect(hx - 27, S + 4, hx + 27, S + 36, "A-FENC")                                  # dog guard
    sh.text("CONDENSER", hx, S + 20, 3.5)
    sh.line((LOT_X0, 386), (LOT_X0 + 60, 386), "A-FENC"); sh.line((LOT_X0 + 60, 386), (LOT_X0 + 60, 258), "A-FENC")
    sh.line((W, N), (WEST_GATE[0], N), "A-FENC"); sh.line((WEST_GATE[1], N), (LOT_X0 + LOT_W, N), "A-FENC")  # west fence
    sh.text("6' FENCE + GATE", (W + LOT_X0 + LOT_W) / 2, N - 10, 4.0)

    # ---- dimensions ----------------------------------------------------------------
    yb = LOT_D + 28
    for x0, x1, lab in ((LOT_X0, cx0, None), (cx0, E, None), (E, W, None), (W, LOT_X0 + LOT_W, None)):
        sh.dim((x0, LOT_D), (x1, LOT_D), (0, yb), lab or fmt(x1 - x0))
    sh.dim((LOT_X0, 0), (LOT_X0 + LOT_W, 0), (0, -30), fmt(LOT_W))
    xv = W + 40
    for y0, y1 in ((0, N), (N, S), (S, LOT_D)):
        sh.dim((W, y0), (W, y1), (xv, 0), fmt(y1 - y0), angle=90)

    # ---- true north, title -----------------------------------------------------
    t = math.radians(PLAN_NORTH_AZ)
    ux, uy = math.sin(t), -math.cos(t)
    bx, by, L = 1060.0, 210.0, 100.0
    tip = (bx + ux * L, by + uy * L)
    sh.line((bx, by), tip, "A-ANNO-TEXT")
    hx, hy = -uy, ux
    base = (tip[0] - ux * 18, tip[1] - uy * 18)
    sh.msp.add_solid([tip, (base[0] + hx * 7, base[1] + hy * 7), (base[0] - hx * 7, base[1] - hy * 7)],
                     dxfattribs={"layer": "A-ANNO-TEXT"})
    sh.text("TRUE N", tip[0] + ux * 14, tip[1] + uy * 14, 11.0)
    sh.text("PLAN NORTH (STREET) ↓", LOT_W / 2, -70.0, 12.0)
    sh.text("ACOSTA RESIDENCE - 220 LAUREL DR - FLOOR PLAN AND SITE", LOT_W / 2, LOT_D + 95, 16.0)
    sh.text(f"Walls: exterior {EXT:g}\", interior {INT:g}\", plumbing {WET:g}\". "
            "Room sizes are clear (finish face to finish face).", LOT_W / 2, LOT_D + 75, 8.0)
    sh.text(NOTICE, LOT_W / 2, LOT_D + 58, 7.0)
    return sh


def ftin(v: float) -> str:
    """Inches -> 12'-3¼" (to the nearest 1/8")."""
    neg, v = v < 0, abs(v)
    ft, inch = divmod(round(v * 8) / 8, 12)
    whole, frac = int(inch), inch - int(inch)
    f = {0.125: "⅛", 0.25: "¼", 0.375: "⅜", 0.5: "½", 0.625: "⅝", 0.75: "¾", 0.875: "⅞"}.get(round(frac, 3), "")
    return f"{'-' if neg else ''}{int(ft)}'-{whole}{f}\""


def plan_dim_strings(first=50.0, step=30.0):
    """The floor plan's dimension strings, as on A-2: [(points, offset line, horizontal?, face measured from)].
    Openings, walls and overall along the street (north) and rear (south) faces, `first` out from the wall and
    `step` apart; walls and overall up the west face; openings up the east face."""
    n_walls = [E, PORCH_X] + [wall_info(n)[1] for n in ("lounge|gym", "gym|ensuite", "ensuite|guest", "guest|office")] + [W]
    s_walls = [E, 674.0] + [next(w[2] for w in WALLS if w[0] == n) for n in ("pantry|laundry", "laundry|bath")] + \
              [884.5, 1062.0, W]
    n_open = [v for o in OPENINGS if o[0] == "north" for v in o[1:3]]
    s_open = [v for o in OPENINGS if o[0] == "south" for v in o[1:3]]
    e_open = [v for o in OPENINGS if o[0] == "east" for v in o[1:3]]
    f, s = first, step
    return [([PORCH_X, W] + n_open, N - f, True, N), (n_walls, N - f - s, True, N), ([E, W], N - f - 2 * s, True, N),
            ([E, W] + s_open, S + f, True, S), (s_walls, S + f + s, True, S), ([E, W], S + f + 2 * s, True, S),
            ([N, HALL_N, HALL_S, S], W + f, False, W), ([N, S], W + f + s + 5, False, W),
            ([PORCH_Y, S] + e_open, E - 30, False, E)]


PLAN_REV = "2026-12-31"     # revision stamp on the delivered DXFs: bump whenever the plan changes

# Layers of the delivered DXF: name -> (ACI colour, plot weight in 1/100 mm, linetype, description).
CAD_LAYERS = {
    "A-WALL": (7, 50, None, "Walls, drawn to their finished faces"),
    "A-WALL-EXTR": (7, 50, None, "Exterior walls: 2x6, sheathing, stucco; drawn to their finished faces"),
    "A-WALL-INTR": (7, 35, None, "Interior partitions: 2x4"),
    "A-WALL-PLMB": (7, 35, None, "Plumbing walls: 2x6"),
    "A-WALL-PATT": (8, 9, None, "Wall fill"),
    "A-WALL-FRAM": (1, 18, "DASHED2", "Exterior face of stud, 1 3/8\" inside the finished face"),
    "A-DOOR": (3, 25, None, "Doors (blocks; nominal sizes)"),
    "A-DOOR-IDEN": (3, 13, None, "Door tags, as the A-2 door schedule"),
    "A-GLAZ": (4, 25, None, "Windows and glass (blocks; nominal sizes)"),
    "A-GLAZ-IDEN": (4, 13, None, "Window tags, as the A-2 window schedule"),
    "A-FLOR-CASE": (30, 18, None, "Built-in casework: cabinets, counters, closets, shelves, benches"),
    "A-FLOR-CASE-IDEN": (30, 13, None, "Casework labels"),
    "A-FURN": (9, 13, None, "Loose furniture (reference only)"),
    "A-EQPM": (6, 18, None, "Appliances and mechanical equipment"),
    "A-EQPM-IDEN": (6, 13, None, "Equipment labels"),
    "P-FIXT": (140, 18, None, "Plumbing fixtures"),
    "P-FIXT-IDEN": (140, 13, None, "Plumbing fixture labels"),
    "E-LITE-SWCH": (40, 13, None, "Light switch locations (S)"),
    "S-COLS": (2, 35, None, "Carport and porch posts"),
    "A-FLOR-OVHD": (8, 13, "DASHED", "Overhead: headers, attic hatch, skylights, ceiling changes, canopies, carport roof"),
    "A-ROOF": (5, 25, "DASHED", "Roof above: eaves, ridge, shed / gable break"),
    "A-ROOF-IDEN": (5, 13, None, "Roof labels and slopes"),
    "A-AREA-IDEN": (7, 25, None, "Room names and clear sizes"),
    "A-ANNO-DIMS": (1, 13, None, "Dimensions"),
    "A-ANNO-TEXT": (7, 18, None, "Notes on the plan"),
    "A-ANNO-NOTE": (7, 18, None, "General notes and the revision stamp"),
    "C-PROP": (5, 35, "PHANTOM", "Property line"),
    "C-PROP-SBCK": (200, 18, "DASHED", "Required yards (setback lines)"),
    "L-SITE": (94, 18, None, "Paving and site surfaces"),
    "L-WALL": (94, 35, None, "Site walls"),
    "L-PLNT": (3, 13, None, "Planting"),
    "L-SITE-FENC": (8, 25, None, "Fences and gates"),
}
CABINET_DETAIL = {"APPL. GARAGE", "END PANEL", "TRASH", "NICHE"}   # labels left out of the plan DXF
MIN_TEXT = 3.0          # 1/16" plotted at 1/4" = 1'-0"
STUD_FACE = 0.875 + 0.5     # stucco + sheathing: the exterior face of stud behind the finished face
FRONT_YARD, SIDE_YARD, REAR_YARD = 240.0, 0.1 * LOT_W, 0.2 * LOT_D   # required yards (docs/11)
# build()'s working layer names -> the National CAD Standard's, in the delivered files
STD_LAYERS = {"A-CLNG": "A-FLOR-OVHD", "A-CANP": "A-FLOR-OVHD", "A-FENC": "L-SITE-FENC"}
PLUMBING = {"WC", "SINK", "TUB", "VANITY", "DOUBLE", "SHOWER"}
CASEWORK = {"WALL", "HALF", "APPL", "CAB", "TRASH", "NICHE", "HOOD"}
DOOR_KINDS = ("door", "pair", "slider", "bifold", "pocket")


def door_marks():
    """The door numbers of A-2's schedule: {(wall, from, to): (mark, width, height, type)}."""
    out = {}
    for i, o in enumerate((o for o in OPENINGS if o[3] in DOOR_KINDS), 1):
        w = 36.0 if o[0] == "porch front" else o[2] - o[1]
        h = (o[6] if len(o) > 6 else 96.0) if o[3] in ("bifold", "pair") else 96.0
        typ = {"slider": "SLIDING GLASS", "bifold": "BIFOLD", "pocket": "POCKET", "pair": "PAIR"}.get(o[3], "HINGED")
        out[(o[0], o[1], o[2])] = (str(i), w, h, typ)
    return out


def window_marks():
    """The window letters of A-2's schedule (one per size and sill): {(wall, from, to): (mark, width, height,
    sill, head)}."""
    letters, seen, out = iter("ABCDEFGHJKLMNP"), {}, {}
    for o in OPENINGS:
        if o[3] not in ("window", "transom"):
            continue
        sill, head = (o[4], o[5]) if len(o) > 4 else (30.0, 96.0)
        key = (round(o[2] - o[1], 1), round(head - sill, 1), round(sill, 1), o[0] in EXT_WALLS)
        if key not in seen:
            seen[key] = next(letters)
        out[(o[0], o[1], o[2])] = (seen[key], o[2] - o[1], head - sill, sill, head)
    return out


ARIAL_TTF = [Path("/mnt/c/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arial.ttf"),
             Path("/usr/share/fonts/truetype/msttcorefonts/Arial.ttf")]


def _arial_metrics():
    """Arial's advance widths, cap height and descent (font units), for placing justified text."""
    from fontTools.ttLib import TTFont
    path = next((p for p in ARIAL_TTF if p.exists()), None)
    if path is None:
        return None
    f = TTFont(str(path), lazy=True)
    cmap, hmtx, os2 = f.getBestCmap(), f["hmtx"], f["OS/2"]
    adv = {cp: hmtx[g][0] for cp, g in cmap.items()}
    return adv, os2.sCapHeight, -os2.sTypoDescender, hmtx[".notdef"][0]


def fix_text_inserts(doc) -> None:
    """Store each justified TEXT / ATTRIB / ATTDEF's insert point (DXF code 10) where CAD would compute it: the
    left end of the baseline, from Arial's metrics. ezdxf writes it equal to the alignment point and leaves the
    rest to the CAD program, but converters (ODA) and some viewers use it as is, which throws centred text off by
    half its width. Run last, on the finished drawing."""
    m = _arial_metrics()
    if m is None:
        print("   (Arial not found: justified text inserts left as the alignment points)")
        return
    ents = [e for e in doc.modelspace().query("TEXT INSERT")]
    for b in doc.blocks:
        if not b.name.startswith("*Model"):
            ents += list(b.query("TEXT ATTDEF"))
    for e in [x for e in ents for x in (e.attribs if e.dxftype() == "INSERT" else [e])]:
        ha, va = e.dxf.get("halign", 0), e.dxf.get("valign", 0)
        if (ha == 0 and va == 0) or ha in (3, 5) or not e.dxf.hasattr("align_point"):
            continue
        e.dxf.insert = _text_corners(e, m)[0]


def _text_corners(e, m):
    """A TEXT's baseline-left insert and its four corners (cap-height box), from Arial's metrics."""
    adv, cap, desc, miss = m
    ha, va = e.dxf.get("halign", 0), e.dxf.get("valign", 0)
    h, wf = e.dxf.height, e.dxf.get("width", 1.0)
    em = h / cap                                         # drawing units per font unit (height = cap height)
    w = sum(adv.get(ord(ch), miss) for ch in e.dxf.text) * em * wf
    a = math.radians(e.dxf.get("rotation", 0.0))
    if (ha == 0 and va == 0) or not e.dxf.hasattr("align_point"):
        p, dx, dy = e.dxf.insert, 0.0, 0.0
    else:
        p = e.dxf.align_point
        dx = {0: 0.0, 1: -w / 2, 2: -w, 3: 0.0, 4: -w / 2, 5: 0.0}[ha]
        dy = {0: 0.0, 1: desc * em, 2: -h / 2, 3: -h}[2 if ha == 4 else va]
    c, s = math.cos(a), math.sin(a)
    at = lambda u, v: (p.x + (dx + u) * c - (dy + v) * s, p.y + (dx + u) * s + (dy + v) * c, p.z)
    return at(0, 0), [at(0, 0), at(w, 0), at(w, h), at(0, h)]


def tidy_labels(sh: Sheet) -> None:
    """Move plan labels clear of the walls and of each other, using their true sizes: each room's size line set
    under its name; any label running into a wall or another label shifted the shortest way (up to 12") to a
    clear spot, kept inside the outline it labels."""
    from shapely.geometry import Point
    m = _arial_metrics()
    if m is None:
        return
    msp = sh.msp
    walls = unary_union(list(wall_classes().values()))
    texts = [e for e in msp.query("TEXT") if e.dxf.layer not in ("A-ANNO-SCHD", "A-ANNO-NOTE") and e.dxf.text.strip()]
    poly = lambda e: Polygon([q[:2] for q in _text_corners(e, m)[1]]).buffer(0.4)
    # room names and their size lines: the size line's top 1" under the name
    names = [e for e in texts if e.dxf.layer == "A-AREA-IDEN" and " x " not in e.dxf.text]
    for z in [e for e in texts if e.dxf.layer == "A-AREA-IDEN" and " x " in e.dxf.text]:
        q = z.dxf.align_point
        near = [n for n in names if abs(n.dxf.align_point.x - q.x) < 2 and 0 < n.dxf.align_point.y - q.y < 12]
        if near:
            n = min(near, key=lambda n: n.dxf.align_point.y - q.y)
            y = n.dxf.align_point.y - n.dxf.height / 2 - 1.2 - z.dxf.height / 2
            z.set_placement((q.x, y), align=z.get_placement()[0])
    outlines = [Polygon(list(e.get_points("xy"))) for e in msp.query("LWPOLYLINE")
                if e.closed and len(e) == 4 and e.dxf.layer in ("A-EQPM", "P-FIXT", "A-FLOR-CASE")]
    for b in sh.doc.blocks:                                  # fixtures inside blocks: their outlines in place
        pass
    def clashes(e, others):
        p = poly(e)
        return p.intersection(walls).area + sum(p.intersection(o).area for o in others)
    for e in texts:
        others = [poly(o) for o in texts if o is not e]
        if clashes(e, others) < 0.3:
            continue
        p0 = e.dxf.align_point if e.dxf.hasattr("align_point") and (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) \
            else e.dxf.insert
        al = e.get_placement()[0]
        home = [o for o in outlines if o.contains(Point(p0.x, p0.y))]
        home = min(home, key=lambda o: o.area) if home else None
        best, h0 = None, e.dxf.height
        for h in (h0, h0 * 0.85, h0 * 0.7, h0 * 0.6, h0 * 0.5):    # full size if it fits anywhere near, else
            e.dxf.height = h                                         # smaller, down to half
            for r in [0.0] + [x / 2 for x in range(1, 25)]:
                for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r)):
                    e.set_placement((p0.x + dx, p0.y + dy), align=al)
                    if home is not None and not home.buffer(0.5).contains(poly(e)):
                        continue
                    if clashes(e, others) < 0.3:
                        best = (p0.x + dx, p0.y + dy)
                        break
                if best:
                    break
            if best:
                break
        if best is None:
            e.dxf.height = h0
        e.set_placement(best or (p0.x, p0.y), align=al)
        if best is None:
            print(f"   (no clear spot for {e.dxf.text!r})")


def save_dwg(dxf: Path) -> None:
    """Write an AutoCAD 2018 DWG beside a saved DXF with the ODA File Converter, if it is installed (Windows,
    reached from WSL); otherwise say so and carry on."""
    import shutil
    import subprocess
    roots = [Path("/mnt/c/Program Files/ODA"), Path("C:/Program Files/ODA")]
    exe = next((x for r in roots if r.exists() for x in sorted(r.glob("ODAFileConverter*/ODAFileConverter.exe"))), None)
    if exe is None:
        print(f"   (ODA File Converter not found: no DWG for {dxf.name})")
        return
    tmp = dxf.parent / ".dwg-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    win = (lambda p: subprocess.run(["wslpath", "-w", str(p)], capture_output=True, text=True).stdout.strip()) \
        if str(exe).startswith("/mnt/") else str
    subprocess.run([str(exe), win(dxf.parent), win(tmp), "ACAD2018", "DWG", "0", "1", dxf.name],
                   cwd=exe.parent, capture_output=True, timeout=300)
    out = tmp / (dxf.stem + ".dwg")
    if out.exists():
        shutil.move(str(out), dxf.with_suffix(".dwg"))
        print("wrote", dxf.with_suffix(".dwg").name)
    else:
        print(f"   (ODA File Converter made no DWG for {dxf.name})")
    shutil.rmtree(tmp, ignore_errors=True)


ASCII = {"⅛": " 1/8", "¼": " 1/4", "⅜": " 3/8", "½": " 1/2", "⅝": " 5/8", "¾": " 3/4", "⅞": " 7/8", " ↓": "", "↓": ""}


def ascii_ft(s: str) -> str:
    """12'-3¼" -> 12'-3 1/4": the fractions (and arrows) that SHX fonts and older CAD code pages lack."""
    for k, v in ASCII.items():
        s = s.replace(k, v)
    return s


def ascii_text(doc) -> None:
    """Every TEXT / ATTRIB / ATTDEF in plain characters (see ascii_ft)."""
    ents = list(doc.modelspace().query("TEXT INSERT"))
    for b in doc.blocks:
        ents += list(b.query("TEXT ATTDEF"))
    for e in [x for e in ents for x in (e.attribs if e.dxftype() == "INSERT" else [e])]:
        if any(k in e.dxf.text for k in ASCII):
            e.dxf.text = ascii_ft(e.dxf.text)


def _block_sig(blk):
    """A block's drawing as a comparable value (entity types, layers and rounded geometry)."""
    def r(v):
        if hasattr(v, "x"):
            return tuple(round(c, 3) for c in v)
        return round(v, 3) if isinstance(v, float) else v
    out = []
    for e in blk:
        a = {k: r(v) for k, v in e.dxf.all_existing_dxf_attribs().items() if k not in ("handle", "owner")}
        extra = []
        if e.dxftype() == "LWPOLYLINE":
            extra = [tuple(round(c, 3) for c in p) for p in e.get_points()]
        elif e.dxftype() == "HATCH":
            extra = [str([tuple(round(c, 3) for c in v) for v in getattr(p, "vertices", [])]) for p in e.paths]
        out.append((e.dxftype(), tuple(sorted(a.items(), key=lambda kv: kv[0])), tuple(extra)))
    return tuple(out)


SHEET_W, SHEET_H, TB_W = 36.0, 24.0, 3.5      # paper space sheets: 24" x 36", title strip at the right


INTERIOR_LAYERS = ["A-FURN", "A-EQPM", "A-EQPM-IDEN", "A-FLOR-CASE", "A-FLOR-CASE-IDEN", "P-FIXT", "P-FIXT-IDEN",
                   "E-LITE-SWCH", "A-ANNO-DIMS", "A-FLOR-OVHD", "A-AREA-IDEN", "A-DOOR-IDEN", "A-GLAZ-IDEN",
                   "A-WALL-FRAM", "A-ANNO-TEXT", "A-ROOF", "A-ROOF-IDEN"]
NOTES_AT = (LOT_X0 + LOT_W + 70, LOT_D - 10)            # the plan notes and schedules (top left)
SITE_NOTES_AT = (NOTES_AT[0] + 900, NOTES_AT[1])          # the site plan notes, beside them


def paper_sheets(sh: Sheet, plan_ids: set | None = None, site: bool = False) -> None:
    """Plot-ready sheets in paper space, each a viewport at its scale and a title strip: the floor plan (1/4"),
    and with the site layers (`site`) the site plan and the grading and survey (1/8"), then the notes and
    schedules (1/4"). Each viewport freezes the layers that aren't its drawing. They are the CAD background's
    sheets, not the permit set (that is the PDF)."""
    from ezdxf import bbox
    doc, msp = sh.doc, sh.msp
    for name, color, plot in (("A-ANNO-TTLB", 7, 1), ("A-ANNO-VPRT", 8, 0)):
        if name not in doc.layers:
            lay = doc.layers.add(name, color=color)
            lay.dxf.plot = plot
            lay.description = "Title block and sheet border" if plot else "Viewports (not plotted)"
    side = [e for e in msp if e.dxf.layer in ("A-ANNO-NOTE", "A-ANNO-SCHD", "L-ANNO-NOTE") and e.dxftype() != "INSERT"
            and not (e.dxftype() == "TEXT" and e.dxf.text.startswith("REV "))]
    sid = {id(e) for e in side}
    box_of = lambda ext: (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)   # noqa: E731
    notes = box_of(bbox.extents(side))
    plan = box_of(bbox.extents([e for e in msp if id(e) not in sid and (plan_ids is None or id(e) in plan_ids)]))
    present = {lay.dxf.name for lay in doc.layers}
    site_layers = [n for n in present if n.startswith(("L-SITE-", "L-PLNT-", "L-ANNO-", "C-TOPO", "V-"))
                   and n not in ("L-SITE-STEP", "L-SITE-FENC")] + ["L-PLNT", "C-UTIL-POC", "C-STRM-DSPT"]
    lot = (LOT_X0 - 60, EDGE_OF_PAVEMENT - 60, LOT_X0 + LOT_W + 60, LOT_D + 40)
    sheets = [("FLOOR PLAN", plan, 48, site_layers if site else [])]
    if site:
        topo = [n for n in present if n.startswith(("C-TOPO-MAJR-N", "C-TOPO-MINR-N", "V-"))]   # existing contours shown
        surfaces = [n for n in present if n.startswith(("L-SITE-PAVR", "L-SITE-CONC", "L-SITE-DG", "L-SITE-GRVL",
                                                         "L-SITE-SWAL", "L-PLNT-", "L-SITE-PATT", "L-ANNO-TEXT"))]
        side_notes = ["A-ANNO-NOTE", "A-ANNO-SCHD"]                    # plan notes and schedules, just past the lot
        sheets += [("SITE PLAN", lot, 96, [n for n in INTERIOR_LAYERS if n not in ("A-ROOF", "A-ROOF-IDEN")] + topo
                    + side_notes),
                   ("GRADING AND SURVEY (REFERENCE)", lot, 96, INTERIOR_LAYERS + surfaces + side_notes)]
    sheets.append(("NOTES AND SCHEDULES", notes, 48, [n for n in site_layers if n != "L-ANNO-NOTE"] if site else []))
    old = [lay.name for lay in doc.layouts if lay.name != "Model"]
    views = {}
    for i, (title, (x0, y0, x1, y1), k, frozen) in enumerate(sheets, 1):
        views[title] = ((x0, y0, x1, y1), sorted(set(frozen) & present))
        ps = doc.layouts.new(title)
        ps.page_setup(size=(SHEET_W, SHEET_H), margins=(0, 0, 0, 0), units="inch")
        att = {"layer": "A-ANNO-TTLB"}
        b = 0.5
        ps.add_lwpolyline([(b, b), (SHEET_W - b, b), (SHEET_W - b, SHEET_H - b), (b, SHEET_H - b)], close=True,
                          dxfattribs={**att, "lineweight": 50})
        tx = SHEET_W - b - TB_W
        ps.add_line((tx, b), (tx, SHEET_H - b), dxfattribs={**att, "lineweight": 35})
        scale = {48: "1/4\" = 1'-0\"", 96: "1/8\" = 1'-0\""}[k]
        lines = [("ACOSTA RESIDENCE", 0.22), ("220 LAUREL DR, ALTADENA, CA 91001", 0.12), ("APN 5832-003-027", 0.12),
                 ("", 0.12), (title, 0.14), (f"SCALE: {scale}", 0.12), (f"REV {PLAN_REV}", 0.12), ("", 0.12),
                 ("PREPARED BY RICHARD ACOSTA", 0.10), ("BACKGROUND DRAWING FOR THE", 0.10),
                 ("ENGINEERS. BUILD ONLY FROM THE", 0.10), ("STAMPED PERMIT SET.", 0.10), ("", 0.10),
                 ("\u00a9 2026 RICHARD ACOSTA.", 0.09), ("ALL RIGHTS RESERVED.", 0.09)]
        y = SHEET_H - b - 0.5
        for s, h in lines:
            if s:
                tt = ps.add_text(s, height=h, dxfattribs={**att, "style": "ARIAL"})
                tt.set_placement((tx + 0.2, y), align=TextEntityAlignment.LEFT)
            y -= h * 1.9
        tt = ps.add_text(f"SHEET {i} OF {len(sheets)}", height=0.2, dxfattribs={**att, "style": "ARIAL"})
        tt.set_placement((tx + 0.2, b + 0.4), align=TextEntityAlignment.LEFT)
        aw, ah = tx - b - 0.5, SHEET_H - 2 * b - 0.5                   # the drawing area
        w, h = (x1 - x0) / k + 0.5, (y1 - y0) / k + 0.5
        assert w <= aw and h <= ah, f"{title}: {w:.1f}\" x {h:.1f}\" does not fit at {scale}"
        vp = ps.add_viewport(center=(b + 0.25 + aw / 2, b + 0.25 + ah / 2), size=(w, h),
                             view_center_point=((x0 + x1) / 2, (y0 + y1) / 2), view_height=h * k,
                             dxfattribs={"layer": "A-ANNO-VPRT"})
        vp.dxf.flags = vp.dxf.flags | 16384                            # display locked at the scale
        if frozen:
            vp.frozen_layers = sorted(set(frozen) & present)
    for name in old:                        # the empty default layout
        doc.layouts.delete(name)
    return views


def _centre(e):
    from ezdxf import bbox
    c = bbox.extents([e]).center
    return c.x, c.y


def cad_export(sh: Sheet, blocks: bool = True, dims: bool = True) -> None:
    """Make the built drawing a clean CAD deliverable (run on the saved file only, never inside build(), which
    the permit, zoning and 3D scripts read): imperial architectural units and linetype scale; discipline layers
    with plot weights (casework, plumbing fixtures, posts, site walls and switches off the wall, furniture and
    equipment layers); one Arial text style and a minimum text height; exact, unforced dimensions; and, for the
    floor plan file (`dims`), the A-2 dimension strings, the face-of-stud line, the required yards, the roof
    and ceiling lines above, and doors / windows / fixtures as blocks carrying their schedule tags."""
    from ezdxf import bbox
    doc, msp = sh.doc, sh.msp
    hd = doc.header
    hd["$MEASUREMENT"] = 0                  # imperial (acad.lin / acad.pat)
    hd["$LUNITS"], hd["$LUPREC"] = 4, 4     # architectural, to 1/16"
    hd["$LTSCALE"], hd["$PSLTSCALE"] = 24.0, 1   # dashes read at 1/4" = 1'-0"
    hd["$LWDISPLAY"] = 1
    for name, (color, lw, lt, desc) in CAD_LAYERS.items():
        lay = doc.layers.get(name) if name in doc.layers else doc.layers.add(name)
        lay.dxf.color, lay.dxf.lineweight, lay.description = color, lw, desc
        if lt:
            lay.dxf.linetype = lt
    st = doc.styles.add("ARIAL", font="arial.ttf")
    doc.styles.get("Standard").dxf.font = "arial.ttf"

    # ---- discipline layers ---------------------------------------------------------------
    house = box(E, N, W, S)
    loose = {id(e) for e in sh.movable}
    for e in list(msp):
        lay, kind = e.dxf.layer, e.dxftype()
        if kind == "TEXT" and e.dxf.text.strip() == "S":
            e.dxf.layer = "E-LITE-SWCH"
        elif lay == "A-FURN" and id(e) not in loose:
            e.dxf.layer = "A-FLOR-CASE"
        elif lay in ("A-WALL", "A-WALL-PATT"):
            if kind == "HATCH":
                xs, ys = zip(*((v[0], v[1]) for v in e.paths[0].vertices))
            else:
                xs, ys = zip(*((p[0], p[1]) for p in e.get_points()))
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if kind != "HATCH" and abs(w - 6) < 1e-6 and abs(h - 6) < 1e-6:
                e.dxf.layer = "S-COLS"
            elif not house.buffer(1).contains(box(min(xs), min(ys), max(xs), max(ys))):
                e.dxf.layer = "L-WALL"
                if kind == "HATCH":         # site walls: a diagonal hatch, so they don't read as house walls
                    e.set_pattern_fill("ANSI31", scale=6.0)
                    e.dxf.color = 256

    for e in list(msp.query("TEXT")):       # the laundry counter's label: the sink in it says enough
        if e.dxf.text == "COUNTER":
            msp.delete_entity(e)

    # ---- house walls by kind: exterior, interior, plumbing (each with its fill) -------------
    for e in list(msp):
        if e.dxf.layer in ("A-WALL", "A-WALL-PATT"):
            msp.delete_entity(e)
    for lay, geo in wall_classes().items():
        for poly in getattr(geo, "geoms", [geo]):
            if poly.area < 0.5:
                continue
            h = msp.add_hatch(color=8, dxfattribs={"layer": "A-WALL-PATT"})
            h.paths.add_polyline_path(list(poly.exterior.coords), is_closed=True)
            for ring in poly.interiors:
                h.paths.add_polyline_path(list(ring.coords), is_closed=True)
            for ring in [poly.exterior, *poly.interiors]:
                msp.add_lwpolyline(list(ring.coords)[:-1], close=True, dxfattribs={"layer": lay})

    # ---- text: one style, small labels up to MIN_TEXT where they fit ---------------------
    outlines = []                           # equipment outlines, for fitting their labels
    for e in msp.query("LWPOLYLINE CIRCLE"):
        if e.dxf.layer != "A-EQPM":
            continue
        if e.dxftype() == "CIRCLE":
            (cx, cy, _), r = e.dxf.center, e.dxf.radius
            outlines.append((e, cx - r, cy - r, cx + r, cy + r))
        elif e.closed and len(e) == 4:
            xs, ys = zip(*((p[0], p[1]) for p in e.get_points()))
            outlines.append((e, min(xs), min(ys), max(xs), max(ys)))

    def tbox(e, h):                         # approximate extents of a TEXT at height h
        q, n = e.get_placement()[1], 0.75 * h * max(len(e.dxf.text), 1) + 1.0   # wide caps, 1/2" clear each end
        w, v = (h + 1.0, n) if round(e.dxf.rotation) % 180 == 90 else (n, h + 1.0)
        left = e.get_placement()[0] in (TextEntityAlignment.LEFT, TextEntityAlignment.MIDDLE_LEFT)
        x0 = q.x if left else q.x - w / 2
        return x0, q.y - v / 2, x0 + w, q.y + v / 2

    texts = list(msp.query("TEXT"))
    orig = {id(e): e.dxf.height for e in texts}
    for e in texts:                         # as far as their outline allows...
        e.dxf.style = st.dxf.name
        h = e.dxf.height
        if h >= MIN_TEXT:
            continue
        q = e.get_placement()[1]
        hits = [r for r in outlines if r[1] <= q.x <= r[3] and r[2] <= q.y <= r[4]]
        new = MIN_TEXT
        if hits:
            r = min(hits, key=lambda r: (r[3] - r[1]) * (r[4] - r[2]))
            along, across = (r[4] - r[2], r[3] - r[1]) if round(e.dxf.rotation) % 180 == 90 else \
                            (r[3] - r[1], r[4] - r[2])
            new = min(MIN_TEXT, (along - 2.0) / (0.6 * max(len(e.dxf.text), 1)), 0.8 * across)
        e.dxf.height = max(h, new)
    for e in texts:                         # ...and only where they stay clear of every other label
        if e.dxf.height == orig[id(e)]:
            continue
        x0, y0, x1, y1 = tbox(e, e.dxf.height)
        for o in texts:
            if o is e:
                continue
            a0, b0, a1, b1 = tbox(o, o.dxf.height)
            if x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1:
                e.dxf.height = orig[id(e)]
                break

    # ---- dimensions: measured values (no forced text), architectural style ---------------
    ds = doc.dimstyles.new("ARCH")          # 3/32" text, 1/16" ticks, text above the line, at 1/4" = 1'-0"
    for k, v in dict(dimtxt=4.5, dimtsz=3.0, dimasz=3.0, dimexo=1.5, dimexe=3.0, dimgap=1.5, dimtad=1,
                     dimtih=0, dimtoh=0, dimtxsty="ARIAL", dimclrd=0, dimclre=0, dimclrt=0, dimlunit=4,
                     dimdec=4, dimzin=3).items():
        ds.dxf.set(k, v)

    def add_dim(base, p1, p2, ang):
        meas = abs(p2[1] - p1[1]) if ang == 90 else abs(p2[0] - p1[0])
        assert _on_grid(meas, 1 / 16), f"dimension off the 1/16\" grid: {meas} at {p1}"
        d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=ang, dimstyle="ARCH", text=ascii_ft(ftin(meas)),
                               dxfattribs={"layer": "A-ANNO-DIMS"})
        d.render()
        d.dimension.dxf.text = ""           # drawn with the measured value; CAD keeps it live when edited

    for d in list(msp.query("DIMENSION")):  # the site dimensions, redrawn in ARCH; the lot-depth string moved
        ang, base = round(d.dxf.get("angle", 0)), d.dxf.defpoint   # out past the house's
        if dims and ang == 90:
            base = (W + 105, base[1])
        p1, p2, blk = d.dxf.defpoint2, d.dxf.defpoint3, d.dxf.get("geometry")
        msp.delete_entity(d)
        if blk and blk in doc.blocks:
            doc.blocks.delete_block(blk, safe=False)
        add_dim((base[0], base[1]), (p1.x, p1.y), (p2.x, p2.y), ang)
    if dims:
        for pts, at, horiz, face_ in plan_dim_strings(first=42.0, step=24.0):
            pts = sorted(set(round(p, 4) for p in pts))
            for a, b in zip(pts, pts[1:]):
                if b - a < 1.0:
                    continue
                p1, p2, base = ((a, face_), (b, face_), (a, at)) if horiz else ((face_, a), (face_, b), (at, a))
                add_dim(base, p1, p2, 0 if horiz else 90)

    def note(s, x, y, h, layer, rot=0.0, align=TextEntityAlignment.MIDDLE_CENTER):
        t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer, "style": "ARIAL"})
        t.set_placement((x, y), align=align)

    if dims:
        for e in msp.query("TEXT"):
            if e.dxf.text == "ENTRY COURT":
                e.set_placement((e.get_placement()[1].x, N - 51.0), align=TextEntityAlignment.MIDDLE_CENTER)
        # ---- exterior face of stud (the finished face is the one fixed to the setbacks) ---
        foot = box(E, N, W, S).difference(box(E - 1, N - 1, PORCH_X, PORCH_Y))
        msp.add_lwpolyline(list(foot.buffer(-STUD_FACE, join_style=2).exterior.coords)[:-1], close=True,
                           dxfattribs={"layer": "A-WALL-FRAM"})
        # ---- required yards -----------------------------------------------------------
        sx0, sx1, sy0, sy1 = LOT_X0 + SIDE_YARD, LOT_X0 + LOT_W - SIDE_YARD, FRONT_YARD, LOT_D - REAR_YARD
        msp.add_lwpolyline([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1)], close=True,
                           dxfattribs={"layer": "C-PROP-SBCK"})
        note(f"FRONT YARD {ftin(FRONT_YARD)}", (E + PORCH_X) / 2 + 420, sy0 - 5, 3.0, "C-PROP-SBCK")
        note(f"REAR YARD {ftin(REAR_YARD)} (20% OF LOT DEPTH)", (E + W) / 2 + 250, sy1 + 5, 3.0, "C-PROP-SBCK")
        note(f"SIDE YARD {ftin(SIDE_YARD)} (10% OF LOT WIDTH)", sx1 + 5, (N + S) / 2 + 120, 3.0, "C-PROP-SBCK", rot=90)
        note(f"SIDE YARD {ftin(SIDE_YARD)}", sx0 - 5, S + 60, 3.0, "C-PROP-SBCK", rot=90)
        # ---- roof and ceiling above ---------------------------------------------------
        import exterior as X
        x0, x1, y0, y1 = E - X.EAVE, W + X.EAVE, N - X.EAVE, S + X.EAVE_REAR
        wx, ry = X.WING_X, X.RIDGE_Y
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "A-ROOF"})
        msp.add_line((wx, y0), (wx, y1), dxfattribs={"layer": "A-ROOF"})
        msp.add_line((wx, ry), (x1, ry), dxfattribs={"layer": "A-ROOF", "linetype": "CENTER"})
        note("SHED / GABLE BREAK (SHED WALL ABOVE THE GABLE)", wx - 5, N + 70, 3.0, "A-ROOF-IDEN", rot=90)
        note("ROOF EDGE ABOVE", E + 195, y1 + 4, 2.5, "A-ROOF-IDEN")

        def slope(x, ya, yb):                # arrow pointing down the slope
            msp.add_line((x, ya), (x, yb), dxfattribs={"layer": "A-ROOF-IDEN"})
            s = 1 if yb > ya else -1
            msp.add_solid([(x, yb), (x - 4, yb - s * 12), (x + 4, yb - s * 12)], dxfattribs={"layer": "A-ROOF-IDEN"})
            note("2:12 DN", x + 5, (ya + yb) / 2, 4.0, "A-ROOF-IDEN", rot=90)
        slope(E + 60, N + 60, S - 60)                                  # shed: high at the street, down to the rear
        slope(W - 40, ry - 12, N + 30)                                 # gable: down each way from the ridge
        slope(W - 40, ry + 12, S - 30)
        vx = wall_info("lounge|gym")[1]                                # vaulted great room | flat ceilings
        msp.add_line((vx, N_IN), (vx, S_IN), dxfattribs={"layer": "A-CLNG"})
        under = X.shed_vault_under(2 / 12)                             # the vault: the underside of the roof framing
        lo, hi = (ftin(round(under(y))) for y in (S_IN, N_IN))
        lx = (face("foyer wall", +1) + vx) / 2
        note("VAULTED CEILING, FOLLOWS THE ROOF AT 2:12:", lx, KITCHEN_ROW - 47, 3.0, "A-CLNG")
        note(f"ABOUT {lo} AT THE REAR WALL TO {hi} AT THE STREET WALL", lx, KITCHEN_ROW - 53, 3.0, "A-CLNG")
        fx1 = face("foyer wall", -1)
        msp.add_lwpolyline([(E_IN, PORCH_Y + EXT), (fx1, PORCH_Y + EXT), (fx1, FOYER_WALL_END),
                            (E_IN, FOYER_WALL_END)], close=True, dxfattribs={"layer": "A-CLNG"})
        note("FLAT 9'-0\" CLG, STORAGE ABOVE", (E_IN + fx1) / 2, FOYER_WALL_END - 8, 3.0, "A-CLNG")

    if dims:                                # the plan file: no cabinetry detail (upper cabinets and their labels,
        from shapely.geometry import Point  # appliance garage, end panels, trash, niche); base cabinets stay
        rects = [(e, Polygon(list(e.get_points("xy")))) for e in msp.query("LWPOLYLINE")
                 if e.closed and len(e) == 4 and e.dxf.layer in ("A-FURN", "A-EQPM")]
        for e in list(msp.query("TEXT")):
            s = e.dxf.text.strip()
            if s in CABINET_DETAIL or s.endswith("CAB. ABOVE") or s == "CAB. ABOVE FRIDGE":
                if "ABOVE" in s:            # the upper cabinet's outline with it
                    q = e.dxf.align_point if e.dxf.hasattr("align_point") else e.dxf.insert
                    hits = [r for r in rects if r[1].contains(Point(q.x, q.y))]
                    if hits:
                        r = min(hits, key=lambda r: r[1].area)
                        rects.remove(r)
                        msp.delete_entity(r[0])
                msp.delete_entity(e)
    if dims:                                # the plan file: labels at least MIN_TEXT, then clear of walls and
        for e in msp.query("TEXT"):         # each other while the fixture labels are still loose
            e.dxf.height = max(e.dxf.height, MIN_TEXT)
        ascii_text(doc)
        tidy_labels(sh)

    # ---- fixtures, casework and equipment: layers (and blocks) --------------------------
    groups = [g for g in sh.groups if g[4] is not None]                # openings
    fixtures = [g for g in sh.groups if g[4] is None]                  # the bath fixtures drawn as one
    taken = {id(e) for g in sh.groups for e in g[3]}
    rects = []
    for e in msp.query("LWPOLYLINE CIRCLE"):
        if e.dxf.layer != "A-EQPM" or id(e) in taken:
            continue
        if e.dxftype() == "CIRCLE":
            (cx, cy, _), r = e.dxf.center, e.dxf.radius
            rects.append((e, cx - r, cy - r, cx + r, cy + r))
        elif e.closed and len(e) == 4:
            xs, ys = zip(*((p[0], p[1]) for p in e.get_points()))
            if max(max(xs) - min(xs), max(ys) - min(ys)) <= 80:
                rects.append((e, min(xs), min(ys), max(xs), max(ys)))
    owned = {}
    for tx in msp.query("TEXT"):
        if id(tx) in taken or tx.dxf.layer not in ("A-ANNO-TEXT", "A-EQPM") or len(tx.dxf.text.strip()) < 2:
            continue
        q = tx.get_placement()[1]
        hits = [r for r in rects if r[1] <= q.x <= r[3] and r[2] <= q.y <= r[4]]
        if hits:
            r = min(hits, key=lambda r: (r[3] - r[1]) * (r[4] - r[2]))
            owned.setdefault(id(r[0]), (r, []))[1].append(tx)
    for r, txs in owned.values():
        label = "_".join(txs[0].dxf.text.replace(".", "").split()[:3])
        fixtures.append((f"A-EQPM-{label}", "A-EQPM", ((r[1] + r[3]) / 2, (r[2] + r[4]) / 2), [r[0]] + txs, None))
    taken |= {id(e) for g in fixtures for e in g[3]}
    for stem, _, base, ents, _ in fixtures:
        word = stem[len("A-EQPM-"):].split("_")[0]
        layer = "P-FIXT" if word in PLUMBING else "A-FLOR-CASE" if word in CASEWORK else "A-EQPM"
        for e in ents:
            e.dxf.layer = f"{layer}-IDEN" if e.dxftype() == "TEXT" else layer
        groups.append((layer + stem[len("A-EQPM"):], layer, base, ents, None))
    for e in msp.query("LWPOLYLINE"):       # unlabelled equipment outlines: counters, shelves, panels
        if e.dxf.layer == "A-EQPM" and id(e) not in taken and e.closed:
            e.dxf.layer = "A-FLOR-CASE"
    for e in msp.query("TEXT"):             # fixture labels left loose
        if e.dxf.layer == "A-EQPM":
            e.dxf.layer = "A-EQPM-IDEN"

    if blocks:
        dmarks, wmarks, used, defs = door_marks(), window_marks(), {}, {}
        busy = [tbox(e, e.dxf.height) for e in msp.query("TEXT")]     # labels the tags must stay clear of

        def clear(x, y, r=8.5):
            return not any(x - r < b[2] and b[0] < x + r and y - r < b[3] and b[1] < y + r for b in busy)
        for stem, layer, (bx, by), ents, o in groups:
            if not ents:
                continue
            stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in stem.upper())
            used[stem] = used.get(stem, 0) + 1
            blk = doc.blocks.new(f"_NEW-{stem}-{used[stem]}", base_point=(0, 0))
            for e in ents:
                msp.move_to_layout(e, blk)
                e.translate(-bx, -by, 0)
            values = {}
            if o is not None:               # the schedule tag, on the side the door doesn't swing to / outside
                key, win = (o[0], o[1], o[2]), o[3] == "window"
                axis, _, t = wall_info(o[0])
                if o[0] in EXT_WALLS:
                    d = -EXT_WALLS[o[0]][2]
                else:
                    d = -(o[5] if len(o) > 5 else 1)
                off, half = d * (t / 2 + (13.0 if win else 12.0)), (o[2] - o[1]) / 2
                cands = [(0.0, off)] + ([] if win else [(0.0, -off)]) \
                    + [(s * k, off) for k in (half - 9, half + 12, half + 26) for s in (1, -1)]
                cands = [c if axis == "x" else (c[1], c[0]) for c in cands]
                tx, ty = next((c for c in cands if clear(bx + c[0], by + c[1])), cands[0])
                busy.append((bx + tx - 8, by + ty - 8, bx + tx + 8, by + ty + 8))
                iden = layer + "-IDEN"
                if win:
                    mark, w, h, sill, head = wmarks[key]
                    values = {"MARK": mark, "WIDTH": ftin(w), "HEIGHT": ftin(h), "SILL": ftin(sill),
                              "HEAD": ftin(head), "TYPE": "WINDOW"}
                    blk.add_lwpolyline([(tx + 8 * math.cos(math.radians(a)), ty + 8 * math.sin(math.radians(a)))
                                        for a in range(0, 360, 60)], close=True, dxfattribs={"layer": iden})
                else:
                    mark, w, h, typ = dmarks[key]
                    values = {"MARK": mark, "WIDTH": ftin(w), "HEIGHT": ftin(h), "SILL": ftin(0),
                              "HEAD": ftin(h), "TYPE": typ}
                    blk.add_circle((tx, ty), 7.0, dxfattribs={"layer": iden})
                for tag in values:
                    ad = blk.add_attdef(tag, height=5.0 if tag == "MARK" else 2.0,
                                        dxfattribs={"layer": iden, "style": "ARIAL"})
                    ad.set_placement((tx, ty), align=TextEntityAlignment.MIDDLE_CENTER)
                    ad.is_invisible = tag != "MARK"
            sig = _block_sig(blk)                # one definition per distinct drawing: reuse a match
            name = defs.get((stem, sig))
            if name is None:
                n = sum(1 for k in defs if k[0] == stem)
                name = stem if n == 0 else f"{stem}-{n + 1}"
                defs[(stem, sig)] = name
                doc.blocks.rename_block(blk.name, name)
            else:
                doc.blocks.delete_block(blk.name, safe=False)
            ref = msp.add_blockref(name, (bx, by), dxfattribs={"layer": layer})
            if values:
                ref.add_auto_attribs(values)

    if blocks and dims:                     # the clerestory over the lounge window: above the cut, so dashed
        import exterior as X
        lx0, lx1 = X.CLERESTORY_X
        sill, cx = round(X.CLERESTORY_SILL * 4) / 4, (lx0 + lx1) / 2   # to 1/4", as A-2's schedule gives it
        blk = doc.blocks.new(f"A-GLAZ-CLERESTORY-{round(lx1 - lx0)}IN-01", base_point=(0, 0))
        hw = (lx1 - lx0) / 2
        blk.add_lwpolyline([(-hw, 0), (hw, 0), (hw, EXT), (-hw, EXT)], close=True,
                           dxfattribs={"layer": "A-GLAZ", "linetype": "DASHED"})
        for k in range(1, X.CLERESTORY_UNITS):
            ux = -hw + k * X.CLERESTORY_UNIT
            blk.add_line((ux, 0), (ux, EXT), dxfattribs={"layer": "A-GLAZ", "linetype": "DASHED"})
        tx, ty = hw - 14, -13.0
        blk.add_lwpolyline([(tx + 8 * math.cos(math.radians(a)), ty + 8 * math.sin(math.radians(a)))
                            for a in range(0, 360, 60)], close=True, dxfattribs={"layer": "A-GLAZ-IDEN"})
        mark = chr(ord(max(m[0] for m in window_marks().values())) + 1)
        values = {"MARK": mark, "WIDTH": ftin(lx1 - lx0), "HEIGHT": ftin(36.0), "SILL": ftin(sill),
                  "HEAD": ftin(sill + 36.0), "TYPE": "CLERESTORY"}
        for tag in values:
            ad = blk.add_attdef(tag, height=5.0 if tag == "MARK" else 2.0,
                                dxfattribs={"layer": "A-GLAZ-IDEN", "style": "ARIAL"})
            ad.set_placement((tx, ty), align=TextEntityAlignment.MIDDLE_CENTER)
            ad.is_invisible = tag != "MARK"
        msp.add_blockref(blk.name, (cx, N), dxfattribs={"layer": "A-GLAZ"}).add_auto_attribs(values)
        note("CLERESTORY ABOVE", lx0 + 30, N - 6, 2.5, "A-GLAZ-IDEN")
    note(f"REV {PLAN_REV}", LOT_W / 2, LOT_D + 44, 7.0, "A-ANNO-NOTE")
    for e in [e for e in msp] + [e for b in doc.blocks for e in b]:     # standard layer names
        if e.dxf.layer in STD_LAYERS:
            e.dxf.layer = STD_LAYERS[e.dxf.layer]
    for name in STD_LAYERS:
        if name in doc.layers:
            doc.layers.remove(name)
    for name in [s.dxf.name for s in doc.dimstyles if s.dxf.name not in ("Standard", "ARCH")]:
        doc.dimstyles.remove(name)
    for name in [s.dxf.name for s in doc.styles if s.dxf.name and s.dxf.name not in ("Standard", "ARCH", "ARIAL")]:
        doc.styles.remove(name)
    for name in [l.dxf.name for l in doc.layers if l.dxf.name in CAD_LAYERS     # no empty layers in the file
                 and not msp.query(f'*[layer=="{l.dxf.name}"]')
                 and not any(e.dxf.layer == l.dxf.name for b in doc.blocks for e in b)]:
        doc.layers.remove(name)
    hd["$DIMSTYLE"], hd["$TEXTSTYLE"], hd["$CLAYER"] = "ARCH", "ARIAL", "0"
    ext = bbox.extents(msp)
    hd["$EXTMIN"], hd["$EXTMAX"] = ext.extmin, ext.extmax


PLAN_NOTES = [
    "PLAN NOTES",
    "1. REV {rev}. PREPARED BY RICHARD ACOSTA. BASE PLAN: A BACKGROUND FOR THE ENGINEERS' DRAWINGS. BUILD ONLY FROM THE STAMPED PERMIT SET.",
    "2. UNITS: INCHES. WALLS AND OPENINGS ARE ON A 1/8\" GRID; DIMENSIONS ARE MEASURED VALUES (NOT FORCED).",
    "3. DIMENSIONS RUN TO THE OUTSIDE FINISHED (STUCCO) FACE OF EXTERIOR WALLS, THE CENTRELINE OF INTERIOR WALLS,",
    "   AND THE NOMINAL EDGES OF OPENINGS. ROOM SIZES ARE CLEAR, FINISH FACE TO FINISH FACE.",
    "4. EXTERIOR WALLS (A-WALL-EXTR) ARE DRAWN 8\" NOMINAL (ACTUAL ABOUT 7 3/8\": 1/2\" GYP, 2x6, 1/2\" SHEATHING, 7/8\" STUCCO). THE OUTSIDE",
    "   FINISHED FACE IS FIXED: IT CLEARS THE REQUIRED YARDS BY ONLY 2 3/8\" TO 3 1/4\". FACE OF STUD IS 1 3/8\" INSIDE IT",
    "   (LAYER A-WALL-FRAM). SLAB EDGE AND FOUNDATION PER STRUCTURAL.",
    "5. INTERIOR WALLS: 4 1/2\" = 2x4 + 1/2\" GYP EACH SIDE (A-WALL-INTR); 6 1/2\" = 2x6 PLUMBING WALLS (A-WALL-PLMB).",
    "6. DOORS AND WINDOWS ARE NOMINAL UNIT SIZES, NOT ROUGH OPENINGS (ROUGH OPENINGS PER THE MANUFACTURER). TAGS REFER TO THE",
    "   DOOR AND WINDOW SCHEDULES BELOW (THE SAME AS SHEET A-2); EACH BLOCK CARRIES MARK, WIDTH, HEIGHT, SILL, HEAD AND TYPE.",
    "7. HEIGHTS: FINISHED FLOOR 0'-0\" (ELEVATION PER CIVIL); FLAT CEILINGS 9'-0\" (BEDROOM WING, HALL, BATHS, PANTRY, LAUNDRY,",
    "   FOYER); THE LOUNGE, DINING AND KITCHEN ARE VAULTED UNDER THE ROOF (HEIGHTS ON THE CEILING LINE, LAYER A-FLOR-OVHD);",
    "   TOP PLATE 11'-0\"; DOOR AND WINDOW HEADS 8'-0\" UNLESS THE BLOCK'S HEAD ATTRIBUTE SAYS OTHERWISE.",
    "8. ROOF ABOVE (LAYER A-ROOF): 2:12. A SHED EAST OF THE BREAK LINE, HIGH AT THE STREET; A GABLE WEST OF IT.",
    "   EAVES 2'-6\", REAR 2'-0\". ROOF FRAMING PER STRUCTURAL.",
    "9. SITE: SURFACES, SITE WALLS, STEPS, FENCES, TREES AND TARGET ELEVATIONS AS SHEET L-1 (LAYERS L-*; SEE THE SITE PLAN NOTES);",
    "   THE OWNER'S PROPOSED GRADING AND THE EXISTING GRADE (C-TOPO-*) AND THE SURVEY (V-SURV-*) FOR REFERENCE. GRADING AND",
    "   DRAINAGE PER CIVIL. PLAN NORTH (THE STREET) IS AT THE BOTTOM; TRUE NORTH PER THE ARROW.",
]


SCHEDULES = RENDERS / "permit" / "schedules.json"       # A-2's door and window schedule rows (permit_set.py)


def schedule_tables(sh: Sheet, x: float, y: float) -> None:
    """A-2's door and window schedules as tables in the drawing, so the tags on the plan resolve in the file."""
    import json
    data = json.loads(SCHEDULES.read_text(encoding="utf-8"))
    marks = {m[0]: m for m in door_marks().values()}
    for r in data["doors"]:                 # the tags on the plan and the rows must be the same schedule
        m = marks.get(r[0])
        assert m and r[2] == f"{ftin(m[1])} x {ftin(m[2])}", f"door {r[0]}: schedules.json is stale, run permit_set.py"
    wm = {m[0]: m for m in window_marks().values()}
    for r in data["windows"][:len(wm)]:
        m = wm.get(r[0])
        assert m and r[3] == f"{ftin(m[1])} x {ftin(m[2])}", f"window {r[0]}: schedules.json is stale, run permit_set.py"
    lay, h, rh, msp = "A-ANNO-SCHD", 4.0, 10.0, sh.msp
    if lay not in sh.doc.layers:
        sh.doc.layers.add(lay, color=7, lineweight=18).description = "Door and window schedules"

    def table(title, cols, widths, rows, y):
        xs = [x + sum(widths[:i]) for i in range(len(widths) + 1)]
        t = msp.add_text(title, height=6.0, dxfattribs={"layer": lay, "style": "ARIAL"})
        t.set_placement((x, y + 6), align=TextEntityAlignment.LEFT)
        for k, row in enumerate([cols] + [list(r) for r in rows]):
            yy = y - rh * (k + 1)
            for cx, cell in zip(xs, row):
                c = msp.add_text(" ".join(str(cell).split()).replace("(note ", "(A-2 note "), height=h, dxfattribs={"layer": lay, "style": "ARIAL"})
                c.set_placement((cx + 3, yy + rh / 2), align=TextEntityAlignment.MIDDLE_LEFT)
        y1 = y - rh * (len(rows) + 1)
        for k in range(len(rows) + 2):
            msp.add_line((xs[0], y - rh * k), (xs[-1], y - rh * k), dxfattribs={"layer": lay})
        for cx in xs:
            msp.add_line((cx, y), (cx, y1), dxfattribs={"layer": lay})
        return y1

    y = table("DOOR SCHEDULE (AS SHEET A-2)", ("TAG", "LOCATION", "SIZE (W x H)", "TYPE", "NOTES"),
              (22, 150, 62, 90, 520), data["doors"], y)
    table("WINDOW SCHEDULE (AS SHEET A-2)", ("TAG", "QTY", "LOCATION", "SIZE (W x H)", "SILL", "OPERATION", "NOTES"),
          (22, 22, 150, 62, 40, 130, 418), data["windows"], y - 30)


def plan_file(sh: Sheet) -> None:
    """The plan file's floor-plan steps, after the README renders: build()'s own site drawing taken off (the
    file's site layers come from L-1, cad_site.py), all but the carport's stalls and the courtyard gate's swing,
    and the plan notes and schedules added."""
    from ezdxf import bbox
    msp = sh.msp
    carport = box(*CARPORT_ROOF).buffer(1)
    inside = unary_union([carport, box(PORCH_OUT[0], PORCH_OUT[1], PORCH_X, PORCH_Y), box(*ENTRY_COURT).buffer(12),
                          box(E, N, W, S).buffer(1)])
    stay = ("TRUE N", "PLAN NORTH", "ACOSTA RESIDENCE", "Walls:", "©")
    from shapely.geometry import Point
    for e in list(msp):
        lay, kind = e.dxf.layer, e.dxftype()
        if lay in ("L-PLNT", "L-WALL"):
            gone = True
        elif lay == "L-SITE-FENC":
            gone = kind != "ARC"                        # the courtyard gate's swing
        elif lay == "L-SITE":
            gone = not carport.contains(Point(*_centre(e)))
        elif kind == "TEXT" and lay in ("A-ANNO-TEXT", "A-AREA-IDEN"):
            q = e.get_placement()[1]
            gone = (not inside.contains(Point(q.x, q.y)) and not e.dxf.text.startswith(stay)) \
                or e.dxf.text.startswith(("LAWN", "6' FENCE", "14'-0\" GATE"))
        elif kind == "LINE" and lay == "A-ANNO-TEXT":
            gone = (e.dxf.start.y + e.dxf.end.y) / 2 > S        # the steps' arrow
        else:
            gone = False
        if gone:
            msp.delete_entity(e)
    for e in msp.query("TEXT"):
        if e.dxf.text.startswith("ACOSTA RESIDENCE"):
            e.dxf.text = "ACOSTA RESIDENCE - 220 LAUREL DR - FLOOR PLAN AND SITE"
    for e in msp.query("TEXT"):             # every label at least MIN_TEXT high (they fit at this size)
        if e.dxf.height < MIN_TEXT:
            e.dxf.height = MIN_TEXT
    x, y = NOTES_AT
    for i, s in enumerate(PLAN_NOTES):
        t = msp.add_text(s.format(rev=PLAN_REV), height=6.0 if i == 0 else 5.0,
                         dxfattribs={"layer": "A-ANNO-NOTE", "style": "ARIAL"})
        t.set_placement((x, y - 11 * i), align=TextEntityAlignment.LEFT)
    schedule_tables(sh, x, y - 11 * len(PLAN_NOTES) - 30)
    for name in [l.dxf.name for l in sh.doc.layers if l.dxf.name in CAD_LAYERS and l.dxf.name != "A-ANNO-NOTE"
                 and not msp.query(f'*[layer=="{l.dxf.name}"]')
                 and not any(e.dxf.layer == l.dxf.name for b in sh.doc.blocks for e in b)]:
        sh.doc.layers.remove(name)
    ext = bbox.extents(msp)
    sh.doc.header["$EXTMIN"], sh.doc.header["$EXTMAX"] = ext.extmin, ext.extmax


def render(doc, png: Path, x0, y0, x1, y1, width_in=20, dpi=110):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    fig = plt.figure(figsize=(width_in, width_in * (y1 - y0) / (x1 - x0)))
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR,
                        lineweight_scaling=1.5)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(
        doc.modelspace(), finalize=False)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.axis("off")
    png.parent.mkdir(exist_ok=True)
    try:
        fig.savefig(png, dpi=dpi)
    except OSError:                    # locked by a Windows image viewer
        import time
        png = png.with_name(f"{png.stem}-{time.strftime('%H%M%S')}{png.suffix}")
        fig.savefig(png, dpi=dpi)
    plt.close(fig)
    print("  ", png.relative_to(ROOT))


def main():
    from ezdxf import bbox
    sh = build()
    cad_export(sh)
    render(sh.doc, RENDERS / "schematic.png", -40, -180, LOT_W + 140, LOT_D + 130, dpi=220)
    render(sh.doc, RENDERS / "schematic-zoom.png", E - 20, N - 40, W + 20, S + 30, width_in=24, dpi=250)
    plan_file(sh)
    ascii_text(sh.doc)
    tidy_labels(sh)
    plan_ids = {id(e) for e in sh.msp}
    import cad_site
    site = cad_site.available()
    if site:                                # the site, grading and survey layers (they need the private survey)
        cad_site.add_all(sh, SITE_NOTES_AT)
    else:
        print("   (no survey: the plan DXF without its site layers)")
    views = paper_sheets(sh, plan_ids, site)
    ascii_text(sh.doc)
    fix_text_inserts(sh.doc)
    ext = bbox.extents(sh.msp)
    sh.doc.header["$EXTMIN"], sh.doc.header["$EXTMAX"] = ext.extmin, ext.extmax
    sh.doc.saveas(OUT)
    print("wrote", OUT.name)
    save_dwg(OUT)
    if site:
        cad_site.civil_copy(OUT)
        for title, png in (("SITE PLAN", "plan-dxf-site.png"), ("GRADING AND SURVEY (REFERENCE)", "plan-dxf-grading.png")):
            ext, frozen = views[title]          # each sheet's view, with its frozen layers off
            for n in frozen:
                sh.doc.layers.get(n).off()
            render(sh.doc, RENDERS / png, *ext, width_in=22, dpi=180)
            for n in frozen:
                sh.doc.layers.get(n).on()
    print("rendered")


if __name__ == "__main__":
    main()
