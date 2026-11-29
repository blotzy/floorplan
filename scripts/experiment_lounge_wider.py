# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: 2' from the gym given to the lounge.

  - The lounge | gym wall moves 2'-0" west: the lounge is 2' wider (a strip along the gym wall, beside the hall
    mouth, which stays where it is), the gym 2' narrower (10'-2"), its street window re-centred and its closet
    2' shorter. Its hall door, the rest of the bedroom wing and the south side of the hall are unchanged.

Writes renders/experiments/lounge-wider.png (plan, current vs wider), a 3D model and views to
renders/experiments/lounge-wider/. Not part of the regular build.

    uv run scripts/experiment_lounge_wider.py
"""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# (old text, new text): the hard-coded positions that move
EDITS = [
    ('("lounge|gym",       "y", 674.0,', '("lounge|gym",       "y", 698.0,'),
    ('("north",       714.0, 786.0, "window")', '("north",       726.0, 798.0, "window")'),   # gym: re-centred
]


def load(edits=()):
    """schematic.py as a fresh module, with the edits applied to its source."""
    path = HERE / "schematic.py"
    src = path.read_text()
    for old, new in edits:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    mod = types.ModuleType("schematic")
    mod.__file__ = str(path)
    sys.modules["schematic"] = mod
    exec(compile(src, str(path), "exec"), mod.__dict__)
    return mod


S0 = load()
S = load(EDITS)                                   # stays registered as `schematic` for make_3d / exterior
OUT = S.RENDERS / "experiments"
SHOTS = {"lounge": ((470, 300, 63.5), (780, 330, 55), "from the TV end of the lounge, toward the gym wall"),
         "gym": ((800, 380, 63.5), (720, 270, 45), "the gym, from its door")}


def plan():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import zoning_set as Z
    tmp = OUT / "lounge-wider"
    tmp.mkdir(parents=True, exist_ok=True)
    win = (380, 220, 1240, 470)
    S0.render(S0.build().doc, tmp / "_plan-current.png", *win, width_in=10, dpi=200)
    S.render(S.build().doc, tmp / "_plan-wider.png", *win, width_in=10, dpi=200)
    fig, axs = plt.subplots(2, 1, figsize=(12, 7.6))
    for ax, (f, t) in zip(axs, (("current", "Current"),
                                ("wider", "2' from the gym to the lounge: the lounge | gym wall moves 2' west"))):
        p = tmp / f"_plan-{f}.png"
        ax.imshow(mpimg.imread(p)); ax.set_title(t, fontsize=10, loc="left"); ax.axis("off")
        p.unlink()
    fig.tight_layout()
    Z.save_png(fig, OUT / "lounge-wider.png", dpi=110)
    plt.close(fig)


def model():
    import exterior as X
    import make_3d as M
    sc = M.build_schematic()
    X.chosen_exterior(sc)
    M.add_vault_ceiling(sc, X.great_room_vault(to_outside=True))
    out = OUT / "lounge-wider"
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
