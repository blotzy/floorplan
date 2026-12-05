# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: the gym closet moved from the hall wall to the east (lounge) wall.

  - A 6'-0" reach-in closet (24" deep) on the east wall at its hall end, with a 72" two-panel mirrored bypass
    door: the gym's mirror, and no door swing in the room.
  - The window end of the room stays its full width; the hall wall between the corner and the door is free for
    wall-mounted equipment (blocking moves there from the east wall).
  - The closet sits in front of half the lounge wall: a sound buffer between the TV and the gym.
  - The room shown as a gym (no bed).

Writes renders/experiments/gym-closet.png (plan, current vs moved), a 3D model and views to
renders/experiments/gym-closet/. Not part of the regular build.

    uv run scripts/experiment_gym_closet.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schematic as S  # noqa: E402

OUT = S.RENDERS / "experiments"
GX0, GX1 = S.face("lounge|gym", +1), S.face("gym|ensuite", -1)
W0, W1 = S.N_IN, S.face("bedroom hall wall", -1)
CLOSET_Y = W1 - 24.0                                     # the current closet's front (hall wall)
NEW = (GX0, W1 - 72.0, GX0 + 24.0, W1)                   # 6' x 2' on the east wall, at the hall end
SHOTS = {"from-door": ((800, 385, 63.5), (676, 320, 52), "from the door: the mirrored closet on the lounge wall"),
         "from-window": ((800, 270, 63.5), (690, 400, 45), "from the window end, toward the closet and the hall wall")}


def gym_closet(sh):
    msp = sh.msp
    in_gym = lambda xs, ys: GX0 - 1 <= min(xs) and max(xs) <= GX1 + 1 and W0 - 1 <= min(ys) and max(ys) <= W1 + 1  # noqa: E731
    for e in list(msp.query("LWPOLYLINE[layer=='A-FURN']")):        # the bed, nightstands and the hall-wall closet
        pts = list(e.get_points()); xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if in_gym(xs, ys):
            msp.delete_entity(e)
    for e in list(msp.query("LINE[layer=='A-FURN']")):
        a, b = e.dxf.start, e.dxf.end
        if in_gym([a.x, b.x], [a.y, b.y]) and min(a.y, b.y) > CLOSET_Y - 1:
            msp.delete_entity(e)
    for e in list(msp.query("TEXT")):
        x, y = e.dxf.insert.x, e.dxf.insert.y
        if e.dxf.text == "CL" and GX0 < x < GX1 and y > CLOSET_Y - 20:
            msp.delete_entity(e)
    x0, y0, x1, y1 = NEW
    sh.rect(x0, y0, x1, y1, "A-FURN")
    sh.line((x0 + 12, y0), (x0 + 12, y1), "A-FURN")
    sh.text("CL", x0 + 6, (y0 + y1) / 2, 4.0, rot=90)
    sh.text("72\" MIRRORED BYPASS DOORS", x1 + 4, (y0 + y1) / 2, 2.4, rot=90)
    sh.text("WALL RACK / PEGBOARD (BLOCKING)", (GX0 + 781.5) / 2 + 12, W1 - 8, 2.4)
    sh.text("RING LANE", GX1 - 36, (W0 + W1) / 2, 2.6, rot=90)
    sh.text("OPEN FLOOR", (GX0 + GX1) / 2, (W0 + y0) / 2, 3.5)
    return sh


def plan():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import zoning_set as Z
    tmp = OUT / "gym-closet"
    tmp.mkdir(parents=True, exist_ok=True)
    win = (560, 220, 900, 450)
    S.render(S.build().doc, tmp / "_plan-current.png", *win, width_in=7, dpi=200)
    S.render(gym_closet(S.build()).doc, tmp / "_plan-moved.png", *win, width_in=7, dpi=200)
    fig, axs = plt.subplots(1, 2, figsize=(14, 4.8))
    for ax, (f, t) in zip(axs, (("current", "Current: 7'-9\" closet on the hall wall"),
                                ("moved", "Moved: 6' mirrored closet on the east (lounge) wall, hall end"))):
        p = tmp / f"_plan-{f}.png"
        ax.imshow(mpimg.imread(p)); ax.set_title(t, fontsize=10, loc="left"); ax.axis("off")
        p.unlink()
    fig.tight_layout()
    Z.save_png(fig, OUT / "gym-closet.png", dpi=110)
    plt.close(fig)


def model():
    import exterior as X
    import make_3d as M
    build = S.build
    S.build = lambda: gym_closet(build())
    sc = M.build_schematic()
    S.build = build
    X.chosen_exterior(sc)
    M.add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    out = OUT / "gym-closet"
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
