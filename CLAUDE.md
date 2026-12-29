# CLAUDE.md

Working notes for Claude Code on this repo. This repo is **public** (github.com/blotzy/floorplan, served on GitHub Pages at blotzy.github.io/floorplan), so nothing private goes here or in commits.

## Project

Richard Acosta's Eaton Fire rebuild at 220 Laurel Dr, Altadena (APN 5832-003-027): a single-story, all-electric, **non-like-for-like** house in unincorporated LA County. Zone R-1, Altadena Community Standards District (CSD), Very High Fire Hazard Severity Zone; not in a fault, landslide or liquefaction zone (County agency referral, Dec 1, 2026). Richard is preparing the drawings himself (owner-prepared, not for construction) and is hiring a structural/civil engineer. He iterates one change at a time.

## Layout

- `scripts/schematic.py`: the plan (single source of truth). Writes `220-laurel-plan.dxf` and `renders/schematic.png`. Walls and openings sit on a 1/8" grid (asserted at import). `cad_export()` / `plan_file()` shape the saved DXF only (layers, blocks, tags, dimensions, roof lines, notes); `build()` stays as the other scripts read it. Bump `PLAN_REV` when the plan changes. Each DXF build also writes the matching DWG (AutoCAD 2018) with the ODA File Converter (`save_dwg()`, found under `C:\Program Files\ODA`); commit both. Justified text gets its true insert point from Arial's metrics (`fix_text_inserts()`), or converted DWGs show it shifted. The DXF's door and window schedules come from `renders/permit/schedules.json`, which `permit_set.py` writes: after a door or window change, run `permit_set.py` before `schematic.py` (it fails with a stale-schedule message otherwise). The same file is the one CAD deliverable: `cad_site.py` adds the site plan (L-1's `site_items()`: surfaces, walls, steps, fences, trees, target spots; plus `extras()`: downspouts, trees to remove, utility points of connection, north arrow, site dimensions), the proposed and existing contours and the survey (`survey_overlay.survey_layers()`) as layers, and `paper_sheets()` makes the floor plan, site plan, grading and survey, and notes sheets; previews `renders/plan-dxf-site.png` and `plan-dxf-grading.png`. These need the private survey (skipped without it). It also writes `220-laurel-plan-survey-ft.dxf/.dwg` (feet, on the survey's coordinates; gitignored, sent to the civil engineer directly, never committed). After a site or grading change, rerun `schematic.py`.
- `scripts/exterior.py`: roofs and exterior for the 3D model, including the Roof and Carport roof selector options (`roof_options()`, `carport_options()`).
- `scripts/make_3d.py`: the 3D model, `renders/3d/house.html` and `house.obj`.
- `scripts/survey_overlay.py`: `renders/survey-overlay.png`; `survey_layers()` for the plan DXF.
- `scripts/zoning_set.py`: zoning check set Z-1 to Z-4 (`renders/zoning/`).
- `scripts/permit_set.py`: architectural set A-0 to A-8, with the County's GN sheet (`renders/county/GN-standard-notes-2023.pdf`) appended to the PDF (`renders/permit/`).
- `scripts/fuel_mod.py`: fuel modification plan FM-1 (`renders/fuelmod/`).
- `scripts/parkway_packet.py`: the parkway trees packet for Public Works (`renders/county/220-Laurel-parkway-trees.pdf`), pages 1-2 from A-1, the photo pages carried over.
- `scripts/site_plan_l1.py`: L-1 (its `site_items()` also feed the plan DXF), the owner's final site / landscape plan (surfaces, walls, steps, fences, target elevations, limits) for the civil engineer to design the grading and drainage to (`renders/civil/site-landscape-plan.pdf`).
- `scripts/cad_site.py`: the site, grading and survey layers of the plan DXF, and its survey-coordinates copy (called by `schematic.py`).
- `scripts/grading_changes.py`: GC-1, the owner's grading changes from the civil set, grading only (drainage by civil) (`renders/civil/grading-changes.pdf`).
- `scripts/grading_drainage.py`: owner's grading and drainage plan GD-1/GD-2 for the civil engineer (`renders/civil/grading-drainage-plan.pdf`); `scripts/site_grade.py`: its finished grade, also used by `make_3d.py`; `scripts/grading_proposal.py`: the earlier GP sheets, superseded (kept for its helpers and constants).
- `scripts/experiment_*.py`: experiments (`renders/experiments/`); the suite-* ones are stale against the current plan.
- `docs/`: project docs (01 basics, 02 floor plan, 03 site and landscape, 04-08 trades, 09 open questions, 11 zoning check, 12 engineer briefs, 13 CALGreen, 14 Title 24). `docs/10` is retired; don't update it. There is no architect on the project: Richard prepares the architectural set himself.
- `inspiration/` + `docs/15-inspiration.md`: reference photos, saved in the repo (in case links die) and credited to their source.
- `renders/county/`: documents shared with the County (e.g., the parkway trees packet).
- `private/`: gitignored, its own local-only repo with the original designer's drawings. **Never** copy anything from it into the public tree or commits, and don't update it.

