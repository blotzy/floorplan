# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: the laundry / common bath block and the gym trade sides of the hall.

  - Street side (the gym's old 11'-11 1/2" x 12'-10"): the laundry against the lounge wall, 5'-11 1/2" wide as now, its
    machines on the bath wall; the common bath beside it, 5'-7 1/2" wide (4'-8" now), its fixtures on the guest
    ensuite's plumbing wall, back to back. Behind the bath, on the street wall, the mechanical closet (water heater,
    softener), opening into the laundry through its louvered bifold.
  - Rear side: the gym, from the pantry wall to the primary bath's plumbing wall (11'-0" x 12'-9"), with a 6' window
    to the rear terrace, through the laundry's old hall door. The shed / gable line crosses its ceiling where the
    laundry | common bath wall was: a beam there, about 12'-9" long.
  - The old mechanical closet becomes storage and the network rack, reached through the pantry. The storage room behind
    the common bath goes.
  - The outdoor unit moves behind the pantry, clear of the gym's window.

Writes renders/experiments/laundry-gym-swap.png (plan, current vs swapped), a 3D model and views to
renders/experiments/laundry-gym-swap/. Not part of the regular build.

    uv run scripts/experiment_laundry_gym_swap.py
"""
from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schematic as S  # noqa: E402

NAME = "laundry-gym-swap"
OUT = S.RENDERS / "experiments"
WALLS0, OPEN0, BUILD0 = list(S.WALLS), list(S.OPENINGS), S.build
HN, HS = S.face("bedroom hall wall", -1), S.face("south hall wall", +1)   # room faces of the hall's two walls
LB = 750.0                                            # new laundry | common bath wall (centreline)
BM = 294.75                                           # new common bath | mechanical closet wall (centreline)
L0, L1 = S.face("lounge|gym", +1), LB - S.INT / 2     # laundry, across
B0, B1 = LB + S.INT / 2, S.face("gym|ensuite", -1)    # common bath and mechanical closet, across
MY = BM - S.INT / 2                                   # the closet's bath-side face
G0, G1 = S.face("pantry|laundry", +1), S.face("utility|bath", -1)   # the gym, across
BREAK = S.wall_info("gym|ensuite")[1]                 # the shed / gable line
CX0 = (LB + BREAK) / 2                                # the outdoor unit: where schematic.py puts it (the middle of the
                                                      # "bath|storage" wall), and moved behind the pantry
CX1 = 712.0
GW = (779.25, 851.25)                                 # the gym's 6' rear window, centred
RACK = (G0 + 2, 512.0, G0 + 50, 560.0)                # squat rack on the pantry wall
RINGS = (G1 - 36.0, (HS + S.S_IN) / 2)                # ring pair's centre: 3' off the primary bath's wall
SHOTS = {"gym": ((770, 480, 63.5), (835, 600, 45)),
         "common-bath": ((770, 398, 63.5), (800, 320, 34)),
         "laundry": ((694, 398, 63.5), (728, 290, 40)),
         "street": ((900, -260, 66), (720, 300, 100)),
         "rear": ((640, 1010, 70), (800, 560, 90))}


def set_walls(swap=True):
    S.WALLS[:], S.OPENINGS[:] = WALLS0, OPEN0
    if not swap:
        return
    S.WALLS[:] = [w for w in WALLS0 if w[0] not in ("laundry|bath", "bath|storage")] + [
        ("laundry|bath", "y", LB, S.N_IN, S.HALL_N + S.INT / 2, S.INT),
        ("bath|storage", "x", BM, LB, BREAK, S.INT)]
    gone = {("bedroom hall wall", 778.5), ("south hall wall", 829.0), ("pantry|laundry", 565.75), ("laundry|bath", 574.0),
            ("north", 712.0), ("south", 766.5)}
    keep = [o for o in OPEN0 if (o[0], o[1]) not in gone]
    assert len(keep) == len(OPEN0) - len(gone)
    S.OPENINGS[:] = keep + [
        ("bedroom hall wall", 680.25, 716.25, "door", "a", -1),            # laundry, 36", against the lounge wall
        ("bedroom hall wall", 756.25, 788.25, "door", "a", -1),            # common bath, 32", at its lounge end
        ("laundry|bath", 253.75, 289.75, "bifold", "a", -1, 80.0),         # mechanical closet, louvered
        ("north", 682.0, 742.0, "window", 48.0, 96.0),                     # laundry: 5' x 4', over a counter
        ("south", *GW, "window"),                                          # gym 6'
        ("pantry|mech", 695.5, 725.5, "cased")]                            # storage, through the pantry


def utility_block(sh):
    eq, fu = "A-EQPM", "A-FURN"
    # common bath: vanity, WC and shower on the guest ensuite's plumbing wall
    S.vanity(sh, B1 - 21, 364.0, B1, 402.0, "VANITY 38", rot=90)
    S.wc(sh, B1 - 28, 332.0, B1, 362.0)
    y1, y0 = BM + S.INT / 2 + 34.0, BM + S.INT / 2
    S.wet_zone(sh, B0, y0, B1, y1)
    sh.line((B0, y1), (B0 + 26, y1), eq)                                # its open entry, at the door end
    S.glass(sh, (B1, y1), (B0 + 26, y1))
    sh.text("SHOWER", (B0 + B1) / 2 + 6, y1 - 9, 3.0)
    hy = y1 - 18
    sh.heads.append((B1, hy, -1.0, 0.0))
    sh.circle((B1 - 2.5, hy), 2.5, eq)
    for dy in (-5.0, 0.0, 5.0):
        sh.line((B1 - 5.5, hy + dy * 0.4), (B1 - 11.0, hy + dy), eq)
    S.drain(sh, (B0 + 3, y0 + 3), (B1 - 3, y0 + 3))
    S.room_label(sh, "COMMON BATH", B0, y0, B1, HN, cx=B0 + 21, cy=352.0, h=2.8)
    # mechanical closet: the water heater at the far end, the softener and brine tank beside it
    hx = B1 - 14
    sh.circle((hx, S.N_IN + 14), 12.0, eq); sh.text("HPWH", hx, S.N_IN + 14, 3.0)
    sh.circle((hx - 24, S.N_IN + 11), 9.0, eq); sh.circle((hx - 39, S.N_IN + 8), 5.0, eq)
    sh.circle((B0 + 24, MY - 6), 2.5, eq); sh.text("FD", B0 + 31, MY - 6, 2.2)
    sh.text("MECH", hx - 10, MY - 7, 4.0, "A-AREA-IDEN")
    # laundry: freezer by the door, dryer, washer, then the sink counter, all on the bath wall
    sh.rect(L1 - 22, HN - 30.5, L1, HN - 0.5, eq); sh.text("CHEST FREEZER", L1 - 11, HN - 15.5, 2.0, rot=90)
    y = HN - 31.5
    for lbl in ("DRYER", "WASHER"):
        sh.rect(L1 - 30, y - 27, L1, y, eq); sh.text(lbl, L1 - 15, y - 13.5, 2.6, rot=90); y -= 28
    c0 = 292.75
    sh.rect(L1 - 22, c0, L1, y, fu); sh.text("COUNTER", L1 - 11, c0 + 2, 1.4, rot=90)
    S.vanity(sh, L1 - 18, (y + c0) / 2 - 7, L1, (y + c0) / 2 + 7, "SINK", rot=90)
    sh.rect(L0, HN - 62, L0 + 4, HN - 42, eq); sh.text("PANEL", L0 + 10, HN - 52, 2.5, rot=90)
    sh.rect(L0, S.N_IN, L1 - 12, S.N_IN + 20, fu); sh.text("FOLDING COUNTER", (L0 + L1 - 12) / 2, S.N_IN + 10, 2.2)
    S.room_label(sh, "LAUNDRY", L0, S.N_IN, L1, HN, cx=(L0 + L1 - 24) / 2, cy=302.0, h=4.0)


def swap(sh):
    msp = sh.msp

    def box(e):
        if e.dxftype() == "LWPOLYLINE":
            p = [(q[0], q[1]) for q in e.get_points()]
        elif e.dxftype() == "LINE":
            p = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
        elif e.dxftype() == "CIRCLE":
            c, r = e.dxf.center, e.dxf.radius
            p = [(c.x - r, c.y - r), (c.x + r, c.y + r)]
        else:
            c = e.get_placement()[1] or e.dxf.insert
            p = [(c.x, c.y)]
        return min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)

    inside = lambda b, r: r[0] - 1 <= b[0] and b[2] <= r[2] + 1 and r[1] - 1 <= b[1] and b[3] <= r[3] + 1  # noqa: E731
    old_mech = (S.face("kitchen|pantry", +1), S.face("pantry|mech", +1), S.face("pantry|laundry", -1), S.S_IN)
    for e in list(msp.query("LWPOLYLINE LINE CIRCLE TEXT")):
        b, lay, d = box(e), e.dxf.layer, e.dxftype()
        t = e.dxf.text if d == "TEXT" else ""
        if lay not in ("A-FURN", "A-EQPM", "A-FENC", "A-ANNO-TEXT", "A-AREA-IDEN"):
            continue
        if b[1] > S.S and inside(b, (CX0 - 28, S.S + 3, CX0 + 28, S.S + 37)):              # the outdoor unit
            e.translate(CX1 - CX0, 0, 0)
        elif inside(b, old_mech):
            msp.delete_entity(e)
        elif lay == "A-FURN" and inside(b, (L0, S.N_IN, B1, HN)):
            msp.delete_entity(e)                                                             # the gym's bed
        elif t == "GYM" or (lay == "A-AREA-IDEN" and inside(b, (L0, 255, B1, 285))):
            msp.delete_entity(e)
        elif t == "S" and any(abs(b[0] - x) < 1 and abs(b[1] - y) < 1 for x, y in
                              ((872.0, HS + 4), (S.face("pantry|laundry", +1) + 4, 534.0), (772.5, HN - 4))):
            msp.delete_entity(e)
        elif lay == "A-EQPM" and d == "LWPOLYLINE" and abs(b[3] - S.face("pantry|mech", -1)) < 1 and \
                abs(b[0] - S.face("kitchen|pantry", +1) - 16) < 1:                           # the pantry's end shelf
            msp.delete_entity(e)
    fu, eq = "A-FURN", "A-EQPM"
    # the old mechanical closet: storage and the network rack
    x0, y0, x1, y1 = old_mech
    sh.rect(x0, y1 - 16, x1, y1, fu); sh.text("SHELVES", (x0 + x1) / 2, y1 - 8, 2.2)
    sh.rect(x1 - 22, y0 + 6, x1, y0 + 28, eq); sh.text("RACK", x1 - 11, y0 + 17, 3.0)
    S.room_label(sh, "STORAGE", x0, y0, x1, y1, cx=x0 + 24, cy=y0 + 21, h=3.4)
    # gym
    S.room_label(sh, "GYM", G0, HS, G1, S.S_IN, cx=(G0 + G1) / 2, cy=498.0, h=8.0)
    rx0, ry0, rx1, ry1 = RACK
    for a, b in (((rx0, ry0), (rx1, ry0)), ((rx1, ry0), (rx1, ry1)), ((rx1, ry1), (rx0, ry1)), ((rx0, ry1), (rx0, ry0))):
        sh.line(a, b, fu)
    sh.text("SQUAT RACK", (rx0 + rx1) / 2, (ry0 + ry1) / 2, 3.0, rot=90)
    for dx in (-10, 10):
        sh.circle((RINGS[0] + dx, RINGS[1]), 3.5, "A-CLNG")
    sh.text("RINGS", RINGS[0], RINGS[1] + 9, 2.4)
    for dx in (-3, 3):
        msp.add_line((BREAK + dx, HS), (BREAK + dx, S.S_IN), dxfattribs={"layer": "A-CLNG", "linetype": "DASHED"})
    sh.text("BEAM ABOVE (SHED / GABLE LINE)", BREAK - 7, 575.0, 2.2, "A-CLNG", rot=90)
    for x, y in ((680.25 + 42, HN - 4), (788.25 + 6, HN - 4), (L1 - 4, 291.0)):
        sh.text("S", x, y, 2.4)
    return sh


def build():
    set_walls()
    S.utility_block, block0 = (lambda sh: None), S.utility_block
    try:
        sh = BUILD0()
        sh = swap(sh)
        utility_block(sh)
    finally:
        S.utility_block = block0
    return sh


def plan():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import zoning_set as Z
    tmp = OUT / NAME
    tmp.mkdir(parents=True, exist_ok=True)
    win = (640.0, 225.0, 985.0, 665.0)
    fig, axs = plt.subplots(1, 2, figsize=(15.6, 10.2))
    for ax, key, title in ((axs[0], "current", "Current"), (axs[1], "swap", "Swapped: laundry + common bath to the street, gym to the rear")):
        set_walls(False)
        sh = BUILD0() if key == "current" else build()
        p = tmp / f"_plan-{key}.png"
        S.render(sh.doc, p, *win, width_in=7, dpi=200)
        ax.imshow(mpimg.imread(p)); ax.set_title(title, fontsize=12, loc="left"); ax.axis("off")
        p.unlink()
    set_walls(False)
    fig.text(0.5, 0.012, "Street side at the bottom, rear yard at the top", ha="center", fontsize=9, color="#555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.985))
    Z.save_png(fig, OUT / f"{NAME}.png", dpi=110)
    plt.close(fig)


def model():
    import exterior as X
    import make_3d as M
    S.build = build
    try:
        sc = M.build_schematic()
        X.chosen_exterior(sc)
        M.add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    finally:
        S.build = BUILD0
        set_walls(False)
    x0, y0, x1, y1 = RACK                                               # the rack: four posts and top rails
    for x in (x0, x1 - 3):
        for y in (y0, y1 - 3):
            sc.boxes["appliance"].append([x, y, x + 3, y + 3, 0, 90])
        sc.boxes["appliance"].append([x, y0, x + 3, y1, 87, 90])
    for y in (y0, y1 - 3):
        sc.boxes["appliance"].append([x0, y, x1, y + 3, 87, 90])
    for dx in (-10, 10):                                                # ring straps
        sc.boxes["appliance"].append([RINGS[0] + dx - 0.6, RINGS[1] - 0.6, RINGS[0] + dx + 0.6, RINGS[1] + 0.6, 62, M.CEIL])
        sc.boxes["closet"].append([RINGS[0] + dx - 3.5, RINGS[1] - 0.7, RINGS[0] + dx + 3.5, RINGS[1] + 0.7, 55, 62])
    out = OUT / NAME
    M.write_model(sc, out, sc.meta)
    chrome = Path("/mnt/c/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.exists():
        return
    hook = "if (location.hash === '#touchwalk') startTouchWalk();"
    win = lambda p: subprocess.run(["wslpath", "-w", str(p)], capture_output=True, text=True).stdout.strip()  # noqa: E731
    src = (out / "house.html").read_text()
    assert src.count(hook) == 1

    def shot(kv):
        import shutil
        name, ((cx, cy, cz), (tx, ty, tz)) = kv
        tmp, prof = out / f"_{name}.html", out / f"_prof-{name}"
        tmp.write_text(src.replace(hook, hook + (
            "setTimeout(()=>{orbit.enabled=false;groups.labels.visible=false;gridGroup.visible=false;"
            "scene.traverse(o=>{if(o.isSprite||o.type==='ArrowHelper')o.visible=false;});"
            "document.getElementById('ui').style.display='none';document.getElementById('help').style.display='none';"
            f"camera.fov={60 if name in ('street', 'rear') else 82};camera.updateProjectionMatrix();"
            f"camera.position.set({cx}*IN,{cz}*IN,{-cy}*IN);orbit.target.set({tx}*IN,{tz}*IN,{-ty}*IN);"
            f"camera.lookAt({tx}*IN,{tz}*IN,{-ty}*IN);}},50);")))
        subprocess.run([str(chrome), "--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                        "--window-size=1400,900", "--virtual-time-budget=15000", f"--user-data-dir={win(out)}\\{prof.name}",
                        f"--screenshot={win(out)}\\{name}.png", "file:///" + win(tmp).replace("\\", "/") + "#roof"],
                       capture_output=True, timeout=90)
        tmp.unlink(); shutil.rmtree(prof, ignore_errors=True)
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(shot, SHOTS.items()))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if "--model" not in sys.argv:
        plan()
    if "--plan" not in sys.argv:
        model()
