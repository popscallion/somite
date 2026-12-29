# Somite

A thin wireless 36-key split keyboard with ultra-low-profile switches. Its design is derived from
[Delta Omega](https://github.com/unspecworks/delta-omega) by unspecworks: see [Origins](#origins).

> [!WARNING]
> Somite is a work in progress and has not been built or ordered yet. The boards and their bottom plates are generated and
> checked; the case they fit isn't here yet. Do not build from this repository yet. The case script in `case/` is an early draft that doesn't fit
> this board: its magnets don't meet the sleep sensor, its deck touches the USB-C port, its cover rests on solder joints, and
> it is too low for keycaps other than flat ones.


## Design

- 36 keys: 3×5 plus three thumb keys a side, under the index and inner columns and one column further in, with no
  splay. Keys sit 17 mm apart both ways, for keycaps up to 16.5 mm square: by size, Kailh's own and those of
  [mikefive](https://github.com/mikeholscher/zmk-config-mikefive); Delta Omega's, 17.5 mm wide, don't fit.
- Switches: Kailh PG1316S or Cherry MX ULP; one footprint takes either.
- Column stagger: mikecinq's. The board's placement and wiring are drawn for it by rule.
- The controller (Seeed XIAO nRF52840) and the battery sit in a tower beside the thumb keys, USB-C at the back.
- No power switch: a magnetic (Hall-effect) sensor puts each half to sleep when the halves are stacked together and
  wakes it when they are pulled apart (ZMK soft-off). The board is made for it; it hasn't been tried on hardware, and the
  firmware here doesn't set it up yet. The sensor answers either pole of a magnet, so both halves take the same part.
- Each key's diode is its own SOD-123 part, so the board can be factory-assembled.
- A 2.5 mm hole beside the inboard thumb key takes one of the case's M2 screws up through the board, so that corner is
  held down too. The case script here (`case/somite_case.py`) screws beside the board only and leaves it empty.
- Battery: a small protected lithium cell in a space 13.5 by 37 mm on the board. Which one isn't settled.


## Origins

Somite is derived from [Delta Omega](https://github.com/unspecworks/delta-omega) by unspecworks and shares its
license, CERN-OHL-W-2.0. This repository began as a copy of Delta Omega's, and its history starts with theirs.

**From Delta Omega**, taken from its left board (rev 4, hand-solder):

- Three footprints: the key switch, the Seeed XIAO nRF52840 controller and the battery pads. When the generator places
  them, it removes the switch's diode pads, enlarges the switch's two contact pads and its locating holes and the copper round the
  controller's plated holes, and spreads the battery pads apart.
- The board's design settings: two copper layers, the stackup and the solder-mask expansion.
- The wiring inside each key: the tracks and via from the switch to its diode, its row and its column, and the column
  link from one key to the next.
- Which controller pins the left half's columns use.

**Somite's own:**

- The 36-key layout: 3×5 keys plus three thumb keys a side, set by a column-stagger rule.
- The board generator. It places every part and draws every link by rule, and draws the board's outline from the
  keycap openings.
- The right half, with its own pin assignment.
- A separate SOD-123 diode for each key, the magnetic sleep sensor, and the copper keep-out at the controller's
  antenna.
- The ZMK key matrix and both halves' pin files, apart from the left half's column pins.
- The wiring check against that matrix, and the manufacturing-rules file.
- The case.

The switch footprint matches one in pashutk/Cherry_MX_ULP (MIT) in shape. [`NOTICE.md`](./NOTICE.md) carries its
notice.


## The board generator

The board is not drawn by hand. [`generator/`](./generator/) rebuilds a half from its column stagger
([`generator/presets.json`](./generator/presets.json): mikecinq's) using KiCad's own Python:

```sh
KICAD_PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
"$KICAD_PY" generator/somite_gen.py mikecinq somite-left.kicad_pcb
"$KICAD_PY" generator/check_wiring.py somite-left.kicad_pcb
kicad-cli pcb drc somite-left.kicad_pcb

# the right half: the same steps with "right" after the board name
"$KICAD_PY" generator/somite_gen.py mikecinq somite-right.kicad_pcb right
"$KICAD_PY" generator/check_wiring.py somite-right.kicad_pcb right
```

On a good board the design check lists about 370 results. Nearly all are silkscreen warnings; the 18 marked as errors are each
switch's courtyard round its own diode.

`somite_gen.py` places every part and draws the key, column, row and controller wiring by rule. It takes the switch,
controller and battery-pad footprints from [`generator/footprints/`](./generator/footprints/), the rest
from KiCad's own libraries, and copies the board's design settings from
[`generator/board-settings.kicad_pcb`](./generator/board-settings.kicad_pcb). It draws every link: each of its rules for
the controller's links checks that the layout it is drawn for holds, and the generator refuses a layout one of them
doesn't fit, or any board with a link left open, naming the links, rather than leaving them to an autorouter. Everything
needs KiCad 10.

What each part is comes from one table, [`generator/parts.json`](./generator/parts.json): its value, its maker's part
number, how many there are, and whether the board house places it or it is soldered by hand (the switches, the
controller and the cell's leads). The generator writes that onto each part and refuses a board the table doesn't match.

On the left half three ways lead past the controller, and each link takes one. The channel between the inner column
and the controller carries the column bus and the rows; R1 comes down it from the inner column's top key and crosses
under the controller between its pads 5 and 6. The sensor's links cross under the module's USB end, its supply and output on the
bottom layer: the module's USB port stands through it there on four soldered legs, which are ground. The two links
from the inboard thumb key pass the controller's lower cut-out on the right, one on each copper layer.

The right half is the left half's layout mirrored, but its parts are not: the switches fit their footprint only one
way, and the controller stays on top with its USB-C port at the back. Its D0-D6 pads then face the board edge, so
the wiring for them runs under the controller on the bottom layer, and the right half has its own pin assignment
([`firmware/somite_right.overlay`](./firmware/somite_right.overlay)).

Two checks follow. `check_wiring.py` follows every key from its switch through its diode to the controller pin it
reaches, and compares that with the key matrix in [`firmware/somite.dtsi`](./firmware/somite.dtsi) (ZMK) and the
half's overlay. KiCad's
design check measures the board against [`generator/jlc-2layer.kicad_dru`](./generator/jlc-2layer.kicad_dru),
manufacturing rules from JLCPCB's published 2-layer limits, which the generator writes beside every board.

The generator gives the same board on every run with the same KiCad, byte for byte (the diodes, the sensor, its resistor and capacitor, the tweezers pad and the screw
hole are footprints from KiCad's own libraries): every item gets an identifier derived from what it is
(a part's reference, a pad's place in its part, a track's place on the board), so each run writes the board in the same
order, and the design check names each part by its own reference.
The generator refuses an outline its rounding can't make one clean piece rather than falling back to square corners.
The board's edge is the keycap openings grown 0.46 mm all round (beside the controller tower, the tower's own sides),
so the ledge the case keeps over the board's edge is the same width everywhere, and no outside corner of the board is
tighter than 1.15 mm, so it sits evenly inside the case's pocket, whose corners are 1.5 mm.

The controller's chip antenna sits in the module's end away from its USB-C port, a little off center toward D0-D6. The
generator keeps the module's last 4.5 mm, between its two rows of edge pads, free of copper: a rule area on both
layers, which runs 1.9 mm past the module's end as well and which KiCad's design check enforces. The tracks that must pass that end (the battery's, and the two from the
inboard thumb key) run along or outside the pad rows, and the generator refuses any track it draws inside it. Seeed gives no keep-out for the module, so both are
estimates. Parts placed side by side by rule keep their courtyards apart: the sensor's pull-up sits with its
courtyard 0.2 mm below the sensor's.

The empty parts of both sides are copper on the circuit's ground, and the metal frame of every switch is soldered to it, so a spark
from a finger lands on wide ground copper and not on a thin link to one of the controller's pins. It keeps 0.3 mm from other nets and bare holes,
0.75 mm from the board's edge, and 1.2 mm from the battery's plus where that is bare, since a slip of the iron there would short the cell. It ends 5 mm from the area kept clear for the antenna,
beside it and past it, and 1 mm from it toward the USB port. How far the radio reaches with it hasn't been measured. A ring round the screw hole by the
inner thumb key is bare on the top: a metal case that rests on it there with bare metal is on ground too.

Every link stays 0.75 mm from the board's outer edge as well, since a metal case would stand round it and solder mask alone is no insulation.
The controller's own pads can't: the module's shape puts the seven beside the edge 0.55 mm from it on the right half and 0.6 on the left, and
solder will stand on them. A metal case has to keep its own distance there: a wider pocket beside the controller, or an insulating strip on its wall.

Some of the parts are soldered by hand after the board house has fitted the others, and the board leaves room for that and for
the makers' tolerances. The generator refuses a part of the sensor's within 1.2 mm of one of the controller's or the battery's
pads, and a plated hole with less than 0.18 mm of copper round it. It refuses a via whose hole
comes within 0.2 mm of a pad too, where the pad's solder would run down it. The holes for the switches' locating pegs are drawn 0.1 to
0.2 mm over the pegs, Kailh's and Cherry's. The diode lies in a hollow 1.2 mm high under its switch, so it must be no taller than 1.15 mm:
the maker's named in the parts table is, others' go to 1.35.

The switches' contacts are soldered from below, at half-holes on the edge of a slot. There each has 0.5 mm of copper round its hole,
0.2 where the two face each other, less in all than on the top, so solder has less room to spread under the board. Solder has to fill the half-hole and end
flush with the board, since the [bottom plate](#the-bottom-plate) lies on it: too little is a poor joint, and what stands out comes off with solder wick. No board
with these contacts has been soldered yet.

The board has no reset button. Reset and the bootloader are to come from the keymap, which isn't here yet (`firmware/` holds the
key matrix and the pins). The module's own reset button and its charge light sit on its top beside the USB-C port, so a case whose
opening for the port is open above leaves them in reach of a pin. The other way in is
the controller's reset pad, which sits half across the edge of the window cut beneath the module and can be reached
from below with the cover off: tweezers from it to the bare ground pad beside it (TP1, on the bottom layer), twice
for the bootloader.

Each script checks its own checks against faults planted on purpose:

```sh
"$KICAD_PY" generator/somite_gen.py --selftest      # the outline's joins, rounding, outside corners and folds, the identifiers, the keep-out, placing beside, a link left open or too near another refused, room round hand-soldered pads, thin copper rings, the switches' contacts from below, small steps, jogs and odd angles nobody drew on purpose, the ground copper, a layout the rules don't fit refused, the parts table
"$KICAD_PY" generator/check_wiring.py --selftest    # a diode turned round, two rows swapped and the tweezers pad moved off are found
```

Each board half's order files (the Gerbers, the drill files for plated and unplated holes, the parts list and the parts'
positions, made from its generated board) are frozen by hash in `pcb/order/<board>-<half>/manifest.json`, so a change to
what would be manufactured shows as a change there. The files themselves, and the script that exports them, aren't here.
The plates below are frozen the same way, in `pcb/order/<board>-<half>-plate/`.

### The bottom plate

Each half is closed from below by a plate: a circuit board 1.0 mm thick with no copper, a window, and four holes for countersunk M2 screws.

```sh
"$KICAD_PY" generator/plate.py plate-left.kicad_pcb
"$KICAD_PY" generator/plate.py plate-right.kicad_pcb right
"$KICAD_PY" generator/plate.py --selftest           # a board too thin for its countersinks and a hole at the edge are refused
```

Its shape, in [`generator/plate.json`](./generator/plate.json), is that of a case that isn't here yet (the early draft in `case/` is another): it is to lie in that case's
recess, on the keyboard's board. It is flat, with no pockets, so the switches' and the controller's solder joints have to be flush with the underside of the board. The two
halves' outlines are mirror images, but each half needs its own plate: the countersinks are on the outside only, so one turned over
would have them inside. A board file can't carry a countersink, so the file draws them on User.Drawings with which half it is, their sizes and the side, to be
sent along as a picture. No plate has been made yet.

[`case/board_geometry.py`](./case/board_geometry.py) exports what the case is built around from a generated board, and
records where it came from: this repository's commit, whether the generator, firmware or case files had changes not
yet committed, and the board file's hash.


## Acknowledgments and Inspirations

- [unspecworks/delta-omega](https://github.com/unspecworks/delta-omega), which Somite is derived from, with its
  [ZMK keyboard module](https://github.com/unspecworks/zmk-keyboard-delta-omega),
  [ZMK config](https://github.com/unspecworks/zmk-delta-omega),
  [Delta ULP keycap](https://github.com/unspecworks/delta-ulp-keycap) and [build video](https://youtu.be/UktrqN3MlLI)
- [GEIGEIGEIST/TOTEM](https://github.com/GEIGEIGEIST/TOTEM)
- [mikeholscher/zmk-config-mikecinq](https://github.com/mikeholscher/zmk-config-mikecinq) and
  [mikeholscher/zmk-config-mikefive](https://github.com/mikeholscher/zmk-config-mikefive)
- [snsten/Klein](https://github.com/snsten/Klein)
- [pashutk/Cherry_MX_ULP](https://github.com/pashutk/Cherry_MX_ULP)
- [zmk-rgbled-widget](https://github.com/caksoylar/zmk-rgbled-widget)
- [infused-kim/kb_ergogen_fp](https://github.com/infused-kim/kb_ergogen_fp)
- [ceoloide/ergogen-footprints](https://github.com/ceoloide/ergogen-footprints)
- [kiswitch/kiswitch](https://github.com/kiswitch/kiswitch)


## Limitations and Disclaimer

This is a hobby-driven project. Some aspects may be incomplete, imperfect, or problematic. Use this project **at your
own risk**, and note that no warranties or guarantees are provided.


## License

Somite is derived from Delta Omega and, like it, is licensed under [CERN-OHL-W-2.0](./LICENSE.md).
[`NOTICE.md`](./NOTICE.md) lists what comes from Delta Omega, every change with its date, and the MIT notice for the
switch footprint.

How this is shared: [`PROPAGULE.md`](./PROPAGULE.md). It says credit is never required; the licenses here do require their
notices to be kept. Somite has not been built yet, so what it says about daily use and
about working when released does not apply here yet.
