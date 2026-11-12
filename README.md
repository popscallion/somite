# Somite

A thin wireless 36-key split keyboard with ultra-low-profile switches, derived from
[Delta Omega](https://github.com/unspecworks/delta-omega) by unspecworks.

> [!WARNING]
> Somite is a work in progress and has not been built or ordered yet. The board is generated and checked; the case
> has not been redesigned. Do not build from this repository yet.


## How it differs from Delta Omega

- 36 keys: 3×5 plus three thumb keys a side. The thumb row reaches one key further inboard, with no splay.
- Column stagger set by a preset: mikecinq's stagger by default, plus ortholinear and a steeper Ergonaut-like one.
  The board's placement and wiring follow the preset.
- 18 mm key spacing.
- The controller (Seeed XIAO nRF52840) and the battery sit in a tower beside the thumb keys, USB-C at the back.
- No power switch: a magnetic (Hall-effect) sensor puts each half to sleep when the halves are stacked together and
  wakes it when they are pulled apart (ZMK soft-off).
- Each key's diode is its own SOD-123 part, so the board can be factory-assembled.
- Battery: a protected 301230 cell (about 110 mAh).

Unchanged: the switch support (Kailh PG1316S or Cherry MX ULP, one footprint takes both) and Delta Omega's switch,
controller, reset-button and battery-pad footprints.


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

`somite_gen.py` places every part and draws the key, column, row and controller wiring by rule. `route.py` routes the
remaining links with the Java build of [Freerouting](https://github.com/freerouting/freerouting) 2.5.0: on the left
half the rows, the sensor and the power lines, on the right half the sensor and power lines only. It needs KiCad 10
and a Java runtime.

The right half is the left half's layout mirrored, but its parts are not: the switches fit their footprint only one
way, and the controller stays on top with its USB-C port at the back. Its D0-D6 pads then face the board edge, so
the wiring for them runs under the controller on the bottom layer, and the right half has its own pin assignment
([`firmware/somite_right.overlay`](./firmware/somite_right.overlay)).

Two checks follow. `check_wiring.py` follows every key from its switch through its diode to the controller pin it
reaches, and compares that with the key matrix in [`firmware/somite.dtsi`](./firmware/somite.dtsi) (ZMK) and the
half's overlay. KiCad's
design check measures the board against [`generator/jlc-2layer.kicad_dru`](./generator/jlc-2layer.kicad_dru),
manufacturing rules from JLCPCB's published 2-layer limits, which the generator writes beside every board.


## Delta Omega's original design

The guides, case, PCB files and photos in this repository are still Delta Omega's and describe its original 34-key
build:

- [Getting Started](./docs/GETTING_STARTED.md), [Bill of Materials](./docs/BOM.md), [Build Guides](./docs/BUILD_GUIDES.md)
- [PCB](./pcb/README.md), [Case](./case/README.md)
- [Gallery](./gallery/README.md), [Prototype Gallery](./images/README.md)
- [ZMK Keyboard Module](https://github.com/unspecworks/zmk-keyboard-delta-omega),
  [Pre-conf ZMK Config](https://github.com/unspecworks/zmk-delta-omega)
- [Delta ULP Keycap](https://github.com/unspecworks/delta-ulp-keycap), [Video](https://youtu.be/UktrqN3MlLI)


## Acknowledgments and Inspirations

- [unspecworks/delta-omega](https://github.com/unspecworks/delta-omega), which Somite is built from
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

Somite is a modified version of Delta Omega and, like it, is licensed under [CERN-OHL-W-2.0](./LICENSE.md).
[`NOTICE.md`](./NOTICE.md) lists the modifications, with dates.
