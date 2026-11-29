# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: the two previous experiments together.

  - 2' from the office to the lounge (experiment_lounge_wider.py): the walls between them move 2' west, the hall
    runs 2' further and the reading nook loses 2'.
  - The gym opened to the lounge (experiment_gym_open.py): a 6'-0" pair of French doors centred in the (moved)
    lounge | gym wall, folding flat into the gym; the rear speakers and switches stay in the wall either side; the
    gym closet 6" off the wall; a sleeper sofa in place of the bed.

Writes renders/experiments/lounge-gym-open.png (plan, current vs combined), a 3D model and views to
renders/experiments/lounge-gym-open/. Not part of the regular build.

    uv run scripts/experiment_lounge_gym_open.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment_lounge_wider as LW  # noqa: E402  (registers the shifted plan as `schematic`)
import experiment_gym_open as GO  # noqa: E402  (its constants and openings come from the shifted plan)

S, S0 = LW.S, LW.S0
OUT = S.RENDERS / "experiments"
SHOTS = {"from-lounge": ((470, 300, 63.5), (830, 320, 50), "from the TV end of the lounge, toward the gym"),
         "from-gym": ((800, 290, 63.5), (440, 320, 60), "from the gym, back toward the TV")}


def plan():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import zoning_set as Z
    tmp = OUT / "lounge-gym-open"
    tmp.mkdir(parents=True, exist_ok=True)
    win = (380, 220, 1240, 470)
    S0.render(S0.build().doc, tmp / "_plan-current.png", *win, width_in=10, dpi=200)
    S.OPENINGS[:] = GO.OPENINGS
    S.render(GO.gym_open(S.build()).doc, tmp / "_plan-combined.png", *win, width_in=10, dpi=200)
    fig, axs = plt.subplots(2, 1, figsize=(12, 7.6))
    for ax, (f, t) in zip(axs, (("current", "Current"),
                                ("combined", "Lounge 2' wider (from the office) and the gym opened to it with French doors"))):
        p = tmp / f"_plan-{f}.png"
        ax.imshow(mpimg.imread(p)); ax.set_title(t, fontsize=10, loc="left"); ax.axis("off")
        p.unlink()
    fig.tight_layout()
    Z.save_png(fig, OUT / "lounge-gym-open.png", dpi=110)
    plt.close(fig)


def model():
    import exterior as X
    import make_3d as M
    S.OPENINGS[:] = GO.OPENINGS
    build = S.build
    S.build = lambda: GO.gym_open(build())
    sc = M.build_schematic()
    S.build = build
    X.chosen_exterior(sc)
    M.add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    out = OUT / "lounge-gym-open"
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
