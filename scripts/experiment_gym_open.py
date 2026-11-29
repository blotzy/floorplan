# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: the gym opened to the lounge as a flex room (den / play / second guest room).

  - A 6'-0" opening in the lounge | gym wall, centred on the wall, with a pair of French doors (two 3'-0" leaves,
    8'-0" tall like the other doors) swinging into the gym on wide-throw hinges, so each folds back flat against
    the gym side of the wall. Open, the room extends the lounge behind the sectional; closed, it's a bedroom again
    (the hall door stays).
  - About 3'-5" of wall stays on each side of the opening: the rear surround speakers stay in it (one each side,
    behind the sectional) and so do the lounge switches at the hall corner.
  - The gym closet starts 6" off the lounge wall, so the hall-side leaf folds flat into the slot.
  - The room: a sleeper sofa on the ensuite wall in place of the bed; the bike and bench stored in the closet.

Writes renders/experiments/gym-open.png (plan, current vs open), a 3D model and views to
renders/experiments/gym-open/. Not part of the regular build.

    uv run scripts/experiment_gym_open.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schematic as S  # noqa: E402

OUT = S.RENDERS / "experiments"
W0, W1 = S.N_IN, S.face("bedroom hall wall", -1)        # the wall's clear run, street face to hall face
MID = (W0 + W1) / 2
OPEN = (MID - 36.0, MID + 36.0)                          # 6'-0" opening, a pair of 3'-0" leaves
SLOT = 6.0                                               # closet set back off the wall, for the folded leaf
GX0, GX1 = S.face("lounge|gym", +1), S.face("gym|ensuite", -1)
CLOSET_Y = W1 - 24.0
SOFA = (GX1 - 36.0, MID - 42.0, GX1, MID + 42.0)
SHOTS = {"from-lounge": ((470, 300, 63.5), (800, 320, 50), "from the lounge, through the opening"),
         "from-gym": ((775, 290, 63.5), (440, 320, 60), "from the gym, back toward the TV")}

OPENINGS = [*S.OPENINGS,
            ("lounge|gym", OPEN[0], OPEN[1], "pair", "a", +1)]


def gym_open(sh):
    msp = sh.msp
    inside = lambda x0, y0, x1, y1: GX0 - 1 <= x0 and x1 <= GX1 + 1 and W0 - 1 <= y0 and y1 <= CLOSET_Y - 1  # noqa: E731
    for e in list(msp.query("LWPOLYLINE[layer=='A-FURN']")):        # the bed and nightstands
        xs = [p[0] for p in e.get_points()]; ys = [p[1] for p in e.get_points()]
        if inside(min(xs), min(ys), max(xs), max(ys)):
            msp.delete_entity(e)
    for e in msp.query("LWPOLYLINE[layer=='A-FURN']"):              # the closet starts 6" off the lounge wall
        pts = e.get_points()
        if min(p[1] for p in pts) > CLOSET_Y - 1 and min(p[0] for p in pts) < GX0 + 1:
            e.set_points([(p[0] + SLOT if p[0] < GX0 + 1 else p[0], *p[1:]) for p in pts])
    for e in msp.query("LINE[layer=='A-FURN']"):
        for k in ("start", "end"):
            p = e.dxf.get(k)
            if abs(p.x - GX0) < 1 and CLOSET_Y - 1 < p.y < W1 + 1:
                e.dxf.set(k, (p.x + SLOT, p.y, 0))
    for e in msp.query("TEXT"):
        x, y = e.dxf.insert.x, e.dxf.insert.y
        if e.dxf.text == "CL" and GX0 < x < GX1 and y > CLOSET_Y - 20:
            e.dxf.text = "CL (BIKE, BENCH)"
    sh.rect(*SOFA, "A-FURN")
    sh.text("SLEEPER SOFA", (SOFA[0] + SOFA[2]) / 2, MID, 3.0, rot=90)
    lx = S.face("lounge|gym", -1)
    sh.text("6'-0\" FRENCH DOOR PAIR", lx - 10, MID, 2.4, rot=90)
    sh.text("LEAVES FOLD FLAT TO THE WALL", GX0 + 44, MID, 2.4, rot=90)
    for y in ((W0 + OPEN[0]) / 2, (OPEN[1] + W1) / 2):
        sh.text("REAR SPKR", lx - 8, y, 2.2, rot=90)
    return sh


def plan():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import zoning_set as Z
    tmp = OUT / "gym-open"
    tmp.mkdir(parents=True, exist_ok=True)
    win = (380, 220, 880, 470)
    S.render(S.build().doc, tmp / "_plan-current.png", *win, width_in=7, dpi=200)
    S.OPENINGS[:] = OPENINGS
    S.render(gym_open(S.build()).doc, tmp / "_plan-open.png", *win, width_in=7, dpi=200)
    fig, axs = plt.subplots(1, 2, figsize=(14, 4.4))
    for ax, (f, t) in zip(axs, (("current", "Current: gym behind a solid wall"),
                                ("open", "Gym opened to the lounge: 6' French doors into the gym"))):
        p = tmp / f"_plan-{f}.png"
        ax.imshow(mpimg.imread(p)); ax.set_title(t, fontsize=10, loc="left"); ax.axis("off")
        p.unlink()
    fig.tight_layout()
    Z.save_png(fig, OUT / "gym-open.png", dpi=110)
    plt.close(fig)


def model():
    import exterior as X
    import make_3d as M
    S.OPENINGS[:] = OPENINGS
    build = S.build
    S.build = lambda: gym_open(build())
    sc = M.build_schematic()
    S.build = build
    X.chosen_exterior(sc)
    M.add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    out = OUT / "gym-open"
    M.write_model(sc, out, sc.meta)
    chrome = Path("/mnt/c/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.exists():
        return
    hook = "if (location.hash === '#touchwalk') startTouchWalk();"
    win = lambda p: subprocess.run(["wslpath", "-w", str(p)], capture_output=True, text=True).stdout.strip()  # noqa: E731
    html = out / "house.html"
    for name, ((cx, cy, cz), (tx, ty, tz), _) in SHOTS.items():
        tmp = html.with_name(f"_{name}.html")
        tmp.write_text(html.read_text().replace(hook, hook + (
            "setTimeout(()=>{orbit.enabled=false;groups.labels.visible=false;gridGroup.visible=false;"
            "scene.traverse(o=>{if(o.isSprite||o.type==='ArrowHelper')o.visible=false;});"
            "document.getElementById('ui').style.display='none';document.getElementById('help').style.display='none';"
            "camera.fov=70;camera.updateProjectionMatrix();"
            f"camera.position.set({cx}*IN,{cz}*IN,{-cy}*IN);orbit.target.set({tx}*IN,{tz}*IN,{-ty}*IN);"
            f"camera.lookAt({tx}*IN,{tz}*IN,{-ty}*IN);}},50);")))
        subprocess.run([str(chrome), "--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                        "--window-size=1400,900", "--virtual-time-budget=15000",
                        f"--screenshot={win(out)}\\{name}.png", "file:///" + win(tmp).replace("\\", "/") + "#roof"],
                       capture_output=True)
        tmp.unlink()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    plan()
    model()
