# Notice

Somite is a modified version of **Delta Omega** by unspecworks (https://github.com/unspecworks/delta-omega),
licensed under the CERN Open Hardware Licence Version 2 – Weakly Reciprocal (CERN-OHL-W-2.0). This repository keeps
Delta Omega's history up to commit `ddba616` (2025-12-05) and its license ([`LICENSE.md`](LICENSE.md)).

The source of Somite's board is at https://github.com/popscallion/somite. A board made from it and handed on must come with that
address, or with a copy of the source (section 4 of the license). The case and the keymap are not finished, so the complete source of
a finished keyboard is not there yet.

## What comes from Delta Omega

These parts of Somite are Delta Omega's, by unspecworks, under CERN-OHL-W-2.0:

- The footprints in [`generator/footprints/somite.pretty`](generator/footprints/somite.pretty): the key switch, the
  Seeed XIAO nRF52840 controller and the battery pads, kept as they were on Delta Omega's left board
  (rev 4, hand-solder). The generator removes the switch's diode pads, enlarges its contact pads (less on the underside) and locating holes and the
  copper round the controller's plated holes, and spreads the battery pads apart as it places them.
- The board's design settings ([`generator/board-settings.kicad_pcb`](generator/board-settings.kicad_pcb)): two copper
  layers, the stackup and the solder-mask expansion.
- The wiring the generator draws for each key: the tracks and via from the switch to its diode, its row and its column
  (`add_key` in [`generator/somite_gen.py`](generator/somite_gen.py)), and the column link from key to key.
- The left half's column pins on the controller (`XIAO_PINS` in `generator/somite_gen.py`, and
  [`firmware/somite.dtsi`](firmware/somite.dtsi)).