## Plan model

Inches. +x is west, +y is south (the street, Laurel Drive, is plan north at the bottom of the drawings; true north is about 22° off). Key constants live in `schematic.py` (`N`, `S`, `E`, `W`, `CARPORT`, `PORCH_*`, `EXIST_TREES`, `REMOVED_TREES`, `PRIVACY_TREE`, `FRONT_TREE`, `EDGE_OF_PAVEMENT`, ...). Ceiling 108", plate 132", eaves 30" (rear 24", `EAVE_REAR`: Planning counts the gutter in the projection).

## Build

Use uv, offline:

```
uv run -q --offline scripts/schematic.py
uv run -q --offline scripts/make_3d.py
uv run -q --offline scripts/survey_overlay.py
uv run -q --offline scripts/zoning_set.py
uv run -q --offline scripts/permit_set.py
uv run -q --offline scripts/fuel_mod.py
```

If Windows has a PNG open, `save_png` writes a timestamped copy (`*-HHMMSS.png`); move it over the original.

3D screenshots (`renders/3d/preview.png`, `preview-exterior.png` with `#roof`, and `exterior-street/east/rear.png`) are taken with headless Chrome (`--headless=new --use-angle=swiftshader --enable-unsafe-swiftshader --window-size=1400,900 --virtual-time-budget=15000 --screenshot=...`). The fixed views inject a camera after the `if (location.hash === '#touchwalk') startTouchWalk();` hook in a temporary copy of house.html (use `;` not `\n` in injected JS). Cameras (plan inches, position → target): street (1350,-260,70)→(700,330,110); rear (300,1000,70)→(800,400,110); east (-200,-150,80)→(500,350,110). The Chrome path depends on the machine.

## Every change

1. Rebuild whatever the change touches and check the PNGs (output a PNG for every change).
2. Update the docs to match (rules below).
3. Bump the README's line-3 stamp: `Updated <date>, <time> PT` from `TZ=America/Los_Angeles date "+%b %-d, %Y, %-I:%M %p PT"`.
4. Add a CHANGELOG.md entry at the top of today's section: `- **3:05 PM**: ...` (Pacific time; new `## <Mon D, YYYY>` section on a new day). Experiments aren't listed unless adopted. Only when Richard asks, consolidate a day into its net changes (untimestamped, grouped by topic), dropping anything reverted or superseded that day.
5. Commit and push to main, ending the message with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Writing rules

- README and docs describe the **current** house for an engineer, plan checker or builder seeing it fresh: no change history, deltas ("now", "was", "moved"), step numbers or designer narrative. History goes in CHANGELOG.md and commit messages.
- `docs/02-floor-plan.md`: building items only (walls, openings, structure, reserved space). No flooring, bed types, shades or furnishings, and no specific measurements (sizes are on the drawings). Code requirements and structural loads can stay.
- README Files section lists DXFs, the survey, renders, the 3D model and experiments, never scripts.
- Shopping checks go in the open-questions to-dos, not as design notes.
- Plans are all rights reserved (see LICENSE).
- Don't publish claude.ai artifacts for this project.
- Richard prefers short, copy-pasteable drafts for emails. On code questions: "If it's not against code, I don't care."

## Current state (Oct 20, 2026)

