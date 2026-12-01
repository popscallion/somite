# Somite

A thin wireless 36-key split keyboard with ultra-low-profile switches. Its design is derived from
[Delta Omega](https://github.com/unspecworks/delta-omega) by unspecworks: see [Origins](#origins).

> [!WARNING]
> Somite is a work in progress and has not been built or ordered yet. The board is generated and checked; the case
> has not been redesigned. Do not build from this repository yet.


## Design

- 36 keys: 3×5 plus three thumb keys a side, under the index and inner columns and one column further in, with no
  splay. Keys sit 18 mm apart across and 17 mm apart down (Choc spacing).
- Switches: Kailh PG1316S or Cherry MX ULP; one footprint takes either.
- Column stagger set by a preset: mikecinq's stagger by default, plus ortholinear and a steeper Ergonaut-like one.
  The board's placement and wiring follow the preset.
- The controller (Seeed XIAO nRF52840) and the battery sit in a tower beside the thumb keys, USB-C at the back.
- No power switch: a magnetic (Hall-effect) sensor puts each half to sleep when the halves are stacked together and
  wakes it when they are pulled apart (ZMK soft-off).
- Each key's diode is its own SOD-123 part, so the board can be factory-assembled.
- Battery: a protected 301230 cell (about 110 mAh).


## Origins

Somite started from a copy of Delta Omega's repository, and its history begins with Delta Omega's. Delta Omega's own
files that Somite no longer uses (its PCB and Gerber files, case, build guides and photos) have since been removed;
the history keeps them, and [Delta Omega's repository](https://github.com/unspecworks/delta-omega) has them too.

These parts of Somite still come from Delta Omega:

- The footprints for the switch, the controller and the battery pads, kept in
  [`generator/footprints/`](./generator/footprints/). The generator changes some of them as it places them: it removes
  the switch's diode pads, since each diode is a separate part, enlarges the switch's two contact pads so they are
  easier to solder, and spreads the battery pads apart so the battery's bare leads cannot touch.
- The board's design settings: two copper layers, the stackup and the solder-mask expansion.
- The wiring drawn for each key, and the left half's column pins on the controller.

One of those footprints is linked to an MIT-licensed project: the switch's partly matches one in pashutk/Cherry_MX_ULP
in shape. [`NOTICE.md`](./NOTICE.md) carries its notice.


## The board generator

The board is not drawn by hand. [`generator/`](./generator/) rebuilds a half from a stagger preset
([`generator/presets.json`](./generator/presets.json)) using KiCad's own Python:

```sh
KICAD_PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
"$KICAD_PY" generator/somite_gen.py mikecinq somite-left.kicad_pcb
"$KICAD_PY" generator/route.py somite-left.kicad_pcb somite-left-routed.kicad_pcb
"$KICAD_PY" generator/check_wiring.py somite-left-routed.kicad_pcb
kicad-cli pcb drc somite-left-routed.kicad_pcb

# the right half: the same steps with "right" after the board name
"$KICAD_PY" generator/somite_gen.py mikecinq somite-right.kicad_pcb right
"$KICAD_PY" generator/route.py somite-right.kicad_pcb somite-right-routed.kicad_pcb
"$KICAD_PY" generator/check_wiring.py somite-right-routed.kicad_pcb right
```

`somite_gen.py` places every part and draws the key, column, row and controller wiring by rule. It takes the switch,
controller and battery-pad footprints from [`generator/footprints/`](./generator/footprints/), the rest
from KiCad's own libraries, and copies the board's design settings from
[`generator/board-settings.kicad_pcb`](./generator/board-settings.kicad_pcb). On mikecinq, the default preset, it draws
every link, and `route.py` writes the board unchanged. On the other two presets (ortholinear and Ergonaut-like) some of
its rules for the controller's last links don't fit the layout; it then draws none of that half's last links and
`route.py` routes them with the Java build of [Freerouting](https://github.com/freerouting/freerouting) 2.5.0, which
needs a Java runtime. Everything needs KiCad 10.

On the left half three ways lead past the controller, and each link takes one. The channel between the inner column
and the controller carries the column bus and the rows; R1 comes down it from the inner column's top key and crosses
under the controller between its pads 5 and 6. The sensor's links cross under the module's USB end. The two links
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

The same preset always gives the same board, byte for byte, routed or not: every item gets an identifier derived from
what it is (a part's reference, a pad's place in its part, a track's place on the board), so each run writes the board
in the same order and the router routes it the same way, and the design check names each part by its own reference.
The generator refuses an outline its rounding can't make one clean piece rather than falling back to square corners.
The board's edge is the keycap openings grown 0.46 mm all round (beside the controller tower, the tower's own sides),
so the ledge the case keeps over the board's edge is the same width everywhere, and no outside corner of the board is
tighter than 1.15 mm, so it sits evenly inside the case's pocket, whose corners are 1.5 mm.

The controller's chip antenna sits in the module's end away from its USB-C port, a little off centre toward D0-D6. The
generator keeps the module's last 4.5 mm, between its two rows of edge pads, free of copper: a rule area on both
layers, which KiCad's design check enforces. The tracks that must pass that end (the battery's, and the two from the
inboard thumb key) run along or outside the pad rows, and the generator refuses any track it draws inside it. Seeed gives no keep-out for the module, so the 4.5 mm is
an estimate. Parts placed side by side by rule keep their courtyards apart: the sensor's pull-up sits with its
courtyard 0.1 mm below the sensor's.

There is no reset button. Reset and the bootloader come from the keymap. When the firmware won't start, the way in is
the controller's reset pad, which sits half across the edge of the window cut beneath the module and can be reached
from below with the cover off: tweezers from it to the bare ground pad beside it (TP1, on the bottom layer), twice
for the bootloader.

Each script checks its own checks against faults planted on purpose:

```sh
"$KICAD_PY" generator/somite_gen.py --selftest      # the outline's joins, rounding, outside corners and folds, the identifiers, the keep-out, placing beside, links drawn whole or not at all
"$KICAD_PY" generator/check_wiring.py --selftest    # a diode turned round, two rows swapped and the tweezers pad moved off are found
```

Each board half's order files (the Gerbers, drill file, placement and BOM made from its routed board) are frozen by
hash in `pcb/order/<board>-<half>/manifest.json`, so a change to what would be manufactured shows as a change there.

[`case/board_geometry.py`](./case/board_geometry.py) exports what the case is built around from a generated board, and
records where it came from: this repository's commit, whether the generator, firmware or case files had changes not
yet committed, and the board file's hash.


## Acknowledgments and Inspirations

- [unspecworks/delta-omega](https://github.com/unspecworks/delta-omega), which Somite is derived from, with its
  [ZMK keyboard module](https://github.com/unspecworks/zmk-keyboard-delta-omega),
  [ZMK config](https://github.com/unspecworks/zmk-delta-omega),
  [Delta ULP keycap](https://github.com/unspecworks/delta-ulp-keycap) and [build video](https://youtu.be/UktrqN3MlLI)
- [GEIGEIGEIST/TOTEM](https://github.com/GEIGEIGEIST/TOTEM)
- [mikeholscher/zmk-config-mikecinq](https://github.com/mikeholscher/zmk-config-mikecinq)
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
[`NOTICE.md`](./NOTICE.md) lists what comes from Delta Omega, every change with its date, and the MIT notices for two
of the footprints.