One of those footprints is linked to an MIT-licensed project; its notice is under
[Third-party notices](#third-party-notices).

## What is Somite's own

- The 36-key layout: 3×5 keys plus three thumb keys a side, set by a column-stagger rule.
- The board generator. It places every part and draws every link by rule, and draws the board's outline from the
  keycap openings.
- The right half, with its own pin assignment.
- A separate SOD-123 diode for each key, the magnetic sleep sensor, and the copper keep-out at the controller's
  antenna.
- The ZMK key matrix and both halves' pin files, apart from the left half's column pins.
- The wiring check against that matrix, and the manufacturing-rules file.
- The case.

## Modifications

| Date | Change |
|---|---|
| 2026-11-09 | Repository started from Delta Omega `ddba616`. No design files changed yet. |
| 2026-11-09 | Added `generator/`: rebuilds a half from a column-stagger preset, reusing Delta Omega's switch, controller, reset and battery-pad footprints. Each key's diode becomes a separate SOD-123 part; an 18th key (an inboard thumb key) gets its own column; a Hall-effect sensor replaces the power switch. |
| 2026-11-09 | Generator: the controller links are drawn by rule — columns 1-4 as a bus on the bottom layer under the bottom-row keys, column 5 over the inner column's top key, and the battery and reset lines to the controller's underside pads; a 1 MOhm pull-up for the sensor's open-drain output; row steps between columns packed closer so they clear the switch locating holes at any stagger. `generator/route.py` autoroutes the rest with Freerouting, fencing the board's cut-outs and mechanical holes first (the router is otherwise told only the outer edge), runs single-threaded so the result is repeatable, and removes the dangling vias it leaves. |
| 2026-11-09 | README rewritten to present Somite, derived from Delta Omega: what differs, its status, how to run the generator. Delta Omega's original guides, case, PCB files and photos are kept and listed under their own heading. |
| 2026-11-09 | Added `generator/jlc-2layer.kicad_dru`, manufacturing rules from JLCPCB's published 2-layer limits (their recommended values where they name one); the generator writes it beside every board and sets the same board-wide minimums (the stock board's minimum clearance was 0), and tents vias. The reset button's second reset pad is now wired by rule. |
| 2026-11-09 | Added `firmware/` (the ZMK key matrix: Delta Omega's pin assignment, plus D9 for the inboard thumb's column and D10 for the magnetic sensor) and `generator/check_wiring.py`, which checks every key of a generated board against it. |
| 2026-11-09 | Battery pads spread 8 mm apart and offset 2.2 mm so the battery's bare leads cannot touch, and marked + and − on the silkscreen. |
| 2026-11-09 | Bigger switch-contact pads: each half-hole pad now extends away from the switch's slot (pad 1 1.7 mm wide, pad 2 1.5 mm, both 2.5 mm tall, holes unmoved), shaped against both switches' 3D models, and marked castellated. Their copper rings go from 0.1 mm to 0.19 mm or more. |
| 2026-11-10 | Added `case/`: a case generator (cadquery) that builds a top shell and a flat bottom cover around a generated board, with per-material settings for MJF nylon and CNC aluminium, magnet pockets and M3 insert holes in the solid corners, a USB-C notch and a reset-button hole; a script that exports the board's geometry for it; and stand-in parts with a fit check. First draft. |
| 2026-11-10 | Generator: the right half (`somite_gen.py PRESET OUT right`). The left half's layout mirrored with no part mirrored or turned, so the controller's D0-D6 pads face the board edge; the nets for them run under the controller on the bottom layer, between its window cut and its lower cut-out, to vias beside those pads. Every key, row and column link to the controller is drawn by rule on the right half; the battery line runs on the top layer there. The right half gets its own pin assignment (`firmware/somite_right.overlay`, rows included) and `check_wiring.py` checks either half. The left half's output is unchanged. |
| 2026-11-10 | Case generator: outline either a rounded rectangle or one that follows the keys; the cover held on the controller side either by inserts in a 9 mm strip added along it or by an M2 screw through the board; the rim's outer edge rounded over (a 45-degree chamfer where the outline is too irregular to round), 3 mm corners, a chamfered lead-in at the USB opening; smaller magnets where 8 mm ones do not fit; inserts sized to JLC3DP's 3 mm wall. |
| 2026-11-17 | Generator: the magnetic sensor placed where the other half's magnet meets it when the halves are stacked. Left half: the sensor, its capacitor and pull-up 0.5 mm further from the back edge (the sensor 2.7 mm in), so the magnet at the mirrored spot on the right half clears the edge of the board's pocket in the case. Right half: the sensor had been placed at the mirror of the left one, where the right half's own magnet sits; it now sits at the mirror of the left half's magnet (12.5 mm toward the controller and 1 mm toward the front of the left sensor), beside the controller, with the capacitor and pull-up arranged as on the left. The capacitor's supply and ground links to the sensor are now drawn by rule. |
| 2026-11-20 | Generator: the board's back edge (the USB side) 1.05 mm from copper, was 0.55, so the case's ledge over the board's back edge is at least 0.8 mm wide and holds the board down there. Nothing else on the board moves. |
| 2026-11-20 | Generator: behind the back row of keys the board's edge is now the case's keycap openings grown 0.46 mm, replacing the 1.05 mm copper margin above. The edge and the openings are one outline offset, so the case's ledge over the back edge is one width (0.81 mm with the case's 0.35 mm clearance) along the back and up every step between columns, where the key cells' sides had run inside the openings. The outer columns' back corners stay square, so that ledge ends square against the opening. The outline's arcs are drawn to 0.002 mm. The board records the opening rule it was drawn from (keycap 17.5 × 16.5 mm, 0.75 mm clearance, corners 1.5 mm outside and 0.75 mm inside), and `case/board_geometry.py` exports it. |
| 2026-11-20 | Generator: in front of each column's front key the board's edge is now the keycap openings shrunk by the case's 0.35 mm clearance, so the case's wall round the board there is the opening's own; at the outer columns it follows the opening round its front corner and down its side to the key's centre, then steps square back to the copper-derived side. Where the inboard thumb key's opening meets the controller tower's front edge, the board reaches under the opening's outer back corner by 0.46 mm to where its straight side begins. The tower's rectangles now overlap the cells they join instead of relying on the corner rounding to close a 1.1 mm gap (and, on one stagger, a 0.55 mm one); the generator checks that the board is one piece before rounding, with a self-test (`--selftest`). The final rounding adds only the inside corners' fillets. The board records the case clearance in its opening rule. |
| 2026-11-22 | The generator no longer reads Delta Omega's left board. The four footprints it took from that board (switch, controller, reset button, battery pads) are kept unchanged in `generator/footprints/somite.pretty`, with a note on where each came from, and the board's design settings in `generator/board-settings.kicad_pcb`. The boards it writes are unchanged. Delta Omega's original files that nothing here used any more are removed from the tree, and the history keeps them: its PCB and Gerber files, case STEP files and thread drawings, build guides, photos, and the READMEs for them. `LICENSE.md` stays. MIT notices added for the reset-button and switch footprints. README rewritten to present Somite as its own design, with a short note on what comes from Delta Omega. |
| 2026-11-25 | Generator: every item on a board gets an identifier derived from what it is, so a preset gives the same board on every run, routed or not (the copies of a kept footprint had shared the library's identifiers); a board outline whose rounding fails is refused instead of cut with square corners; `--selftest` for the generator and the wiring check, each with planted faults. The board geometry export records the commit, uncommitted changes and the board's hash. |
| 2026-11-27 | Generator: every link of the default preset's two halves drawn by rule, so `route.py` has nothing to route there and Freerouting does not run; on the other two presets, whose layouts some of the rules don't fit, a half's remaining links are drawn whole or not at all and the rest still routed with Freerouting. The left half's rows R1, R2 and R3 move to the controller's D8, D5 and D6, in the order the links reach it (`firmware/somite.dtsi` follows); R1 crosses under the controller between its pads 5 and 6, R4 and C6 pass its lower cut-out on the right, one on each layer, and the sensor's links cross under its USB end. No reset button: the button, its tracks and its via go; reset and the bootloader come from the keymap, and a bare ground pad on the bottom layer beside the controller's reset pad takes tweezers from below with the cover off (the wiring check checks it). The reset button's footprint and its MIT notice are removed. The sensor's ground on the left half runs by vias on the bottom layer. The geometry export and the case scripts no longer read a reset button. |
| 2026-11-26 | Generator: a copper keep-out over the controller's antenna end (the module's last 4.5 mm, between its rows of edge pads) on both layers, which the design check enforces and the router routes round; the battery's track on both halves, and on the right half the two tracks from the inboard thumb key, re-drawn round it along the pad rows; a track the generator draws inside it is refused. The sensor's pull-up is placed with its courtyard clear of the sensor's (they had overlapped by 0.017 mm²). |
| 2026-11-30 | Generator: the board's outline drawn so the case can round its pocket's corners 1.5 mm. Every outside corner is at least 1.15 mm (1.5 less the case's 0.35 mm clearance), filleted in the outline's own points: the outer column's back corner and the inboard thumb key's front corner, square before, are rounded. The outer column's side runs on the keycap openings' line less the clearance from the back edge to the front, where it had stepped back to the copper side (the step was too short for its rounds), so that side is 1.1 mm wider. The controller tower's inboard edge runs straight down past the inboard thumb key to the front edge, where the board had stepped in round that key's cell. A point where the outline turns back on itself, left where an inside corner's fillet ends on another arc behind the back row, is dropped, and an outline with one left is refused. Wiring and design-check results unchanged. |
| 2026-11-30 | Generator: the board seated all round. Its edge is the keycap openings grown 0.46 mm at the front and the outer sides as well as the back (the front had been the openings shrunk by the case's 0.35 mm clearance, the outer sides the copper line), so the ledge the case keeps over the board's edge is one width everywhere and each corner's arcs share a centre. The board is 0.81 mm longer in front of the front keys and wider at the outer sides. Wiring and design-check results unchanged. |
| 2026-12-01 | Generator: the controller tower's two back corners rounded 1.15 mm, like every other outside corner. They are the key cells' own corners, which were rounded 0.8 mm before the edges drawn from the keycap openings join, and the fillet step rounds only corners that a single point makes, so these two had stayed at 0.8 mm: inside the case's 1.5 mm pocket corner the board would come 0.21 mm from the wall instead of 0.35. The cells' outside corners are now rounded 1.15 mm (the cells give way to the front edge 1.5 mm past a front key's centre instead of 1.0, beyond that radius), and the outline is refused if any outside arc is tighter than 1.15 mm. The board loses 0.15 mm² at each of the two corners. Wiring and design-check results unchanged; the Ergonaut-like left half is routed again round its new edge. |
| 2026-12-01 | Generator: the board's outline drawn sharp and rounded once. The keycap openings, the key cells, the outer sides and the controller tower are joined as plain rectangles, and every corner of the result is then rounded by one rule: where the board follows a keycap opening its corner is that opening's corner offset by the 0.46 mm seat (so the board is exactly the openings grown 0.46 mm there), elsewhere 1.15 mm outside and 0.8 mm inside. It replaces rounding in passes, in which arcs met arcs drawn separately and folds and missed corners had to be patched afterwards. The keycap openings' inside corners are now 1.26 mm (the 0.46 mm seat plus the board's 0.8 mm inside radius), so the board can follow them: at 0.75 mm the board's corner would have been 0.29 mm, under the board house's router radius (about 0.5 mm). Where a step between two keys is too short for both corners, the opening's outside corner gives way (1.04 mm on a 2.3 mm step, 1.24 mm on 2.5 mm). The board grows by up to 0.19 mm at those steps' outside corners and is otherwise unchanged; the openings grow by up to 0.21 mm at their inside corners. The board files carry the sharp outline and each corner's radius, exported for the case (case/board_geometry.py). |
| 2026-12-02 | Case export: `case/board_geometry.py` writes every part on either side of the board, each with its reference, footprint, side, place and turn, its courtyard and its pads' boxes, so the case can be checked against each part it is built around (the diodes, the sleep sensor with its capacitor and pull-up, the switches and the test pad, not only the controller and the battery) and can refuse a board carrying a part it has no size for. The board itself is unchanged. |
| 2026-12-04 | Generator: one layout, mikecinq's column stagger. The ortholinear and Ergonaut-like presets are removed, and with them the router fallback for layouts the generator's rules don't fit (`generator/route.py`, which ran Freerouting under Java): the generator now refuses such a layout, and any board it would write with a link left open, naming the links its rules leave open. The Ergonaut-like board's order-file manifests are removed. The mikecinq boards are unchanged, byte for byte. |
| 2026-12-25 | Generator: a parts table, `generator/parts.json`, says what each part is (value, maker, part number), how many there are and who fits it. The generator names every part on the board from it and refuses a board that doesn't match; until now a part carried only its footprint's name. The switches, the controller and the cell's pads are marked as soldered by hand and left out of KiCad's placement file. The copper is unchanged. The frozen order sets hold the board's own parts list and positions in place of the old parts list and placement, and the plated and unplated holes in a file each. |
| 2026-12-25 | Generator: the keys 17 mm apart across as well as down (18 before), for keycaps 16.5 mm square (17.5 by 16.5 before, Delta Omega's own cap, which no longer fits), so each half's board is 4.5 mm narrower. The rows step between columns on one line instead of three, which had come within 0.1 mm of a switch's locating hole at this spacing, and the left half's magnetic sensor stands 3.2 mm from the keycap opening beside it (3.5 before). A 2.2 mm hole for an M2 case screw goes through the bare corner beside the inboard thumb key. `case/board_geometry.py` exports it with the places solder stands below the board, and the case scripts take the keycap's size from the board; `case/somite_case.py` doesn't use the hole. On the right half the inboard thumb key's column link is placed from its row link, 1.2 mm from it whatever the spacing, and the generator refuses a board with a link nearer than 0.2 mm to other copper. |
| 2026-12-26 | Generator: room for hand soldering and for the makers' tolerances. The holes for the switches' pegs are larger (1.1 mm for 1.05, 1.3 for 1.2, the slot 1.4 by 1.98 for 1.2 by 1.8, the frame's pad behind it 0.11 shorter), and so is the copper round five of the controller's plated holes (0.2 or 0.28 mm for 0.1). On the right half the sensor's capacitor moves to the sensor's far side, away from the controller's 5 V pad. On the left half the sensor's supply and output cross under the module's USB port on the bottom layer, no longer under its grounded legs. The copper keep-out at the antenna runs 1.9 mm past the module's end, and the right half's thumb row goes round it. The screw hole is 2.5 mm, was 2.2. The generator refuses a part too near a hand-soldered pad, a ring under 0.18 mm and a via at a pad's edge. |
| 2026-12-26 | Parts list: the key switch is Kailh's CPG1316S01D02-01, the light spring (35 gf at its peak), in place of CPG1316S01D02 (60 gf). The footprint and the board are the same |
| 2026-12-28 | Generator: on the underside the copper of each switch contact is its half-hole and 0.5 mm round it, kept from the other contact as on the top, no longer the whole of the top's shape, so solder spreads less under the board. |
| 2026-12-28 | Generator: small shapes with no reason straightened. The column's track enters its contact from behind, clear of the rib under the switch; the key's two other links and the bottom of three column tracks run straight; the sensor's links bend at 45 degrees and one stub at the controller runs level. On the top, contact 1 draws in behind its hole in a smooth line, no longer a step. The generator's self-test refuses such shapes. The labels U2 (left half) and TP1 move off the board's edge and off a via. |
| 2026-12-28 | Added `generator/plate.py` and `generator/plate.json`: the plate that closes each half from below, drawn as a circuit board with no copper, 1.0 mm thick, with a window and four countersunk 2.6 mm holes. Its order files are frozen beside the boards'. The boards are unchanged. |

## Third-party notices

`generator/footprints/somite.pretty/GENERIC_ULP_HANDSOLDER.kicad_mod`, the switch footprint: its outline, courtyard,
label position and two locating holes match `Cherry_ULP.pretty/Cherry_ULP_SMD.kicad_mod` in
[pashutk/Cherry_MX_ULP](https://github.com/pashutk/Cherry_MX_ULP), which Delta Omega acknowledges; its pads differ.
Delta Omega records no source for this footprint, so the link is a match in geometry, not a recorded origin. The
notice is carried in case the footprint derives from that file.

```text
MIT License

Copyright (c) 2023 Pavel Glushkov

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
