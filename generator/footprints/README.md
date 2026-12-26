# Footprints

The three footprints the board generator ([`../somite_gen.py`](../somite_gen.py)) places besides KiCad's own. They
are kept exactly as they were on Delta Omega's left board (rev 4, hand-solder) by unspecworks, licensed under
CERN-OHL-W-2.0. The generator changes some of them as it places them: it removes the switch's diode pads, enlarges its
two contact pads and locating holes and the copper round the controller's plated holes, and spreads the battery pads apart. Each keeps the library name it had on Delta Omega's board, and the
boards the generator writes carry those names.

| File | Part | Where it comes from |
|---|---|---|
| `GENERIC_ULP_HANDSOLDER.kicad_mod` | Key switch, Kailh PG1316S or Cherry MX ULP, soldered by hand | Delta Omega's board. Its outline, courtyard, label position and two locating holes match `Cherry_ULP_SMD.kicad_mod` in [pashutk/Cherry_MX_ULP](https://github.com/pashutk/Cherry_MX_ULP) (MIT); its pads differ. Delta Omega records no source for it, so this is a match in geometry, not a recorded origin. |
| `XIAO-nRF52840.kicad_mod` | Seeed XIAO nRF52840 controller | Delta Omega's board. |
| `simple_tht_fp.kicad_mod` | Battery pads | Delta Omega's board. |

The MIT copyright and permission notice for the linked project is in [`NOTICE.md`](../../NOTICE.md).
