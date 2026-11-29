# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.4", "matplotlib", "shapely>=2"]
# ///
"""Experiment: 2' from the office given to the lounge.

  - The four street-side walls between the lounge and the office (lounge | gym, gym | ensuite, ensuite | guest,
    guest | office) all move 2'-0" west, with everything on them: the gym, guest ensuite and guest room keep their
    sizes, doors, windows and closets, and the hall's linen closet and dropped header move with them.
  - The lounge gains a 2' strip along the gym wall (the hall mouth stays where it is, so the strip is a shallow
    bay beside it); the office loses 2' of width, its street window re-centred.
  - The office door moves 2' west with its wall, past the hall's end, so the hall runs 2' further west too: the
    reading nook (and the primary suite's door in the hall's end wall) loses 2'.
  - The south side of the hall (pantry, laundry, baths, primary suite) is unchanged. The shed roof still ends on
    the gym | ensuite wall, so it grows 2' west with it.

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
SHIFT = 24.0

# (old text, new text): every hard-coded position on the moved walls
EDITS = [
    ('("lounge|gym",       "y", 674.0,', '("lounge|gym",       "y", 698.0,'),
    ('("gym|ensuite",       "y", 826.0,', '("gym|ensuite",       "y", 850.0,'),
    ('("ensuite|guest",    "y", 897.5,', '("ensuite|guest",    "y", 921.5,'),
    ('27.0 - INT / 2, 826.0, 897.5, INT)', '27.0 - INT / 2, 850.0, 921.5, INT)'),
    ('("guest|office",     "y", 1062.0,', '("guest|office",     "y", 1086.0,'),
    ("HALL_ARCH = 897.5", "HALL_ARCH = 921.5"),
    ('("north",       714.0, 786.0, "window")', '("north",       738.0, 810.0, "window")'),
    ('("north",       847.25, 877.25, "window"', '("north",       871.25, 901.25, "window"'),
    ('("north",       943.75, 1015.75, "window")', '("north",       967.75, 1039.75, "window")'),
    ('("north",       1101.6, 1173.6, "window")', '("north",       1113.6, 1185.6, "window")'),   # office: re-centred
    ('("bedroom hall wall", 781.5, 817.5, "door"', '("bedroom hall wall", 805.5, 841.5, "door"'),
    ('("bedroom hall wall", 906.5, 942.5, "door"', '("bedroom hall wall", 930.5, 966.5, "door"'),
    ('("bedroom hall wall", 1067.0, 1103.0, "door"', '("bedroom hall wall", 1091.0, 1127.0, "door"'),
    ('("bedroom hall wall", 830.25, 890.25, "bifold"', '("bedroom hall wall", 854.25, 914.25, "bifold"'),
    ("781.5 - gap)", "805.5 - gap)"),
    ("closet(942.5 + gap,", "closet(966.5 + gap,"),
    ("closet(1103.0 + gap, W_IN)", "closet(1127.0 + gap, W_IN)"),
    ("for x in (781.5 - 6, 942.5 + 6, 1103.0 + 6):", "for x in (805.5 - 6, 966.5 + 6, 1127.0 + 6):"),
    ("HALL_END = 1110.5", "HALL_END = 1134.5"),                 # the hall runs 2' further, to reach the office door
    ("(1092.0, hs_ - 4),", "(1116.0, hs_ - 4),"),
    ("(1102.0, face(\"south hall wall\", +1) + 4),", "(1126.0, face(\"south hall wall\", +1) + 4),"),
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
         "office": ((1100, 380, 63.5), (1180, 270, 45), "the office, from its door")}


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
                                ("wider", "2' from the office to the lounge: the walls between them move 2' west"))):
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
