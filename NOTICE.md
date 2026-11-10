# Notice

Somite is a modified version of **Delta Omega** by unspecworks (https://github.com/unspecworks/delta-omega),
licensed under the CERN Open Hardware Licence Version 2 – Weakly Reciprocal (CERN-OHL-W-2.0). This repository keeps
Delta Omega's history up to commit `ddba616` (2025-12-05) and its licence ([`LICENSE.md`](LICENSE.md)).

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