- **Roof:** split roof at 2:12 in dark standing-seam metal (matching the carport). A shed from the porch to the gym/ensuite wall (clerestory over the lounge) and a gable over the rest of the bedroom wing. The 3D Roof menu also carries alternatives (gables at 2, 4 and 6:12, splits, full shed, hip, butterfly, flat).
- **Carport:** 18' x 22', flat standing-seam metal at 9'; front 4' is a covered walkway, parking behind the front door (qualifying 8' x 5' covered porch). The 3D Carport roof menu has alternatives (MCM slab, gables, shed, solar canopy).
- **Driveway:** straight at the full 18' width from the street. Both east parkway trees (an olive, and a ficus about 13'-6" east of it; both on survey rev. 102a, in `private/survey/`) are to be removed under a County Road Encroachment Permit. Public Works asked for a civil sheet in the permit set covering the parkway tree removal, prepared in consultation with them (Road Maintenance District 2, Urban Forestry); their decision comes through that review. Fallbacks if refused: keep the olive (12' approach east of it), or keep both (angle the drive from the old opening west of the olive). The dead maple beside the carport is removed.
- **Trees:** Toyon (privacy tree) and western redbud in the front yard, both Zone A on the County's fuel modification plant list. FM-1 is owner-prepared.
- **Primary suite:** entered through the reading nook: a 3'-0" door in the hall's end wall, swinging into the nook (no lowered ceiling or cabinets over it; 3'-wide bookshelves recessed 12" into the office closet's window end, back to back with the office's; its window centred on the hall); the bedroom's hall wall is solid, with its switches. No tub. Bath (6'-2" x 12'-9") and dressing room (7'-10" x 12'-9") side by side, hall wall to rear wall (`SUITE_SPLIT`). A 3'-0" door from the bedroom (hall corner) into the dressing room, swinging in, hinged on the hall side; the bath door (3'-0") at its hall end; this bath + bedroom are the aging-in-place pair (32" net clear doors, grab-bar blocking). Bath: double vanity and WC on the 2x6 plumbing wall (back to back with the common bath's 36" x 18" vanity and WC; the laundry | common bath wall is a 2x4 with only the laundry's plumbing); a 5'-deep curbless shower across the rear wall, a 42" framed half wall with glass on top beside the WC (its side wall for a grab bar), solid bench under a 4'x2'-6" high window (5'-6" sill), two full stations facing each other, each a fixed head + slide-bar handheld on a thermostatic valve with a diverter (main on the dressing-room wall at the entry, second on the plumbing wall). Dressing room: hanging both long walls (about 17'-8" of rod), drawers on the rear wall under a high awning window. No hall closet.
- **Foundation and site grading:** slab on grade on engineered fill throughout (as drawn; Richard is having the new engineers compare it with a hybrid, a slab at the east end and a raised floor for the rest, split at the great room's west wall, x=674, or the gym | ensuite wall, x=823; undecided). Owner's grading proposal GC-1 / grading DXF against the civil set's latest C-3: two rear terraces with a reclaimed-concrete terrace wall in line with the great room's west wall (`TER_X`), concrete courtyard retaining wall, west side yard landing + two 3-riser flights, no lot-line channel; drainage left to the civil engineer (keep his rear pipe and sump, add area drains).
- **Sewer:** Public Works replied Oct 22: 8" clay main in Laurel Dr (1952 as-built in `renders/county/`), but the 1952 plan shows the lot served from Las Flores Dr with no Laurel lateral; locating the existing lateral (camera from the front cleanout) is open.
- **Water:** Lincoln Avenue Water replied Oct 23: will-serve letter in hand (kept privately), 5/8" meter (1" service), area fire flow form in `renders/county/` (static 50+ psi, residual 42+, 1,100+ gpm; VHFHSZ, so it goes to LA County Fire Prevention for approval); 1" meter upsize applied for Oct 26, 2026 (6-12 wks); backflow preventer for the sprinklers.
- **Engineer:** structural/civil contract being finalized (stamp/engineer of record and plan-check corrections agreed; structural observation per visit; truss review vs designing the roof framing in the set; foundation designed per the soils report).
- **Waiting on replies** (emailed Oct 20): Urban Forestry (parkway trees). Also County Building & Safety / Geotechnical (soils report), emailed Oct 21. Tracked at the top of `docs/09-open-questions.md`; update or tick them off as answers come in.
- **Open County questions:** whether a soils report is required (the lot is not in a fault, landslide or liquefaction zone, so no fault investigation). Planning confirmed the setbacks (including the shallow-lot rear yard) and the carport/porch parking layout on Oct 20, 2026; see `docs/09-open-questions.md` and `docs/11-zoning-check.md`.
